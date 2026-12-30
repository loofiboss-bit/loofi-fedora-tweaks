"""Presentation-only Install workflow for the v29 utility shell.

The widget owns discovery, filtering, selection, and review presentation. It
never invokes a package manager. ``bundleReviewRequested`` is the hand-off to
the shared operation controller owned by the application shell.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any, cast

from core.tasks import (
    ApplicationCatalog,
    ApplicationContext,
    ApplicationEligibility,
    ApplicationRecord,
)
from PyQt6.QtCore import QEvent, QObject, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QIcon, QKeyEvent
from PyQt6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QLineEdit, QPushButton, QScrollArea, QStyleOptionViewItem, QStyledItemDelegate, QTabBar, QVBoxLayout, QWidget

from ui.components import Card, DetailsDisclosure, InlineNotice, PageScaffold, PrimaryButton, StatusBadge
from ui.icon_pack import get_qicon
from ui.install_workflow_catalog import ApplicationDiscoveryMixin


class ApplicationRowDelegate(QStyledItemDelegate):
    """The rich row checkbox is the only visible selection affordance."""

    def initStyleOption(self, option, index) -> None:
        super().initStyleOption(option, index)
        option.features &= ~QStyleOptionViewItem.ViewItemFeature.HasCheckIndicator


class ApplicationViewTabs(QTabBar):
    """Named application tabs with the former selector's tiny data API."""

    def currentData(self) -> str:
        return str(self.tabData(self.currentIndex()) or "")

    def findData(self, value: str) -> int:
        return next((index for index in range(self.count()) if self.tabData(index) == value), -1)

    def keyPressEvent(self, event: QKeyEvent | None) -> None:
        if event is not None and event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            delta = -1 if event.key() == Qt.Key.Key_Up else 1
            self.setCurrentIndex((self.currentIndex() + delta) % self.count())
            event.accept()
            return
        super().keyPressEvent(event)


