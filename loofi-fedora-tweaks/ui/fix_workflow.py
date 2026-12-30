"""v29 Fix surface backed by the closed symptom-first Troubleshoot widget."""

from __future__ import annotations

import time

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QHBoxLayout, QPushButton

from core.diagnostics.adaptive import MAX_GAP
from core.tasks.next_steps import all_insights
from services.system.dashboard import DashboardSnapshot
from ui.components import Card, DetailsDisclosure, InlineNotice
from ui.components.layout import AdaptiveGrid
from ui.troubleshoot_widget import TroubleshootWidget


class FixWorkflowPage(TroubleshootWidget):
    """Compatibility-friendly name for the symptom-first Fix journey.

    ``TroubleshootWidget`` already owns the bounded read-only collection,
    findings, and one-safe-next-step presentation. This subclass gives the
    v29 shell a product-facing type without creating a second execution path.
    """

    maintenanceRequested = pyqtSignal(str)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.setObjectName("fixWorkflowPage")
        self.setAccessibleName(self.tr("Fix Fedora problems"))
        self.setAccessibleDescription(self.tr("Choose a symptom, review findings, and follow one safe next step."))

        self._dashboard = None
        self.observations = Card(self.tr("Local observations"), self.tr("Waiting for fresh readings…"))
        self.observations.setObjectName("healthLocalObservations")
        self.observations.body.setContentsMargins(16, 10, 16, 10)
        self.observations.body.setSpacing(4)
        self.observations.description_label.setTextFormat(Qt.TextFormat.PlainText)
        self.observation_details = DetailsDisclosure(summary=self.tr("Measurements and comparison"))
        self.observations.add_widget(self.observation_details)
        self.scaffold.content_layout.insertWidget(0, self.observations)
        self.observations.hide()

        self.secondary_grid = AdaptiveGrid(min_column_width=360, column_breakpoints=((0, 1), (780, 2)))
        self.secondary_grid.setObjectName("healthSecondaryGrid")

        check_card = Card(
            self.tr("System Check & Health Trends"),
            self.tr("Run a full read-only health check, compare saved snapshots, and review recurring trends."),
        )
        check_card.setObjectName("healthSystemCheckCard")
        check_actions = QHBoxLayout()
        check_actions.setContentsMargins(0, 4, 0, 0)
        check_actions.setSpacing(8)
        self.open_system_check_button = QPushButton(self.tr("Open System Check & Trends"))
        self.open_system_check_button.setObjectName("healthOpenSystemCheck")
        self.open_system_check_button.setAccessibleName(self.tr("Open System Check and Health Trends"))
        self.open_system_check_button.clicked.connect(
            lambda _checked=False: self.routeRequested.emit("maintenance:health-timeline", {})
        )
        check_actions.addWidget(self.open_system_check_button)
        check_actions.addStretch(1)
        check_card.body.addStretch(1)
        check_card.body.addLayout(check_actions)
        self.secondary_grid.add_card(check_card)

        maintenance = Card(
            self.tr("Everyday maintenance"),
            self.tr("Run one reviewed operation and see its verified result here."),
        )
        maintenance.setObjectName("healthMaintenance")
        maint_actions = QHBoxLayout()
        maint_actions.setContentsMargins(0, 4, 0, 0)
        maint_actions.setSpacing(8)
        for action_id, label in (
            ("fstrim-all", self.tr("Trim supported storage")),
            ("dnf-clean-all", self.tr("Clean package metadata cache")),
        ):
            button = QPushButton(label)
            button.setObjectName(f"healthAction_{action_id}")
            button.clicked.connect(lambda _checked=False, selected=action_id: self.maintenanceRequested.emit(selected))
            maint_actions.addWidget(button)
        maint_actions.addStretch(1)
        maintenance.body.addLayout(maint_actions)
        self.health_notice = InlineNotice(
            self.tr("Ready"),
            self.tr("Choose a maintenance task or start with a symptom above."),
            kind="info",
        )
        self.health_notice.setObjectName("healthActionNotice")
        maintenance.add_widget(self.health_notice)
        self.secondary_grid.add_card(maintenance)
        self.scaffold.add_widget(self.secondary_grid)

    def set_dashboard_controller(self, controller) -> None:
        if self._dashboard is controller:
            return
        if self._dashboard is not None:
            self._dashboard.snapshotReady.disconnect(self._show_observations)
            self._dashboard.set_consumer_active("health", False)
        self._dashboard = controller
        self.observations.setVisible(controller is not None)
        if controller is not None:
            controller.snapshotReady.connect(self._show_observations)
            self._watch_dashboard(self.isVisible())

    def _watch_dashboard(self, active: bool) -> None:
        if self._dashboard is not None:
            self._dashboard.set_consumer_active("health", active)
            if active:
                self._show_observations(self._dashboard.latest_snapshot)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._watch_dashboard(True)

    def hideEvent(self, event) -> None:
        self._watch_dashboard(False)
        super().hideEvent(event)

    def cleanup(self) -> None:
        self.set_dashboard_controller(None)
        super().cleanup()

    def _show_observations(self, snapshot) -> None:
        if not self.isVisible():
            return
        now = time.time()
        if not isinstance(snapshot, DashboardSnapshot) or not 0 <= now - snapshot.collected_at <= MAX_GAP:
            self.observations.set_heading(self.tr("Local observations"), self.tr("Waiting for fresh readings…"))
            self.observation_details.set_details("")
            return
        history = snapshot.maintenance.get("adaptive", {})
        findings = [item for item in all_insights({"adaptive": history}, now=now) if item.id.startswith("adaptive-")]
        details = [self.tr("Local comparisons use two recent periods and at least six earlier periods under similar conditions."),
                   self.tr("Only completed summaries are stored locally for up to 30 days.")]
        if history.get("status") == "unavailable":
            details = [self.tr("Local history is unavailable. Live measurements are still shown.")]
        if history.get("profile"):
            details.append(self.tr("Platform profile · {}").format(history["profile"]))
        for item in findings:
            details.extend(["", item.title, item.why, *(f"{e.label} · {e.value}" for e in item.evidence)])
        live = []
        details.append("")
        for metric in sorted(snapshot.metrics, key=lambda m: m.id):
            if metric.group not in {"cpu", "memory", "temperature", "battery"} or metric.id == "battery.none":
                continue
            if metric.status != "ready" or metric.sampled_at is None or not 0 <= now - metric.sampled_at <= MAX_GAP or metric.value is None:
                details.append(f"{metric.label} · {metric.reason or self.tr('No fresh reading')}")
                continue
            text = f"{metric.label} {metric.value:.1f}{metric.unit}"
            if metric.group in {"cpu", "memory"} or metric.group == "battery" and not metric.id.endswith(".health"):
                live.append(text)
            stamp = time.strftime("%H:%M:%S", time.localtime(metric.sampled_at))
            details.append(" · ".join(filter(None, (text, metric.detail, stamp, metric.source))))
        title = findings[0].title if findings else self.tr("Local observations")
        summary = findings[0].why if findings else "   ·   ".join(live) or self.tr("Waiting for fresh readings…")
        self.observations.set_heading(title, summary)
        scroll = self.observation_details.details.verticalScrollBar()
        position = scroll.value()
        self.observation_details.set_details("\n".join(details))
        scroll.setValue(position)

    def set_health_notice(self, kind: str, title: str, message: str) -> None:
        self.health_notice.set_notice(kind, title, message)

    def focus_task(self, task_id: str) -> bool:
        """Focus a symptom row when global task search enters Fix."""
        key = str(task_id or "").strip()
        maintenance_action = {
            "tune:storage-trim": "fstrim-all",
            "tune:package-cache": "dnf-clean-all",
        }.get(key)
        if maintenance_action:
            button = self.findChild(QPushButton, f"healthAction_{maintenance_action}")
            if button is not None:
                button.setFocus()
                return True
        # Task catalog IDs (``fix:system-slow``) and the troubleshooting
        # widget's symptom IDs (``system-slow``) are deliberately distinct.
        # Resolve both forms through the closed profile mapping so goal search
        # never lands on an unfocused Fix page.
        index = self.profile_selector.findData(key)
        if index < 0 and key.startswith("fix:"):
            profile_id = key.removeprefix("fix:").replace("-", "_")
            for row in range(self.profile_selector.count()):
                symptom_id = str(self.profile_selector.itemData(row) or "")
                if symptom_id == key.removeprefix("fix:"):
                    index = row
                    break
                try:
                    if self._selected_symptom_for_id(symptom_id)[2] == profile_id:
                        index = row
                        break
                except (IndexError, StopIteration, TypeError, ValueError):
                    continue
        if index < 0:
            self.focus_selected_symptom()
            return key in {"fix", "fix:overview"}
        self.profile_selector.setCurrentIndex(index)
        self.focus_selected_symptom()
        return True

    def _selected_symptom_for_id(self, symptom_id: str):
        """Return the closed troubleshooting tuple for a symptom ID."""
        return next(symptom for symptom in self._SYMPTOMS if symptom[0] == symptom_id)


FixWorkflowWidget = FixWorkflowPage
FixPage = FixWorkflowPage


__all__ = ["FixPage", "FixWorkflowPage", "FixWorkflowWidget"]
