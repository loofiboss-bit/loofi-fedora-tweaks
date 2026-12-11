"""Control-center integration without host probes or user-state writes."""
from dataclasses import asdict
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from core.platform.profile import DeploymentBackend, DesktopEnvironment, PlatformProfile, SessionType
from core.plugins.registry import PluginRegistry
from ui.main_window import MainWindow
from ui.overview_page import OverviewPage
from utils.settings import AppSettings


PROFILE = PlatformProfile(
    os_id="fedora", fedora_version=44, variant_id="kde", variant_name="Fedora KDE",
    architecture="x86_64", desktop=DesktopEnvironment.KDE, session_type=SessionType.WAYLAND,
    deployment_backend=DeploymentBackend.DNF5, is_atomic=False, reboot_pending=False,
    package_manager_command="dnf5",
)


class TestControlCenterShell(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def build_window(self, **values):
        PluginRegistry.reset()
        prefs = {**asdict(AppSettings()), **values}
        manager = Mock()
        manager.get.side_effect = lambda key, default=None: prefs.get(key, default)
        manager.set.side_effect = lambda key, value: prefs.__setitem__(key, value)
        manager.save.return_value = True
        controller = Mock(latest_snapshot=None, busy=False)
        # One lifetime for each patch: lazy visits use the same mocks, and LIFO
        # cleanup restores the real methods rather than an outer decorator mock.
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
        return window, prefs, manager, controller

    def test_overview_is_default_but_tweak_workflow_remains_lazy(self):
        window, prefs, _, _ = self.build_window()
        self.assertEqual(window._active_route_id, "overview")
        self.assertEqual(window.sidebar.destination_ids(), ("overview", "tune", "install", "update", "fix", "setup", "activity"))
        self.assertIsInstance(window._real_widget_for_entry(window._sidebar_index["overview"]), OverviewPage)
        self.assertIsNone(window._sidebar_index["utility_tune"].page_widget.get_real_widget())
        self.assertEqual(prefs["last_route_id"], "overview")

    def test_saved_route_restoration_and_invalid_route_fallback(self):
        window, _, _, _ = self.build_window(restore_last_tab=True, last_route_id="settings:behavior")
        self.assertEqual(window._active_route_id, "settings:behavior")
        window.cleanup()
        window.close()
        window, _, _, _ = self.build_window(restore_last_tab=True, last_route_id="missing")
        self.assertEqual(window._active_route_id, "overview")

    def test_documented_home_alias_still_opens_tweaks(self):
        window, _, _, _ = self.build_window()
        self.assertTrue(window.switch_to_route("home"))
        self.assertEqual(window._active_route_id, "utility:tune")

    def test_tweaks_scroll_height_tracks_visible_content_after_filter_and_resize(self):
        window, _, _, _ = self.build_window()
        window.resize(1600, 900)
        window.show()
        window.switch_to_route("utility:tune")
        for _ in range(10):
            self.app.processEvents()
        scroll = window.content_area.currentWidget()
        page = scroll.widget().get_real_widget()
        toolbar = page.search_input.parentWidget().parentWidget()
        self.assertLess(toolbar.height(), 250)
        self.assertLess(scroll.verticalScrollBar().maximum(), 2200)

        page.category_filter.setCurrentIndex(page.category_filter.findData("Privacy"))
        for _ in range(10):
            self.app.processEvents()
        self.assertEqual(scroll.verticalScrollBar().maximum(), 0)
        page.search_input.setText("no matching setting")
        for _ in range(10):
            self.app.processEvents()
        self.assertEqual(scroll.verticalScrollBar().maximum(), 0)

        page.clear_filters_button.click()
        for size in ((900, 650), (1280, 800), (1600, 900)):
            window.resize(*size)
            for _ in range(10):
                self.app.processEvents()
            content = page.scaffold.content
            expected = content.heightForWidth(content.width())
            self.assertLessEqual(content.height(), max(expected, scroll.viewport().height()) + 32)

    def test_health_hidden_results_do_not_push_maintenance_below_empty_space(self):
        window, _, _, _ = self.build_window()
        window.resize(1600, 900)
        window.show()
        with patch("ui.troubleshoot_widget._DefaultSessionHistory.latest", return_value=(None, "")):
            window.switch_to_route("utility:fix")
        for _ in range(10):
            self.app.processEvents()
        scroll = window.content_area.currentWidget()
        page = scroll.widget().get_real_widget()
        guided = page.stack.currentWidget()
        self.assertLessEqual(page.stack.height(), guided.heightForWidth(guided.width()) + 32)
        self.assertLess(scroll.verticalScrollBar().maximum(), 500)
        for index in (1, 0):
            page.stack.setCurrentIndex(index)
            for _ in range(10):
                self.app.processEvents()
            current = page.stack.currentWidget()
            self.assertLessEqual(page.stack.height(), max(current.heightForWidth(current.width()), current.minimumSizeHint().height()) + 32)

    def test_saved_atlas_links_use_live_tweak_workflow(self):
        window, _, _, _ = self.build_window(restore_last_tab=True, last_route_id="atlas_dashboard")
        self.assertEqual(window._active_route_id, "utility:tune")
        self.assertEqual(window._active_plugin_id, "utility_tune")

    def test_action_search_opens_visible_review_without_execution(self):
        window, _, _, _ = self.build_window()
        result = SimpleNamespace(route_id="maintenance:action-center", action_id="dnf-clean-all", task_id=None)
        with patch.object(window, "_preselect_action_center", return_value=True) as preselect:
            self.assertTrue(window._activate_global_search_result(result))
        self.assertEqual(window._active_route_id, "maintenance:action-center")
        self.assertEqual(window._active_plugin_id, "changes")
        preselect.assert_called_once_with("dnf-clean-all")
        self.assertIsNone(window._utility_operation_adapter)

    def test_read_only_results_do_not_claim_recorded_changes(self):
        window, _, _, _ = self.build_window()
        window._record_global_operation_result((), phase="inspection")
        self.assertEqual(window._status_label.text(), "")
        window._record_global_operation_result(SimpleNamespace(plan=object()), phase="review")
        self.assertIn("Review ready", window._status_label.text())
        self.assertNotIn("Activity", window._status_label.text())
        self.assertFalse(window._activity_status_button.isVisible())

    def test_operation_result_run_id_is_carried_to_activity(self):
        window, _, _, _ = self.build_window()
        window._record_global_operation_result(SimpleNamespace(run_id="exact-run", message="Finished"), phase="change")

        self.assertEqual(window._last_operation_run_id, "exact-run")
        with patch("ui.activity_recovery_tab.ActivityRecoveryTab.remember_run_id") as remember:
            window._open_activity_status_result()

        remember.assert_called_once_with("exact-run")
        self.assertEqual(window._active_route_id, "activity")

    def test_startup_release_check_is_opt_in_asynchronous_and_one_shot(self):
        window, _, _, _ = self.build_window(check_updates_on_start=False)
        window._start_startup_update_check()
        window._start_startup_update_check()
        self.assertTrue(window._startup_update_check_started)
        self.assertIsNone(window._startup_update_worker)

        window, _, _, _ = self.build_window(
            check_updates_on_start=True,
            show_notifications=False,
        )
        info = SimpleNamespace(
            offline=False,
            is_newer=False,
            current_version="32.2.0",
            latest_version="32.2.0",
        )
        with patch("utils.update_checker.UpdateChecker.check_for_updates", return_value=info) as check:
            window._start_startup_update_check()
            worker = window._startup_update_worker
            self.assertIsNotNone(worker)
            self.assertTrue(worker.wait(5000))
            self.app.processEvents()
            window._start_startup_update_check()

        check.assert_called_once_with(timeout=4, use_cache=True)
        self.assertIn("32.2.0", window._status_label.text())

    def test_startup_release_check_reports_cache_and_network_failure_without_notification(self):
        window, _, _, _ = self.build_window(show_notifications=False)
        with patch.object(window, "show_toast") as toast:
            window._show_startup_update_result(
                SimpleNamespace(
                    offline=True,
                    is_newer=False,
                    current_version="32.2.0",
                    latest_version="33.0.0",
                ),
                "",
            )
            self.assertIn("Offline", window._status_label.text())
            self.assertIn("33.0.0", window._status_label.text())

            window._show_startup_update_result(None, "URLError")
            self.assertIn("URLError", window._status_label.text())
            toast.assert_not_called()

    def test_tools_keyboard_disclosure_persists_and_failed_save_restores(self):
        window, prefs, manager, _ = self.build_window()
        item = window.sidebar._tools_item
        window.sidebar.setCurrentItem(item)
        QTest.keyClick(window.sidebar, Qt.Key.Key_Space)
        self.assertTrue(item.isExpanded())
        self.assertTrue(prefs["show_advanced_tools"])
        manager.save.return_value = False
        QTest.keyClick(window.sidebar, Qt.Key.Key_Space)
        self.assertTrue(window.sidebar._tools_item.isExpanded())
        self.assertTrue(prefs["show_advanced_tools"])
        self.assertIn("Could not save", window._status_label.text())

    def test_system_subnavigation_is_limited_to_its_tool_routes(self):
        window, _, _, _ = self.build_window()
        self.assertTrue(window.switch_to_route("system_info"))
        self.assertEqual(window._active_destination_id, "system")
        self.assertTrue(window.sidebar._tools_item.isExpanded())
        routes = window.destination_host.route_ids()
        self.assertIn("monitor", routes)
        self.assertIn("system-monitor:processes", routes)
        self.assertNotIn("snapshots", routes)
        self.assertNotIn("health", routes)

    def test_global_result_is_not_relabelled_verified_after_page_change(self):
        window, _, _, _ = self.build_window()
        adapter = window._new_utility_operation_adapter()
        self.assertTrue(window.switch_to_route("settings"))
        adapter.finished.emit(SimpleNamespace(success=False, message="Readback mismatch"))
        self.assertIn("Checking settings", window._status_label.text())
        self.assertIn("Overview", window._status_label.text())
        self.assertIn("Readback mismatch", window._status_label.text())
        self.assertNotIn("Verified", window._status_label.text())
        window._utility_operation_adapter_stopped(adapter)

    def test_global_operation_status_keeps_origin_and_exact_activity_link(self):
        window, _, _, _ = self.build_window()
        self.assertTrue(window.switch_to_route("utility:tune"))
        adapter = window._new_utility_operation_adapter(
            phase="change", operation_name="Applying single-click setting"
        )
        self.assertTrue(window.switch_to_route("utility:install"))
        adapter.finished.emit(SimpleNamespace(run_id="exact-profile-run", message="Verified"))
        self.assertIn("Applying single-click setting", window._status_label.text())
        self.assertIn("Tweaks", window._status_label.text())
        self.assertEqual(window._return_to_operation_button.text(), "Return to Tweaks")
        self.assertFalse(window._activity_status_button.isHidden())
        window._return_to_operation_button.click()
        self.assertEqual(window._active_route_id, "utility:tune")
        self.assertEqual(window._last_operation_run_id, "exact-profile-run")
        window._utility_operation_adapter_stopped(adapter)

    def test_close_waits_when_profile_editor_requests_save_or_cancel(self):
        from ui.main_window_interactions import MainWindowInteractionMixin

        window, _, _, _ = self.build_window()
        for decision in ("cancel", "saving"):
            with self.subTest(decision=decision):
                window._profile_editor_close_decision = Mock(return_value=decision)
                window._request_runtime_shutdown = Mock(return_value=True)
                event = Mock()
                MainWindowInteractionMixin.closeEvent(window, event)
                event.ignore.assert_called_once()
                event.accept.assert_not_called()
                window._request_runtime_shutdown.assert_not_called()

    def test_quit_waits_for_profile_save_before_quitting(self):
        from ui.main_window_interactions import MainWindowInteractionMixin
        from PyQt6.QtWidgets import QApplication

        window, _, _, _ = self.build_window()
        window._profile_editor_close_decision = Mock(return_value="saving")
        window._request_runtime_shutdown = Mock(return_value=True)
        with patch.object(QApplication, "quit") as quit_app:
            MainWindowInteractionMixin.quit_app(window)
        self.assertTrue(window._quit_after_profile_save)
        window._request_runtime_shutdown.assert_not_called()
        quit_app.assert_not_called()

    def test_failed_last_route_save_keeps_previous_preference(self):
        window, prefs, manager, _ = self.build_window()
        manager.save.return_value = False
        self.assertTrue(window.switch_to_route("settings"))
        self.assertEqual(prefs["last_route_id"], "overview")
        self.assertIn("Could not save", window._status_label.text())

    def test_page_switch_resets_outgoing_scroll_area_and_restores_incoming(self):
        from PyQt6.QtCore import Qt

        window, _, _, _ = self.build_window()
        overview_scroll = window._sidebar_index["overview"].content_widget
        tune_scroll = window._sidebar_index["utility_tune"].content_widget
        install_scroll = window._sidebar_index["utility_install"].content_widget

        self.assertEqual(overview_scroll.verticalScrollBarPolicy(), Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.assertTrue(window.switch_to_route("utility:tune"))
        self.assertEqual(overview_scroll.verticalScrollBarPolicy(), Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.assertEqual(tune_scroll.verticalScrollBarPolicy(), Qt.ScrollBarPolicy.ScrollBarAsNeeded)

        self.assertTrue(window.switch_to_route("utility:install"))
        self.assertEqual(tune_scroll.verticalScrollBarPolicy(), Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.assertEqual(install_scroll.verticalScrollBarPolicy(), Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self.assertTrue(window.switch_to_route("overview"))
        self.assertEqual(overview_scroll.verticalScrollBarPolicy(), Qt.ScrollBarPolicy.ScrollBarAsNeeded)

    def test_accessibility_enabled_multi_route_scroll_transitions(self):
        from PyQt6.QtCore import Qt

        with patch.dict("os.environ", {"QT_LINUX_ACCESSIBILITY_ALWAYS_ON": "1"}):
            window, _, _, _ = self.build_window()
            routes = (
                ("overview", "overview"),
                ("utility:tune", "utility_tune"),
                ("utility:install", "utility_install"),
                ("utility:update", "utility_update"),
                ("utility:fix", "utility_fix"),
                ("activity", "activity"),
                ("setup", "setup"),
                ("overview", "overview"),
            )
            previous_plugin = None
            for route_id, plugin_id in routes:
                self.assertTrue(window.switch_to_route(route_id))
                self.app.processEvents()
                if previous_plugin is not None and previous_plugin != plugin_id:
                    prev_scroll = window._sidebar_index[previous_plugin].content_widget
                    self.assertEqual(prev_scroll.verticalScrollBarPolicy(), Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
                current_scroll = window._sidebar_index[plugin_id].content_widget
                inner = current_scroll.widget()
                real_fn = getattr(inner, "get_real_widget", None)
                owner = real_fn() if callable(real_fn) else inner
                expected_policy = (
                    Qt.ScrollBarPolicy.ScrollBarAlwaysOff
                    if getattr(owner, "owns_scroll", False)
                    else Qt.ScrollBarPolicy.ScrollBarAsNeeded
                )
                self.assertEqual(current_scroll.verticalScrollBarPolicy(), expected_policy)
                previous_plugin = plugin_id
