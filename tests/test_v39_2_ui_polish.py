"""Regression tests for v39.2.0 UI/UX polish, scaling, borders, and copy."""

from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QStyle,
    QStyleOptionToolButton,
    QToolButton,
)

from core.insights.engine import InsightsEngine
from core.context.service import SystemContextService
from core.tasks.guides import GUIDES_BY_ID
from services.system.dashboard import DashboardSnapshot
from ui.design import ThemeManager
from ui.doctor import DependencyDoctor
from ui.fingerprint_dialog import FingerprintDialog
from ui.guide_panel import GuidePanel
from ui.main_window_guides import GuideNavigationMixin
from ui.notification_panel import NotificationCard, NotificationPanel
from ui.notification_toast import NotificationToast
from ui.overview_page import OverviewPage
from ui.presentation import (
    action_display_name,
    desktop_display_name,
    format_update_sources_summary,
)


class TestV392StylesheetContracts(unittest.TestCase):
    """Verify base.qss control subcontrols, border tokens, and deduplication."""

    def test_qss_defines_menu_button_and_combobox_subcontrols(self) -> None:
        qss = ThemeManager().stylesheet("dark")
        self.assertIn("QToolButton::menu-button", qss)
        self.assertIn("QToolButton#resumeGuideButton", qss)
        self.assertIn("QComboBox QAbstractItemView", qss)
        self.assertIn("QPushButton#tweaksSubview_settings:checked", qss)
        self.assertIn("QCheckBox::indicator:checked", qss)
        self.assertIn("QRadioButton::indicator:checked", qss)
        self.assertIn('QWidget#suggestionRow[divider="true"]', qss)
        self.assertIn('QWidget#maintenanceColumn[divider="true"]', qss)

    def test_qss_has_no_duplicate_page_header_or_install_review_blocks(self) -> None:
        raw_qss = (
            Path(__file__).resolve().parents[1]
            / "loofi-fedora-tweaks"
            / "assets"
            / "base.qss"
        ).read_text(encoding="utf-8")
        self.assertEqual(raw_qss.count("QFrame#pageHeader {"), 1)
        self.assertEqual(raw_qss.count("QFrame#statusBar {"), 1)
        self.assertEqual(raw_qss.count("QFrame#installReviewCard {"), 1)
        self.assertEqual(raw_qss.count('QLabel#settingRowFeedback[feedbackKind="saved"] {'), 1)

    def test_legacy_qss_backups_are_removed(self) -> None:
        assets = Path(__file__).resolve().parents[1] / "loofi-fedora-tweaks" / "assets"
        self.assertFalse((assets / "light.qss.bak").exists())
        self.assertFalse((assets / "modern.qss.bak").exists())