class InstallWorkflowPage(ApplicationDiscoveryMixin, QWidget):
    """Searchable curated application selection with an explicit review step."""

    bundleReviewRequested = pyqtSignal(object)
    resultUpdated = pyqtSignal(object)
    actionReviewRequested = pyqtSignal(str, object)
    nativeSettingsRequested = pyqtSignal(object)
    stopped = pyqtSignal()
    # Compatibility signal for older route adapters.  It is never rendered as
    # a normal CTA; the visible review button always owns this page's primary
    # action.
    routeRequested = pyqtSignal(str)
    contextRouteRequested = pyqtSignal(str, object)

    def __init__(
        self,
        *,
        catalog: ApplicationCatalog | None = None,
        context: ApplicationContext | None = None,
        source_status_service: Any | None = None,
        installed_service: Any | None = None,
        discovery_service: Any | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.catalog = catalog or ApplicationCatalog()
        self.context = replace(context, unknown_sources=frozenset({"flatpak", "fedora"})) if context is not None and installed_service is not None else context
        self._source_status_service = source_status_service
        self._source_status_adapter: Any | None = None
        self._rows: dict[str, tuple[ApplicationRecord, ApplicationEligibility, QListWidgetItem]] = {}
        self._row_context: ApplicationContext | None = None
        self._catalog_rows_initialized = False
        self._visible_limit = 24
        self._filter_key: tuple[object, ...] = ()
        self._selected_ids: set[str] = set()
        self._show_selected = False
        self._row_checks: dict[str, QCheckBox] = {}
        self._last_bundle: object | None = None
        self._last_outcome: object | None = None
        self._compat_primary_button: QPushButton | None = None
        self.setObjectName("installWorkflowPage")
        self.setAccessibleName(self.tr("Install applications"))
        self.setAccessibleDescription(self.tr("Search the curated application catalog, review a selection, and install it."))

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.scaffold = PageScaffold(
            self.tr("Install"),
            self.tr("Find trusted applications, review their source, and install them together."),
            fluid=True,
        )
        self.owns_scroll = True
        self.body_scroll = QScrollArea(self)
        self.body_scroll.setObjectName("installBodyScroll")
        self.body_scroll.setWidgetResizable(True)
        self.body_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.body_scroll.setWidget(self.scaffold)
        self.body_scroll.setMinimumHeight(0)
        root.addWidget(self.body_scroll, 1)

        self.intro = Card()
        self.intro.setProperty("surfaceRole", "toolbar")
        self.intro.body.setContentsMargins(0, 0, 0, 4)
        self.intro.body.setSpacing(8)
        self.scaffold.add_widget(self.intro)

        self.view_tabs = ApplicationViewTabs()
        self.view_tabs.setObjectName("applicationViewTabs")
        self.view_tabs.setAccessibleName(self.tr("Application view"))
        self.view_tabs.setExpanding(False)
        self.view_tabs.addTab(self.tr("Catalog"))
        self.view_tabs.addTab(self.tr("Installed"))
        self.view_tabs.addTab(self.tr("Sources"))
        self.view_tabs.setTabData(0, "catalog")
        self.view_tabs.setTabData(1, "installed")
        self.view_tabs.setTabData(2, "sources")
        self.view_tabs.currentChanged.connect(self._set_application_view)
        self.intro.add_widget(self.view_tabs)
        # Compatibility alias retained for existing route adapters.
        self.view_filter = self.view_tabs

        self.search_input = QLineEdit()
        self.search_input.setObjectName("installApplicationSearch")
        self.search_input.setPlaceholderText(self.tr("Search applications…"))
        self.search_input.setAccessibleName(self.tr("Search applications"))
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self._refresh_rows)
        filter_row = QHBoxLayout()
        filter_row.setContentsMargins(0, 0, 0, 0)
        filter_row.setSpacing(8)
        filter_row.addWidget(self.search_input, 1)
        self.category_filter = QComboBox()
        self.category_filter.setObjectName("installCategoryFilter")
        self.category_filter.setAccessibleName(self.tr("Application category"))
        self.category_filter.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.category_filter.setMinimumContentsLength(12)
        self.category_filter.addItem(self.tr("All categories"), "")
        for category in self.catalog.categories():
            self.category_filter.addItem(category, category)
        self.category_filter.setMinimumWidth(
            max(
                self.category_filter.fontMetrics().horizontalAdvance(self.category_filter.itemText(i))
                for i in range(self.category_filter.count())
            ) + 56
        )
        self.category_filter.currentIndexChanged.connect(self._refresh_rows)
        filter_row.addWidget(self.category_filter)
        self.intro.body.addLayout(filter_row)

        self.flathub_status_card = Card()
        self.flathub_status_card.setObjectName("installFlathubStatus")
        self.flathub_status_card.body.setContentsMargins(12, 8, 12, 8)
        self.flathub_status_card.body.setSpacing(4)
        self.flathub_system_status = QLabel(self.tr("System scope: Status not checked yet"))
        self.flathub_system_status.setWordWrap(True)
        self.flathub_system_status.setObjectName("installFlathubSystemStatus")
        self.flathub_system_status.setAccessibleName(self.tr("Flathub system scope status"))
        self.flathub_user_status = QLabel(self.tr("User scope: Status not checked yet"))
        self.flathub_user_status.setWordWrap(True)
        self.flathub_user_status.setObjectName("installFlathubUserStatus")
        self.flathub_user_status.setAccessibleName(self.tr("Flathub user scope status"))
        source_bar = QHBoxLayout()
        source_bar.setContentsMargins(0, 0, 0, 0)
        source_bar.setSpacing(8)
        source_copy = QVBoxLayout()
        source_copy.setContentsMargins(0, 0, 0, 0)
        source_copy.setSpacing(2)
        self.flathub_summary = QLabel(self.tr("Source status has not been checked."))
        self.flathub_summary.setObjectName("installFlathubSummary")
        self.flathub_summary.setWordWrap(True)
        self.flathub_summary.setProperty("supportingText", True)
        source_copy.addWidget(self.flathub_summary)
        self.dnf_source_summary = QLabel(self.tr("DNF sources: status not checked."))
        self.dnf_source_summary.setObjectName("installDnfSourceSummary")
        self.dnf_source_summary.setAccessibleName(self.tr("Compact DNF package source status"))
        self.dnf_source_summary.setWordWrap(True)
        self.dnf_source_summary.setProperty("supportingText", True)
        source_copy.addWidget(self.dnf_source_summary)
        source_bar.addLayout(source_copy, 1)
        self.flathub_details = DetailsDisclosure(summary=self.tr("Show source setup details"))
        self.flathub_details.add_widget(self.flathub_system_status)
        self.flathub_details.add_widget(self.flathub_user_status)
        # Detailed per-scope and DNF source data belongs in the Sources tab.
        self.flathub_details.hide()
        self.flathub_refresh_button = QPushButton(self.tr("Refresh Flathub status"))
        self.flathub_refresh_button.setObjectName("installFlathubRefresh")
        self.flathub_refresh_button.setAccessibleName(self.tr("Refresh Flathub source status"))
        self.flathub_refresh_button.clicked.connect(self.refresh_flathub_status)
        source_bar.addWidget(self.flathub_refresh_button, 0, Qt.AlignmentFlag.AlignVCenter)
        self.flathub_guidance_button = QPushButton(self.tr("Review Flathub setup guidance"))
        self.flathub_guidance_button.setObjectName("installFlathubGuidance")
        self.flathub_guidance_button.setAccessibleName(self.tr("Review Flathub setup instructions"))
        self.flathub_guidance_button.clicked.connect(lambda: self.routeRequested.emit("software:repos"))
        self.flathub_guidance_button.hide()
        source_bar.addWidget(self.flathub_guidance_button, 0, Qt.AlignmentFlag.AlignVCenter)
        self.flathub_status_card.body.addLayout(source_bar)
        self.scaffold.add_widget(self.flathub_status_card)

        self.state_notice = InlineNotice(
            self.tr("Select applications"),
            self.tr("Choose one or more applications, then review the exact sources and identifiers."),
            kind="info",
        )
        self.state_notice.setObjectName("installWorkflowState")
        self.state_notice.hide()
        self.intro.add_widget(self.state_notice)
        self.match_summary = QLabel()
        self.match_summary.setObjectName("installMatchSummary")
        self.intro.add_widget(self.match_summary)

        self.application_list = QListWidget()
        self.application_list.setItemDelegate(ApplicationRowDelegate(self.application_list))
        self.application_list.setObjectName("installApplicationList")
        self.application_list.setAccessibleName(self.tr("Curated application catalog"))
        self.application_list.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.application_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.application_list.setSizeAdjustPolicy(QListWidget.SizeAdjustPolicy.AdjustToContents)
        self.application_list.setSelectionMode(QListWidget.SelectionMode.NoSelection)
        self.application_list.itemChanged.connect(self._on_item_changed)
        viewport = self.application_list.viewport()
        if viewport is not None:
            viewport.installEventFilter(self)

        self.scaffold.add_widget(self.application_list, 1)
        self.more_apps = QPushButton()
        self.more_apps.clicked.connect(self._show_more_apps)
        self.scaffold.add_widget(self.more_apps)
        self.catalog_empty_handoff = None
        from ui.installed_applications import InstalledApplicationsCard
        self.installed_card = InstalledApplicationsCard(service=installed_service, parent=self)
        self.installed_card.actionReviewRequested.connect(self.actionReviewRequested.emit)
        self.installed_card.updates.checkStarted.connect(lambda: self.body_scroll.ensureWidgetVisible(self.installed_card.updates))
        self.installed_card.routeRequested.connect(self.contextRouteRequested.emit)
        self.installed_card.nativeSettingsRequested.connect(self.nativeSettingsRequested.emit)
        self.installed_card.inventoryUpdated.connect(self._apply_installed_inventory)
        self.installed_card.stopped.connect(self._notify_stopped)
        self.installed_card.hide()
        self.scaffold.add_widget(self.installed_card)
        from ui.software_sources import SoftwareSourcesWidget
        from services.software.source_status import SoftwareSourceStatusService
        from ui.native_handoff_card import ManagedNativeHandoffCard
        from core.catalog_models import NativeHandoffId

        self.catalog_empty_handoff = ManagedNativeHandoffCard(
            NativeHandoffId.SOFTWARE_CENTER,
            title=self.tr("Find more applications"),
            description=self.tr(
                "The curated catalog does not include every Fedora application. Browse in your desktop software manager; Loofi will not choose or install an application for you."
            ),
            button_text=self.tr("Open Discover or GNOME Software"),
            parent=self,
        )
        self.catalog_empty_handoff.setObjectName("catalogEmptySoftwareHandoff")
        self.catalog_empty_handoff.hide()
        self.catalog_empty_handoff.stopped.connect(self._notify_stopped)
        self.scaffold.add_widget(self.catalog_empty_handoff)

        self.sources_widget = SoftwareSourcesWidget(service=source_status_service if isinstance(source_status_service, SoftwareSourceStatusService) else None, parent=self)
        self.sources_widget.hide()
        if source_status_service is not None:
            self.sources_widget.refresh_button.clicked.disconnect()
            self.sources_widget.refresh_button.clicked.connect(self.refresh_flathub_status)
        self.sources_widget.actionReviewRequested.connect(self.actionReviewRequested.emit)
        self.sources_widget.snapshotChanged.connect(self._apply_dnf_source_badges)
        self.sources_widget.stopped.connect(self._notify_stopped)
        self.scaffold.add_widget(self.sources_widget)
        self.dnf_source_status = QLabel(self.tr("DNF source status has not been checked."))
        self.dnf_source_status.setWordWrap(True)
        self.flathub_details.add_widget(self.dnf_source_status)
        self.default_apps_handoff = ManagedNativeHandoffCard(
            NativeHandoffId.DEFAULT_APPLICATIONS, title=self.tr("Default applications"),
            description=self.tr("Choose default applications in KDE System Settings."),
            button_text=self.tr("Open default applications"), parent=self,
        )
        self.default_apps_handoff.stopped.connect(self._notify_stopped)
        self.scaffold.add_widget(self.default_apps_handoff)

        self.review_card = Card()
        self.review_card.setObjectName("installReviewCard")
        self.review_card.body.setContentsMargins(24, 10, 24, 10)
        self.review_card.body.setSpacing(0)
        review_row = QHBoxLayout()
        review_row.setContentsMargins(0, 0, 0, 0)
        review_row.setSpacing(8)
        self.review_summary = QLabel(self.tr("No applications selected."))
        self.review_summary.setObjectName("installReviewSummary")
        self.review_summary.setWordWrap(True)
        review_row.addWidget(self.review_summary, 1)
        self.show_selected_button = QPushButton(self.tr("Show selected"))
        self.show_selected_button.setObjectName("installShowSelected")
        self.show_selected_button.setAccessibleName(self.tr("Show all selected applications"))
        self.show_selected_button.setCheckable(True)
        self.show_selected_button.toggled.connect(self._toggle_selected_view)
        review_row.addWidget(self.show_selected_button)
        self.clear_selection_button = QPushButton(self.tr("Clear selection"))
        self.clear_selection_button.setObjectName("installClearSelection")
        self.clear_selection_button.clicked.connect(self.clear_selection)
        review_row.addWidget(self.clear_selection_button)
        self.review_button = PrimaryButton(
            self.tr("Review selected applications"),
            description=self.tr("Create a reviewable install bundle without running it."),
        )
        self.review_button.setObjectName("installReviewButton")
        self.review_button.clicked.connect(self.review_selection)
        review_row.addWidget(self.review_button)
        self.review_card.body.addLayout(review_row)
        root.addWidget(self.review_card)

        self.results_card = Card(
            self.tr("Results"),
            self.tr("Each application keeps its own terminal result and recovery guidance."),
        )
        self.results_card.setObjectName("installResultsCard")
        self.results_list = QListWidget()
        self.results_list.setObjectName("installResultsList")
        self.results_list.setAccessibleName(self.tr("Application install results"))
        self.results_list.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.results_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.results_card.add_widget(self.results_list)
        self.results_card.hide()
        self.scaffold.add_widget(self.results_card)
        self.scaffold.content_layout.addStretch()
        self._init_discovery(discovery_service)
        self._refresh_rows()
        if installed_service is not None:
            self.installed_card.refresh()
        if self._source_status_service is not None:
            self.refresh_flathub_status()

    @property
    def busy(self) -> bool:
        return (self._discovery_adapter.busy or self.installed_card.busy or self.sources_widget.busy or self.default_apps_handoff.busy
                or (self.catalog_empty_handoff is not None and self.catalog_empty_handoff.busy)
                or (self._source_status_adapter is not None and self._source_status_adapter.busy))

    def request_stop(self) -> None:
        self._discovery_adapter.cancel()
        self.installed_card.request_stop()
        self.sources_widget.request_stop()
        self.default_apps_handoff.request_stop()
        if self.catalog_empty_handoff is not None:
            self.catalog_empty_handoff.request_stop()
        if self._source_status_adapter is not None:
            self._source_status_adapter.cancel()

    def _notify_stopped(self) -> None:
        if not self.busy:
            self.stopped.emit()

    def cleanup(self, timeout_ms: int = 1000) -> bool:
        self.request_stop()
        installed_stopped = self.installed_card.cleanup(timeout_ms)
        source_stopped = self._source_status_adapter is None or self._source_status_adapter.close(timeout_ms)
        sources_stopped = self.sources_widget.cleanup(timeout_ms)
        handoff_stopped = self.default_apps_handoff.cleanup(timeout_ms)
        empty_handoff_stopped = self.catalog_empty_handoff is None or self.catalog_empty_handoff.cleanup(timeout_ms)
        discovery_stopped = self._discovery_adapter.close(timeout_ms)
        return discovery_stopped and installed_stopped and source_stopped and sources_stopped and handoff_stopped and empty_handoff_stopped

    def _set_application_view(self, *_args: Any) -> None:
        current_view = str(self.view_tabs.tabData(self.view_tabs.currentIndex()) or "catalog")
        installed = current_view == "installed"
        sources = current_view == "sources"
        selected_view = self._show_selected and not installed and not sources
        self.installed_card.setVisible(installed)
        self.sources_widget.setVisible(sources)
        self.default_apps_handoff.setVisible(not sources)
        if self.catalog_empty_handoff is not None:
            has_visible_catalog_row = any(not item.isHidden() for _record, _eligibility, item in self._rows.values())
            self.catalog_empty_handoff.setVisible(not installed and not sources and not has_visible_catalog_row)
        self.flathub_status_card.setVisible(not installed and not sources)
        self.application_list.setVisible(not installed and not sources)
        self.review_card.setVisible(not installed and not sources)
        self.search_input.setVisible(not sources)
        self.search_input.setPlaceholderText(self.tr("Search installed applications…") if installed else self.tr("Search applications…"))
        self.discovery_disclosure.setVisible(not installed and not sources)
        self.discovery_toggle.setVisible(not installed and not sources)
        self.discovery_cancel.setVisible(not installed and not sources and self._discovery_adapter.busy)
        self.category_filter.setVisible(not installed and not sources)
        self.match_summary.setVisible(not installed and not sources and not selected_view)
        if installed:
            self.installed_card.set_search(self.search_input.text())
        self._refresh_rows()
        scroll_bar = self.body_scroll.verticalScrollBar()
        if scroll_bar is not None:
            QTimer.singleShot(0, lambda: scroll_bar.setValue(0))
        if sources and self.sources_widget.snapshot is None and not (self._source_status_adapter and self._source_status_adapter.busy):
            if self._source_status_service is None:
                self.sources_widget.refresh()
            else:
                self.refresh_flathub_status()

    def focus_sources(self, source_id: str = "") -> None:
        self._select_view("sources")
        if source_id:
            self.sources_widget.focus_source(source_id)
        else:
            self.sources_widget.search.setFocus()

    def _apply_dnf_source_badges(self, snapshot: object) -> None:
        from services.software.source_status import DnfSourceSnapshot, SoftwareSourceStatusService

        if not isinstance(snapshot, DnfSourceSnapshot):
            return
        labels = {"rpmfusion-free": self.tr("RPM Fusion Free"), "rpmfusion-nonfree": self.tr("RPM Fusion Nonfree"), "loofi-copr": self.tr("Loofi COPR")}
        states = {"enabled": self.tr("Enabled"), "disabled": self.tr("Not enabled"), "unknown": self.tr("Unknown")}
        self.dnf_source_status.setText("\n".join(
            f"{labels[status.source_id]}: {states[status.state.value]}" for status in SoftwareSourceStatusService.badges_from_sources(snapshot)
        ) + "\n" + self.tr("Observed: %1").replace("%1", snapshot.observed_at))
        compact = " · ".join(
            f"{labels[status.source_id]}: {states[status.state.value]}"
            for status in SoftwareSourceStatusService.badges_from_sources(snapshot)
        )
        self.dnf_source_summary.setText(
            self.tr("DNF sources: %1").replace("%1", compact or self.tr("No configured sources found."))
        )
        self.dnf_source_summary.setAccessibleDescription(self.dnf_source_summary.text())

    def _apply_source_observation(self, observation: object) -> None:
        from services.software.source_status import DnfSourceSnapshot

        if isinstance(observation, tuple) and len(observation) == 2 and isinstance(observation[0], DnfSourceSnapshot):
            self.sources_widget.set_snapshot(observation[0])
            self._apply_flathub_statuses(observation[1])
        else:
            self._apply_flathub_statuses(observation)

    def _apply_installed_inventory(self, inventory: object) -> None:
        if self.context is not None:
            self.context = replace(self.context, installed_ids=getattr(inventory, "installed_ids", frozenset()), unknown_sources=getattr(inventory, "unknown_sources", frozenset()))
            if self._discovery_snapshot is not None:
                self._replace_discovery_catalog()
            else:
                self._refresh_rows()

    def refresh_installed_applications(self) -> None:
        self.installed_card.refresh()
        if self.discovery_toggle.isChecked():
            self.refresh_application_metadata()

    def refresh_flathub_status(self) -> None:
        """Read local Flathub scopes on a worker and keep failures explicit."""
        if self._source_status_service is None:
            return
        if self._source_status_adapter is None:
            from ui.operation_worker import OperationControllerQtAdapter

            self._source_status_adapter = OperationControllerQtAdapter(parent=self)
            self._source_status_adapter.finished.connect(self._apply_source_observation)
            self._source_status_adapter.failed.connect(self._flathub_status_failed)
            self._source_status_adapter.stopped.connect(lambda: self.flathub_refresh_button.setEnabled(True))
            self._source_status_adapter.stopped.connect(lambda: self.sources_widget.refresh_button.setEnabled(True))
            self._source_status_adapter.stopped.connect(self._notify_stopped)
        if self._source_status_adapter.busy:
            return
        self.flathub_refresh_button.setEnabled(False)
        self.sources_widget.refresh_button.setEnabled(False)
        self.flathub_system_status.setText(self.tr("System scope: Checking…"))
        self.flathub_user_status.setText(self.tr("User scope: Checking…"))
        self.flathub_guidance_button.hide()
        from services.software.source_status import SoftwareSourceStatusService
        reader = self._source_status_service.combined_snapshot if isinstance(self._source_status_service, SoftwareSourceStatusService) else self._source_status_service.snapshot
        self._source_status_adapter.start(reader)

    def _apply_flathub_statuses(self, statuses: object) -> None:
        """Render system and user remote state without conflating unknown and disabled."""
        found: dict[str, object] = {}
        for status in statuses if isinstance(statuses, (tuple, list)) else ():
            if getattr(status, "source_id", "") == "flathub":
                found[str(getattr(getattr(status, "scope", None), "value", ""))] = status
        for scope, label in (("system", self.flathub_system_status), ("user", self.flathub_user_status)):
            status = found.get(scope)
            state = str(getattr(getattr(status, "state", None), "value", "unknown"))
            state_text = {
                "enabled": self.tr("Enabled"),
                "disabled": self.tr("Not enabled"),
                "unknown": self.tr("Could not check"),
            }.get(state, self.tr("Could not check"))
            scope_text = self.tr("System scope") if scope == "system" else self.tr("User scope")
            message = f"{scope_text}: {state_text}"
            if state == "unknown":
                reason = getattr(getattr(status, "reason", None), "value", "")
                reason_text = {
                    "tool_unavailable": self.tr("Flatpak is not installed."),
                    "unsupported_backend": self.tr("This Fedora deployment is not supported for this check."),
                    "timeout": self.tr("The source check timed out."),
                    "command_failed": self.tr("The configured sources could not be read."),
                    "invalid_response": self.tr("Flatpak returned an invalid source list."),
                    "probe_failed": self.tr("The source configuration could not be inspected."),
                }.get(str(reason), self.tr("Refresh to check again."))
                message = f"{message} {reason_text}"
            label.setText(message)
            label.setProperty("sourceState", state)
            label.setAccessibleDescription(message)
        system_state = str(getattr(getattr(found.get("system"), "state", None), "value", "unknown"))
        self.flathub_guidance_button.setVisible(system_state != "enabled")
        states = {
            scope: str(getattr(getattr(value, "state", None), "value", "unknown"))
            for scope, value in found.items()
        }
        self.flathub_summary.setText(
            self.tr("System: %1 · User: %2")
            .replace("%1", self._scope_summary(states.get("system", "unknown")))
            .replace("%2", self._scope_summary(states.get("user", "unknown")))
        )

    def _scope_summary(self, state: str) -> str:
        return self.tr({"enabled": "available", "disabled": "not enabled", "unknown": "unknown"}.get(state, "unknown"))

    def _flathub_status_failed(self, _message: str) -> None:
        """Keep an adapter failure distinct from a disabled source."""
        from services.software.source_status import DnfSourceSnapshot, SourceScope, SourceState, SourceStatus, SourceStatusReason

        self.sources_widget.set_snapshot(DnfSourceSnapshot("", reason=SourceStatusReason.PROBE_FAILED))

        self._apply_flathub_statuses((
            SourceStatus("flathub", SourceScope.SYSTEM, SourceState.UNKNOWN, SourceStatusReason.PROBE_FAILED),
            SourceStatus("flathub", SourceScope.USER, SourceState.UNKNOWN, SourceStatusReason.PROBE_FAILED),
        ))

    @property
    def last_bundle(self) -> object | None:
        return self._last_bundle

    @property
    def last_outcome(self) -> object | None:
        return self._last_outcome

    @property
    def primary_button(self) -> QPushButton:
        """Return the visible review CTA, with a hidden legacy route shim.

        Older shell integrations used ``primary_button`` to open the native
        application route.  Keeping a hidden, non-primary shim lets those
        integrations migrate without adding a second visible CTA or bypassing
        the curated review surface.
        """
        if self._compat_primary_button is None:
            button = QPushButton(self)
            button.setObjectName("installLegacyPrimaryButton")
            button.setVisible(False)
            button.clicked.connect(lambda: self.routeRequested.emit("software:apps"))
            self._compat_primary_button = button
        return self._compat_primary_button

    def set_context(self, context: ApplicationContext | None) -> None:
        self.context = context
        if self.context is not None and self.installed_card.service is not None:
            inventory = self.installed_card.inventory
            self.context = replace(self.context, installed_ids=inventory.installed_ids, unknown_sources=inventory.unknown_sources)
        self._refresh_rows()

    def selected_application_ids(self) -> tuple[str, ...]:
        return tuple(
            record.id for record in self.catalog.all(context=self.context)
            if record.id in self._selected_ids
        )

    def _select_view(self, view: str) -> None:
        index = self.view_filter.findData(view)
        if index >= 0:
            self.view_tabs.setCurrentIndex(index)

    def _toggle_selected_view(self, enabled: bool) -> None:
        self._show_selected = bool(enabled)
        self.show_selected_button.setText(self.tr("Back to catalog") if enabled else self.tr("Show selected"))
        self._refresh_rows()

    def clear_selection(self) -> None:
        self._selected_ids.clear()
        for application_id, check in self._row_checks.items():
            check.blockSignals(True)
            check.setChecked(False)
            check.blockSignals(False)
            row = self._rows.get(application_id)
            if row is not None:
                row[2].setCheckState(Qt.CheckState.Unchecked)
        self._show_selected = False
        self.show_selected_button.blockSignals(True)
        self.show_selected_button.setChecked(False)
        self.show_selected_button.blockSignals(False)
        self.show_selected_button.setText(self.tr("Show selected"))
        self._refresh_rows()

    def _show_more_apps(self) -> None:
        self._visible_limit += 24
        self._refresh_rows()

    def _refresh_rows(self, *_args: Any) -> None:
        current_view = str(self.view_tabs.tabData(self.view_tabs.currentIndex()) or "catalog")
        if current_view != "catalog":
            self.more_apps.hide()
        if current_view == "installed":
            self.installed_card.set_search(self.search_input.text())
            return

        query = self.search_input.text()
        category = str(self.category_filter.currentData() or "")
        discovered_view = self.discovery_toggle.isChecked()
        # Validate only actual selections. A metadata catalog can contain
        # thousands of entries and filtering does not change eligibility.
        for key in tuple(self._selected_ids):
            record = self.catalog.get(key)
            if record is None or not self.catalog.eligibility(record, self.context).selectable:
                self._selected_ids.discard(key)
        selected_only = self._show_selected and current_view == "catalog"
        results = self.catalog.search(query, category=category, context=self.context) if not selected_only else ()
        matches = self._selected_ids if selected_only else {record.id for record, _ in results}
        filters = (query, category, discovered_view, selected_only)
        if filters != self._filter_key:
            self._filter_key = filters
            self._visible_limit = 24
        if discovered_view or not self._catalog_rows_initialized or self._row_context != self.context:
            records = self.catalog.all(context=self.context)
            if discovered_view:
                # The selected view must also include choices hidden by the last query.
                records = (tuple(record for record in records if record.id in matches)
                           if selected_only else tuple(record for record, _ in results[:self._visible_limit]))
            self.application_list.blockSignals(True)
            self.application_list.clear()
            self._rows.clear()
            self._row_checks.clear()
            for record in records:
                eligibility = self.catalog.eligibility(record, self.context)
                item = QListWidgetItem(self._row_text(record, eligibility), self.application_list)
                item.setData(Qt.ItemDataRole.UserRole, record.id)
                item.setToolTip(eligibility.reason)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                if eligibility.selectable:
                    item.setCheckState(Qt.CheckState.Checked if record.id in self._selected_ids else Qt.CheckState.Unchecked)
                else:
                    item.setCheckState(Qt.CheckState.Unchecked)
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled)
                self._rows[record.id] = (record, eligibility, item)
            self.application_list.blockSignals(False)
            self._row_context = self.context
            self._catalog_rows_initialized = not discovered_view

        # Keep model identity and selection, materializing rich rows only on demand.
        visible = 0
        self.application_list.blockSignals(True)
        for application_id, (record, eligibility, item) in self._rows.items():
            hidden = application_id not in matches or (not selected_only and visible >= self._visible_limit)
            if not hidden:
                visible += 1
                if application_id not in self._row_checks:
                    self._add_application_row(record, eligibility, item)
            if item.isHidden() != hidden:
                item.setHidden(hidden)
        self.application_list.blockSignals(False)
        count = len(matches)
        self.more_apps.setVisible(current_view == "catalog" and visible < count)
        self.more_apps.setText(self.tr("Show more · %1 of %2 shown").replace("%1", str(visible)).replace("%2", str(count)))
        if self._show_selected and current_view == "catalog":
            self.match_summary.setText(self.tr("%1 selected applications").replace("%1", str(count)) if count else self.tr("No applications selected."))
        else:
            self.match_summary.setText(self.tr("%1 applications").replace("%1", str(count)) if count else self.tr("No applications match. Clear the search or change the category."))
        if self.catalog_empty_handoff is not None:
            self.catalog_empty_handoff.setVisible(
                current_view == "catalog" and count == 0 and not self._show_selected
            )
        self._resize_application_rows()
        self._update_review_summary()

    def _row_text(self, record: ApplicationRecord, eligibility: ApplicationEligibility) -> str:
        return f"{record.name} · {record.source_label} · {self._state_label(eligibility.state)}"

    def _state_label(self, state: str) -> str:
        return self.tr({
            "available": "Ready to review",
            "advanced": "Advanced · reboot may be required",
            "installed": "Installed",
            "offline": "Offline",
            "unavailable": "Unavailable",
        }.get(state, state))

    def _add_application_row(self, record: ApplicationRecord, eligibility: ApplicationEligibility, item: QListWidgetItem) -> None:
        row = QWidget()
        row.setObjectName("applicationRow")

        layout = QHBoxLayout(row)
        layout.setContentsMargins(12, 10, 12, 10)
        check = QCheckBox()
        check.setAccessibleName(self.tr("Select %1").replace("%1", record.name))
        check.setChecked(record.id in self._selected_ids)
        check.setEnabled(eligibility.selectable)
        check.setToolTip(eligibility.reason)
        check.toggled.connect(lambda checked, selected=item: selected.setCheckState(Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked))
        self._row_checks[record.id] = check
        layout.addWidget(check)
        icon = QLabel()
        app_icon = QIcon.fromTheme(record.package_id, QIcon.fromTheme(record.id))
        if app_icon.isNull():
            app_icon = get_qicon("packages-software", size=32)
        icon.setPixmap(app_icon.pixmap(32, 32))
        layout.addWidget(icon, 0, Qt.AlignmentFlag.AlignTop)
        copy = QVBoxLayout()
        title = QLabel(record.name)
        title.setTextFormat(Qt.TextFormat.PlainText)
        title.setObjectName("applicationRowTitle")
        title.setWordWrap(True)
        copy.addWidget(title)
        description = QLabel(self.tr(record.description))
        description.setTextFormat(Qt.TextFormat.PlainText)
        description.setObjectName("applicationRowDescription")
        description.setWordWrap(True)
        copy.addWidget(description)
        badges = QHBoxLayout()
        source_text = record.source_label
        if not record.curated:
            source_text = ("Flatpak · " + str(record.metadata.get("remote", ""))) if record.source == "flatpak" else ("RPM · " + str(record.metadata.get("repo_id", "")))
        source = StatusBadge(self.tr(source_text), kind="info")
        source.setObjectName("applicationSourceBadge")
        badges.addWidget(source)
        scope_text = str(record.metadata.get("installation", "")) if record.source == "flatpak" and not record.curated else (self.tr("Configured Flatpak scope") if record.source == "flatpak" else self.tr("System scope"))
        version = str(record.metadata.get("version", ""))
        scope_label = scope_text + (" · " + self.tr("Available: %1").replace("%1", version) if version else "")
        scope = QLabel(scope_label)
        scope.setTextFormat(Qt.TextFormat.PlainText)
        scope.setObjectName("applicationRowScope")
        scope.setWordWrap(True)
        badges.addWidget(scope)
        status = QLabel(self._state_label(eligibility.state))
        status.setObjectName("applicationStatusLabel")
        status.setWordWrap(True)
        badges.addWidget(status, 1)
        copy.addLayout(badges)
        if not eligibility.selectable:
            reason = QLabel(self.tr(eligibility.reason))
            reason.setWordWrap(True)
            copy.addWidget(reason)
        layout.addLayout(copy, 1)
        # The accessible model retains identity while the widget supplies rich copy.
        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsUserCheckable)
        item.setData(Qt.ItemDataRole.DisplayRole, "")
        accessible = " · ".join((record.name, source_text, scope_label, self._state_label(eligibility.state)))
        row.setAccessibleName(accessible)
        item.setData(Qt.ItemDataRole.AccessibleTextRole, accessible)
        item.setSizeHint(QSize(0, row.sizeHint().height()))
        self.application_list.setItemWidget(item, row)

    def eventFilter(self, watched: QObject | None, event: QEvent | None) -> bool:
        if event is not None and event.type() == QEvent.Type.Resize and watched is self.application_list.viewport():
            self._resize_application_rows()
        return super().eventFilter(watched, event)

    def _resize_application_rows(self) -> None:
        viewport = self.application_list.viewport()
        if viewport is None:
            return
        width = max(1, viewport.width())
        total_height = 0
        for _record, _eligibility, item in self._rows.values():
            if item.isHidden():
                continue
            row = self.application_list.itemWidget(item)
            layout = row.layout() if row is not None else None
            if row is not None and layout is not None:
                height = layout.totalHeightForWidth(width)
                row_height = max(row.sizeHint().height(), height)
                if item.sizeHint().height() != row_height:
                    item.setSizeHint(QSize(0, row_height))
                total_height += row_height
        # Only the body scrolls; the catalog grows to its complete content.
        target_height = max(36, total_height + self.application_list.frameWidth() * 2)
        if self.application_list.minimumHeight() != target_height:
            self.application_list.setFixedHeight(target_height)

    def _update_review_summary(self) -> None:
        selected = self.selected_application_ids()
        self.clear_selection_button.setEnabled(bool(selected))
        self.show_selected_button.setEnabled(bool(selected))
        if not selected:
            self.review_summary.setText(self.tr("No applications selected."))
            self.review_button.setEnabled(False)
            return
        records = [record for item in selected if (record := self.catalog.get(item)) is not None]
        names = [record.name for record in records]
        sources = list(dict.fromkeys(record.source_label for record in records))
        summary_names = ", ".join(names[:3])
        if len(names) > 3:
            summary_names += self.tr(" and %1 more").replace("%1", str(len(names) - 3))
        self.review_summary.setText(self.tr("%1 selected: %2").replace("%1", str(len(names))).replace("%2", summary_names))
        self.review_summary.setText(self.review_summary.text() + " · " + " / ".join(sources))
        self.review_summary.setToolTip(", ".join(names))
        self.review_button.setEnabled(True)

    def _on_item_changed(self, item: QListWidgetItem) -> None:
        application_id = str(item.data(Qt.ItemDataRole.UserRole) or "")
        if item.checkState() is Qt.CheckState.Checked:
            self._selected_ids.add(application_id)
        else:
            self._selected_ids.discard(application_id)
        check = self._row_checks.get(application_id)
        if check is not None:
            check.blockSignals(True)
            check.setChecked(item.checkState() is Qt.CheckState.Checked)
            check.blockSignals(False)
        self._update_review_summary()

    def focus_task(self, task_id: str) -> bool:
        """Focus one application row after a goal-based search result."""
        key = str(task_id or "").strip()
        if key == "install:repositories":
            self.focus_sources()
            return True
        if key == "install:installed":
            index = self.view_filter.findData("installed")
            if index >= 0:
                self.view_filter.setCurrentIndex(index)
            self.search_input.setFocus()
            return index >= 0
        row = self._rows.get(key)
        if row is not None and row[2].isHidden():
            row = None
        if row is None and key.startswith("install:"):
            # Task search results identify the owning goal rather than a
            # particular application.  Focus the first matching source row so
            # keyboard users still land in a useful, bounded selection.
            if key == "install:flatpaks":
                row = next(
                    (candidate for candidate in self._rows.values() if candidate[0].source == "flatpak" and not candidate[2].isHidden()),
                    None,
                )
            elif key == "install:applications":
                row = next((candidate for candidate in self._rows.values() if not candidate[2].isHidden()), None)
        if row is None:
            self.search_input.setFocus()
            return key in {"install:applications", "install:flatpaks"}
        item = row[2]
        self.application_list.setCurrentItem(item)
        widget = self.application_list.itemWidget(item)
        if widget is not None:
            self.body_scroll.ensureWidgetVisible(widget)
        self.application_list.setFocus()
        return True

    def review_selection(self) -> object | None:
        """Build and emit a bundle; no package operation is started here."""
        self._update_review_summary()
        self.state_notice.show()
        selected = self.selected_application_ids()
        if self.context is None:
            self.state_notice.set_notice(
                "warning",
                self.tr("Host verification required"),
                self.tr("Refresh the Fedora profile before reviewing an install."),
            )
            return None
        try:
            selection = self.catalog.build_selection(selected, context=self.context)
        except (KeyError, ValueError) as exc:
            self.state_notice.set_notice("warning", self.tr("Selection needs attention"), str(exc))
            return None
        self._last_bundle = selection.bundle
        self.state_notice.set_notice(
            "info",
            self.tr("Review ready"),
            self.tr("%1 independent operations are ready for confirmation.").replace("%1", str(selection.count)),
        )
        self.bundleReviewRequested.emit(selection)
        return cast(object, selection)

    def set_results(self, outcome: object) -> None:
        """Render per-application results from a BundleOutcome projection."""
        self._last_outcome = outcome
        self.results_list.clear()
        items = getattr(outcome, "items", ())
        for item in items:
            label = str(getattr(item, "status", "unknown")).replace("_", " ").title()
            item_id = str(getattr(item, "item_id", ""))
            record = self.catalog.get(item_id)
            if record is None and self._last_bundle is not None:
                bundle_item = next((candidate for candidate in getattr(self._last_bundle, "items", ()) if candidate.item_id == item_id), None)
                application_id = str(getattr(bundle_item, "metadata", {}).get("application_id", ""))
                record = self.catalog.get(application_id)
            title = record.name if record is not None else str(getattr(item, "action_id", "Application"))
            message = str(getattr(item, "message", ""))
            row = QListWidgetItem(f"{title} · {label}: {message}", self.results_list)
            row.setData(Qt.ItemDataRole.UserRole, str(getattr(item, "item_id", "")))
        self.results_list.setFixedHeight(max(36, sum(self.results_list.sizeHintForRow(index) for index in range(self.results_list.count())) + 4))
        self.results_card.setVisible(bool(items))
        self.resultUpdated.emit(outcome)
        self.refresh_installed_applications()


# Naming aliases used by adapters that call the surface a widget or tab.
InstallWorkflowWidget = InstallWorkflowPage
InstallPage = InstallWorkflowPage


__all__ = ["InstallPage", "InstallWorkflowPage", "InstallWorkflowWidget"]
