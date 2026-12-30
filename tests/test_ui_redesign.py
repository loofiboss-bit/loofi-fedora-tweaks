"""Regression tests for the Loofi Fedora Tweaks UI/UX control-center redesign."""

from __future__ import annotations

import os
import unittest
from dataclasses import asdict
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication, QHBoxLayout, QListView

from core.platform.profile import DeploymentBackend, DesktopEnvironment, PlatformProfile, SessionType
from core.plugins.registry import PluginRegistry
from ui.components.layout import ContentColumn, PageScaffold
from ui.design import DesignTokens, ThemeManager
from ui.fix_workflow import FixWorkflowPage
from ui.install_workflow import InstallWorkflowPage
from ui.main_window import MainWindow
from ui.tweaks_page import TweaksPage
from ui.update_workflow import UpdateWorkflowPage
from utils.settings import AppSettings


PROFILE = PlatformProfile(
    os_id="fedora",
    fedora_version=44,
    variant_id="kde",
    variant_name="Fedora KDE",
    architecture="x86_64",
    desktop=DesktopEnvironment.KDE,
    session_type=SessionType.WAYLAND,
    deployment_backend=DeploymentBackend.DNF5,
    is_atomic=False,
    reboot_pending=False,
    package_manager_command="dnf5",
)


class TestUiRedesignContracts(unittest.TestCase):
    """Verify shell layout, density, contrast, and above-the-fold redesign guarantees."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def _build_window(self) -> MainWindow:
        PluginRegistry.reset()
        prefs = asdict(AppSettings())
        manager = Mock()
        manager.get.side_effect = lambda key, default=None: prefs.get(key, default)
        manager.set.side_effect = lambda key, value: prefs.__setitem__(key, value)
        manager.save.return_value = True
        controller = Mock(latest_snapshot=None, busy=False)
        patchers = (
            patch("utils.settings.SettingsManager.instance", return_value=manager),
            patch("ui.dashboard_controller.DashboardController", return_value=controller),
            patch("ui.main_window.SystemManager.get_platform_profile", return_value=PROFILE),
            patch("ui.main_window.MainWindow._initialize_background_services"),
            patch("ui.main_window.MainWindow._check_first_run"),
        )
        for patcher in patchers:
            patcher.start()
            self.addCleanup(patcher.stop)
        window = MainWindow()
        self.addCleanup(PluginRegistry.reset)
        self.addCleanup(window.close)
        self.addCleanup(window.cleanup)
        return window

    def test_redesigned_palettes_pass_wcag_and_preserve_geometry_signature(self) -> None:
        manager = ThemeManager()
        signatures = []
        for theme in ("dark", "light", "highcontrast"):
            palette = ThemeManager.explicit_palette(theme)
            self.assertEqual(palette.contrast_failures(), {}, msg=f"{theme} palette failed WCAG checks")
            signatures.append(manager.tokens.geometry_signature())
        self.assertEqual(DesignTokens().content_max_width, 1320)
        self.assertTrue(all(sig == signatures[0] for sig in signatures))

    def test_fluid_scaffold_and_bounded_column_widths(self) -> None:
        bounded = PageScaffold("Bounded", fluid=False)
        fluid = PageScaffold("Fluid", fluid=True)
        self.addCleanup(bounded.deleteLater)
        self.addCleanup(fluid.deleteLater)
        self.assertEqual(bounded.content.maximumWidth(), 1320)
        self.assertGreater(fluid.content.maximumWidth(), 1320)
        self.assertIsInstance(bounded.content, ContentColumn)

    def test_destination_host_uses_horizontal_top_bar_without_vertical_sidebar(self) -> None:
        window = self._build_window()
        window.resize(1280, 800)
        window.show()
        window.switch_to_route("system_info")
        for _ in range(5):
            self.app.processEvents()

        host_pos = window._shell_body_layout.getItemPosition(
            window._shell_body_layout.indexOf(window.destination_host)
        )
        content_pos = window._shell_body_layout.getItemPosition(
            window._shell_body_layout.indexOf(window.content_area)
        )
        self.assertEqual(host_pos[:2], (0, 0))
        self.assertEqual(content_pos[:2], (1, 0))
        self.assertEqual(window.destination_host.navigator.rail.flow(), QListView.Flow.LeftToRight)
        self.assertLess(window.destination_host.height(), 90)

    def test_apps_catalog_shows_applications_above_the_fold_with_compact_review_bar(self) -> None:
        ThemeManager().apply(self.app, "dark")
        page = InstallWorkflowPage()
        self.addCleanup(page.deleteLater)
        self.addCleanup(page.cleanup)
        page.resize(1040, 720)
        page.show()
        for _ in range(5):
            self.app.processEvents()

        list_top = page.application_list.mapTo(page, page.application_list.rect().topLeft()).y()
        self.assertLess(list_top, 360)
        self.assertLess(page.review_card.height(), 90)
        self.assertFalse(page.discovery_disclosure.toggle_button.isChecked())

    def test_tweaks_uses_single_row_horizontal_controls(self) -> None:
        page = TweaksPage(profile=PROFILE)
        self.addCleanup(page.deleteLater)
        self.addCleanup(page.cleanup)
        row, _control = next(iter(page._rows.values()))
        self.assertIsInstance(row.control_layout, QHBoxLayout)

    def test_updates_and_health_use_two_column_secondary_grids(self) -> None:
        updates = UpdateWorkflowPage()
        health = FixWorkflowPage()
        self.addCleanup(updates.deleteLater)
        self.addCleanup(health.deleteLater)
        self.addCleanup(health.cleanup)
        self.assertEqual(updates.secondary_grid.count(), 2)
        self.assertEqual(health.secondary_grid.count(), 2)

    def test_widescreen_1920_has_no_right_dead_space_or_ballooning_feedback(self) -> None:
        ThemeManager().apply(self.app, "dark")
        window = self._build_window()
        window.resize(1920, 1080)
        window.show()

        window.switch_to_route("system_info")
        for _ in range(8):
            self.app.processEvents()
        scroll = window.content_area.currentWidget()
        sys_page = scroll.widget().get_real_widget()
        self.assertGreater(sys_page.scaffold.content.width(), 1500)
        self.assertLess(sys_page.info_feedback.height(), 120)

        # Format label, selector, and Export Report remain contiguous together.
        actions = [
            window._breadcrumb_frame.actions_layout.itemAt(i).widget()
            for i in range(window._breadcrumb_frame.actions_layout.count())
            if window._breadcrumb_frame.actions_layout.itemAt(i).widget() is not None
        ]
        idx_format = actions.index(sys_page.export_format)
        idx_export = actions.index(sys_page.export_button)
        self.assertEqual(idx_export, idx_format + 1)

        window.switch_to_route("utility:fix")
        for _ in range(8):
            self.app.processEvents()
        health_scroll = window.content_area.currentWidget()
        health_page = health_scroll.widget().get_real_widget()
        self.assertGreater(health_page.scaffold.content.width(), 1500)


if __name__ == "__main__":
    unittest.main()