class TestV392HumanReadableCopy(unittest.TestCase):
    """Ensure everyday surfaces never leak raw slugs or internal status tokens."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_desktop_and_action_display_helpers(self) -> None:
        self.assertEqual(desktop_display_name("kde"), "KDE Plasma")
        self.assertEqual(desktop_display_name("gnome"), "GNOME")
        self.assertEqual(desktop_display_name("KDE Plasma"), "KDE Plasma")

        resolved = action_display_name("set-kde-translucency")
        self.assertEqual(resolved, "Window translucency")
        fallback = action_display_name("set-kde-example-tweak")
        self.assertEqual(fallback, "Set KDE example tweak")

        summary = format_update_sources_summary(
            (
                {"source": "system", "status": "up_to_date", "count": 0, "stale": False},
                {"source": "flatpak", "status": "unchecked", "count": 0, "stale": False},
                {"source": "firmware", "status": "available", "count": 2, "stale": False},
            )
        )
        self.assertIn("System: up to date", summary)
        self.assertIn("Flatpak: not checked", summary)
        self.assertIn("Firmware: 2 available", summary)
        self.assertNotIn("up_to_date", summary)
        self.assertNotIn("unchecked", summary)

    def test_insights_engine_formats_readable_update_staleness_reason(self) -> None:
        maintenance = {
            "updates": {
                "status": "recorded",
                "detail": "system: up_to_date (0); flatpak: unchecked (0); firmware: up_to_date (0)",
                "sampled_at": 1000.0,
                "sources": (
                    {"source": "system", "status": "up_to_date", "count": 0, "sampled_at": 1000.0, "stale": False},
                    {"source": "flatpak", "status": "unchecked", "count": 0, "sampled_at": None, "stale": False},
                    {"source": "firmware", "status": "up_to_date", "count": 0, "sampled_at": 1000.0, "stale": False},
                ),
            }
        }
        ctx = SystemContextService().build(maintenance=maintenance, now=1005.0)
        insights = InsightsEngine().evaluate(ctx)
        update_insight = next(item for item in insights if item.id == "update-check")
        self.assertNotIn("up_to_date", update_insight.why)
        self.assertNotIn("unchecked", update_insight.why)
        self.assertIn("Flatpak: not checked", update_insight.why)

    def test_overview_renders_clean_desktop_activity_and_dividers(self) -> None:
        page = OverviewPage()
        self.addCleanup(page.deleteLater)
        snapshot = DashboardSnapshot(
            metrics=(),
            identity={"hostname": "fedora-laptop", "os": "Fedora Linux 45", "desktop": "kde", "cpu": "i5"},
            collected_at=1000.0,
            maintenance={
                "updates": {
                    "status": "recorded",
                    "detail": "system: up_to_date (0); flatpak: unchecked (0)",
                    "sampled_at": 1000.0,
                    "sources": (
                        {"source": "system", "status": "up_to_date", "count": 0, "sampled_at": 1000.0, "stale": False},
                        {"source": "flatpak", "status": "unchecked", "count": 0, "sampled_at": None, "stale": False},
                    ),
                },
                "activity": {
                    "status": "succeeded",
                    "detail": "set-kde-translucency",
                    "sampled_at": 1000.0,
                },
            },
        )
        page.set_snapshot(snapshot)
        self.assertIn("KDE Plasma", page.identity.text())
        self.assertNotIn(" · kde · ", page.identity.text())

        activity_text = page._maintenance["activity"][1].text()
        self.assertNotIn("set-kde-translucency", activity_text)
        self.assertIn("Window translucency", activity_text)

        self.assertGreaterEqual(len(page._next_step_rows), 2)
        self.assertFalse(bool(page._next_step_rows[0].property("divider")))
        self.assertTrue(bool(page._next_step_rows[1].property("divider")))


class TestV392ScalingAndControls(unittest.TestCase):
    """Verify Guide button subcontrol clearance, compact GuidePanel, and resizable dialogs."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])
        cls._prev_stylesheet = cls.app.styleSheet()
        ThemeManager().apply(cls.app, "dark")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.app.setStyleSheet(cls._prev_stylesheet)

    def test_guide_button_text_clears_menu_subcontrol(self) -> None:
        frame = QFrame()
        frame.actions_layout = QHBoxLayout(frame)
        owner = SimpleNamespace(
            tr=lambda value: value,
            _breadcrumb_frame=frame,
            _continue_guide_from_shell=lambda: None,
            _resume_active_guide=lambda: None,
        )
        GuideNavigationMixin._setup_guide_controls(owner)
        with patch("core.tasks.guides.GuideProgressStore") as store:
            store.return_value.read.return_value = SimpleNamespace(steps={})
            GuideNavigationMixin._set_active_guide(owner, "maintain-your-system")
        frame.show()
        self.app.processEvents()
        try:
            button: QToolButton = owner._resume_guide_button
            option = QStyleOptionToolButton()
            button.initStyleOption(option)
            label_rect = button.style().subControlRect(
                QStyle.ComplexControl.CC_ToolButton,
                option,
                QStyle.SubControl.SC_ToolButton,
                button,
            )
            required = button.fontMetrics().horizontalAdvance(button.text())
            self.assertLessEqual(required, label_rect.width())
        finally:
            frame.close()

    def test_guide_panel_uses_responsive_selector_row(self) -> None:
        panel = GuidePanel()
        self.addCleanup(panel.close)
        guide = GUIDES_BY_ID["maintain-your-system"]
        self.assertTrue(panel.open_guide(guide.id))
        panel.resize(900, 400)
        self.app.processEvents()
        self.assertEqual(panel._selector_row.direction(), panel._selector_row.Direction.LeftToRight)

    def test_toast_panel_and_dialogs_are_scalable_and_plain_text(self) -> None:
        toast = NotificationToast()
        self.addCleanup(toast.close)
        self.assertGreater(toast.maximumWidth(), toast.minimumWidth())

        notif = SimpleNamespace(
            id="n1",
            title="<img src=x> Alert",
            message="<b>Body</b>",
            timestamp=1000.0,
        )
        card = NotificationCard(notif)
        self.addCleanup(card.close)
        labels = card.findChildren(QLabel)
        self.assertTrue(any(lbl.text() == "<img src=x> Alert" and lbl.textFormat() == Qt.TextFormat.PlainText for lbl in labels))

        with patch("utils.notification_center.NotificationCenter.get_recent", return_value=[]), \
             patch("utils.notification_center.NotificationCenter.get_unread_count", return_value=0):
            panel = NotificationPanel()
            self.addCleanup(panel.close)
            self.assertGreaterEqual(panel.minimumWidth(), NotificationPanel.PANEL_WIDTH)

        with patch("ui.doctor.cached_which", return_value="/usr/bin/true"), \
             patch("ui.doctor.SystemManager.get_package_manager", return_value="dnf5"):
            doctor = DependencyDoctor()
            self.addCleanup(doctor.close)
            self.assertNotEqual(doctor.minimumSize(), doctor.maximumSize())

        dialog = FingerprintDialog()
        self.addCleanup(dialog.close)
        self.assertNotEqual(dialog.minimumSize(), dialog.maximumSize())
        self.assertTrue(dialog.lbl_status.wordWrap())

    def test_security_tab_log_and_firewall_actions_do_not_crash_on_plain_text_edit(self) -> None:
        from ui.security_tab import SecurityTab

        score_obs = SimpleNamespace(
            status="complete",
            score=90,
            rating="Good",
            open_ports=0,
            risky_ports=0,
            ports_status="ok",
            firewall_running=True,
            firewall_status="running",
            recommendations=(),
            error="",
            observed_at="2026-12-29 15:24:00",
        )
        fw_obs = SimpleNamespace(status="running", error="", observed_at="2026-12-29 15:24:00")
        ports_obs = SimpleNamespace(status="complete", ports=(), error="", observed_at="2026-12-29 15:24:00")
        with patch("ui.security_tab.PortAuditor.get_security_score", return_value=score_obs), \
             patch("ui.security_tab.PortAuditor.observe_ports", return_value=ports_obs) if hasattr(__import__("services.network", fromlist=["PortAuditor"]).PortAuditor, "observe_ports") else patch("ui.security_tab.PortAuditor.scan_ports", return_value=ports_obs), \
             patch("ui.security_tab.PortAuditor.observe_firewalld", return_value=fw_obs), \
             patch("ui.security_tab.USBGuardManager.is_installed", return_value=False), \
             patch("ui.security_tab.SandboxManager.is_firejail_installed", return_value=False), \
             patch("ui.security_tab.SandboxManager.is_bubblewrap_installed", return_value=False):
            tab = SecurityTab()
            self.addCleanup(tab.close)
            emitted: list[tuple[str, object]] = []
            tab.actionCenterRequested.connect(lambda action_id, params: emitted.append((action_id, params)))

            tab._check_firewall_status()
            tab._enable_firewall()

            self.assertIn("Firewall is running.", tab.log_text.toPlainText())
            self.assertIn("Firewall is running.", tab.firewall_status_label.text())
            self.assertFalse(tab.firewall_status_label.isHidden())
            self.assertEqual(emitted, [("enable-firewall-service", {})])


if __name__ == "__main__":
    unittest.main()
