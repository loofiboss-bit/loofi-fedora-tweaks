"""Control Center evidence, navigation identity and user-selected Blueprint checks."""
from __future__ import annotations

import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PyQt6.QtCore import QEventLoop, QTimer
from PyQt6.QtWidgets import QApplication, QDialog, QTableView

from cli.commands.insights_commands import handle_insights
from core.context import SystemContextService
from core.observability import HealthSnapshot, MaintenanceTrendAnalyzer, ProblemFingerprint
from core.tasks.next_steps import next_steps
from core.tasks.setup_configurations import SetupApplication, SetupDocument, parse_setup, serialize_setup
from core.tasks.setup_intelligence import DriftEntry, SetupDriftReport, evaluate_drift, inspect_active_reference
from core.tasks.tweak_profiles import TweakProfile
from services.software.installed_applications import InstalledApplication, InstalledInventory
from services.system.dashboard import DashboardService, DashboardSnapshot
from ui.care_navigation import CareNavigationMixin
from ui.dashboard_controller import DashboardController
from ui.main_window_setup import MainWindowSetupMixin
from ui.setup_configurations import SetupConfigurationsPage, setup_setting_status

REF = "app/org.gimp.GIMP/x86_64/stable"
APP = SetupApplication("flatpak", "org.gimp.GIMP", REF, "user", name="GIMP")
DOC = SetupDocument("Work", (APP,), TweakProfile("Comfort", "kde", (("kde-single-click", "false"),)))
REPORT = SetupDriftReport(DOC.digest, DOC.name, 9950, (
    DriftEntry("setting", "kde-single-click", "Single click", "drifted_unapplied", "false", "true"),
    DriftEntry("setting", "unknown", "Unavailable", "unknown"),
))


class TestControlCenterEvidence(unittest.TestCase):
    def test_missing_evidence_is_never_a_verified_result(self):
        context = SystemContextService().build(maintenance={
            "activity": {"status": "unchecked"},
            "health": {"status": "completed"},
            "updates": {"sources": [{"status": "up_to_date"}]},
        }, now=10000)
        for key in ("activity", "health", "updates"):
            self.assertEqual(context.source_states[key], "unknown")

    def test_scoped_app_and_partial_inventory_do_not_imply_absence(self):
        for doc in (DOC, replace(DOC, sources=("flathub-user",))):
            doc = parse_setup(serialize_setup(doc))
            partial = InstalledInventory(unknown_sources=frozenset({"flatpak"}))
            report = evaluate_drift(doc.digest, doc, partial, (), desktop="gnome")
            self.assertEqual(report.counts["missing"], 0)
            self.assertEqual(report.counts["incompatible"], 1)
            summary = report.to_context_summary()
            context = SystemContextService().build(maintenance={}, blueprint_drift=summary, now=report.sampled_at)
            self.assertEqual(context.source_states["blueprint"], "partial")
            other = InstalledApplication("GIMP", APP.app_id, APP.source, "system", REF)
            conflict = evaluate_drift(doc.digest, doc, InstalledInventory((other,)), (), desktop="kde")
            self.assertEqual(conflict.counts["conflict"], 1)

    @patch("core.tasks.setup_intelligence.inspect_drift")
    @patch("core.tasks.setup_configurations.SetupLibrary")
    def test_switched_or_cancelled_reference_drops_scan(self, library, inspect):
        library.return_value.get_active_reference.side_effect = [DOC.digest, "b" * 64]
        inspect.return_value = REPORT
        self.assertIsNone(inspect_active_reference(DOC.digest, lambda: False))
        self.assertIsNone(inspect_active_reference(DOC.digest, lambda: True))
        inspect.assert_called_once()

    @patch("cli.commands.insights_commands.SystemManager.get_platform_profile", return_value=None)
    @patch("cli.commands.insights_commands.time.time", return_value=10000)
    @patch("core.tasks.setup_intelligence.inspect_active_reference", return_value=REPORT)
    def test_cli_and_overview_share_selected_reference(self, inspect, _clock, _profile):
        dashboard = Mock()
        dashboard._maintenance.return_value = {"blueprint_reference": {"id": DOC.digest}}
        output = Mock()
        self.assertEqual(handle_insights(SimpleNamespace(), json_output=True, output_json=output,
                                         print_fn=Mock(), dashboard_service=dashboard), 0)
        data = output.call_args.args[0]
        self.assertEqual(data["schema"], "loofi.insights/v1")
        item = next(i for i in data["insights"] if i["id"] == "blueprint-drift")
        steps = next_steps({"blueprint_drift": REPORT.to_context_summary()}, now=10000, limit=20)
        step = next(s for s in steps if s.id == "blueprint-drift")
        self.assertEqual(item["context"], step.context.to_dict())
        self.assertEqual(item["context"], {"setup_id": DOC.digest})
        dashboard._maintenance.return_value = {}
        handle_insights(SimpleNamespace(), json_output=True, output_json=output, print_fn=Mock(), dashboard_service=dashboard)
        inspect.assert_called_once()

    def test_repeated_trend_uses_real_timestamps_and_partial_data_cannot_resolve(self):
        problem = ProblemFingerprint(id="service:one", kind="failed-service", title="One",
                                     summary="Check", source_id="failed-services")
        first = HealthSnapshot(timestamp=9900, app_version="38.1.0", app_codename="", fedora_target="45", atomic=False,
                               daily_maintenance={"cards": [{"id": "failed-services", "state": "warning"}]},
                               action_center_summary={}, problem_fingerprints=[problem])
        latest = replace(first, timestamp=9950)
        trend = MaintenanceTrendAnalyzer([first, latest]).analyze().to_dict()
        step = next(s for s in next_steps({"trend_summary": trend}, now=10000) if s.id == "health-trend")
        shell = Mock()
        CareNavigationMixin._open_route_request(shell, step.route, step.context.to_dict())
        shell.switch_to_route.assert_called_once_with("maintenance:health-timeline")
        incomplete = replace(latest, snapshot_status="partial", problem_fingerprints=[],
                             daily_maintenance={"cards": [{"id": "failed-services", "state": "ok"}]})
        analysis = MaintenanceTrendAnalyzer([first, incomplete]).analyze()
        self.assertEqual(analysis.unverified, [problem])
        self.assertFalse(analysis.resolved)

    def test_exact_update_run_survives_later_success(self):
        runs = [{"action_id": "update-fedora-system", "status": "awaiting_reboot", "run_id": "first", "sampled_at": 9900},
                {"action_id": "update-fedora-system", "status": "succeeded", "run_id": "later", "sampled_at": 9950}]
        step = next_steps({"activity": {"status": "succeeded", "runs": runs}}, now=10000)[0]
        shell = Mock()
        CareNavigationMixin._open_route_request(shell, step.route, step.context.to_dict())
        shell._open_update_source_context.assert_called_once_with("system", "first")
        shell._open_action_center_run.assert_not_called()

    def test_flatpak_target_is_unambiguous_and_keeps_scope(self):
        for installation in ("user", "system"):
            args = {"refs": [REF], "installation": installation}
            identity = DashboardService._app_target("update-flatpaks", args)
            run = {"status": "failed", "action_id": "update-flatpaks", "sampled_at": 9950, "run_id": "a", **identity}
            steps = next_steps({"activity": {"runs": [run]}}, now=10000, limit=20)
            step = next(s for s in steps if s.id == "review-flatpak")
            self.assertEqual(step.context.to_dict(), {"section": "installed-app", **args})
            self.assertEqual(step.route, "software:apps")
        for args in ({"refs": [REF]}, {"installation": "user", "refs": [REF, REF]},
                     {"installation": "user", "refs": ["broken"]}):
            self.assertEqual(DashboardService._app_target("update-flatpaks", args), {})


class TestBlueprintUi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    @patch("core.tasks.setup_intelligence.inspect_active_reference", return_value=REPORT)
    def test_reference_worker_delivers_once_and_releases_thread(self, inspect):
        controller = DashboardController(service=Mock())
        controller._consumers.add("overview")
        snapshot = DashboardSnapshot((), {}, 9950, {"blueprint_reference": {"id": DOC.digest}})
        loop = QEventLoop()
        timeout = QTimer()
        timeout.setSingleShot(True)
        timeout.timeout.connect(loop.quit)
        with patch.object(controller, "_request"):
            controller._with_reference(snapshot)
            controller._reference_reader.stopped.connect(loop.quit)
            timeout.start(3000)
            loop.exec()
            timeout.stop()
            self.assertFalse(controller.busy)
            self.assertEqual(controller.blueprint_report, REPORT)
            inspect.assert_called_once()
            self.assertTrue(controller.cleanup())

    @patch("ui.operation_worker.OperationControllerQtAdapter")
    def test_no_blocking_scan_or_rescan_on_metric_ticks(self, adapter):
        controller = DashboardController(service=Mock())
        snapshot = DashboardSnapshot((), {}, 9950, {"blueprint_reference": {"id": DOC.digest, "revision": (1,)}})
        controller._with_reference(snapshot)
        adapter.assert_not_called()
        controller._consumers.add("overview")
        controller._with_reference(snapshot)
        controller._with_reference(snapshot)
        reader = adapter.return_value
        reader.start.assert_called_once()
        finished = reader.finished.connect.call_args.args[0]
        with patch.object(controller, "_request") as request:
            finished(REPORT)
            request.assert_called_once_with(False, True)
            result = controller._with_reference(snapshot)
            self.assertEqual(result.maintenance["blueprint_drift"], REPORT.to_context_summary())
            controller.invalidate_blueprint()
            finished(REPORT)
            self.assertIsNone(controller.blueprint_report)
        reader.request_stop.assert_called_once()

    @patch("ui.setup_configurations.SetupProgressStore.list", return_value=())
    @patch("ui.setup_configurations.SetupLibrary")
    def test_reference_navigation_opens_read_only_exact_comparison(self, library, _progress):
        library.return_value.snapshot.return_value = (((DOC.digest, DOC),), (), DOC.digest)
        library.return_value.get_active_reference.return_value = DOC.digest
        page = SetupConfigurationsPage()
        apply = Mock()
        review = Mock()
        page.applyRequested.connect(apply)
        page.settingsReviewRequested.connect(review)
        shell = Mock(_sidebar_index={"setup": "entry"})
        shell._dashboard_controller.blueprint_report = REPORT
        shell._real_widget_for_entry.return_value = page
        with patch.object(QDialog, "exec", return_value=QDialog.DialogCode.Rejected):
            CareNavigationMixin._open_route_request(shell, "setup", {"setup_id": DOC.digest})
        self.assertEqual(page._selected_setup_id, DOC.digest)
        table = page.findChild(QDialog).findChild(QTableView)
        self.assertEqual(table.editTriggers(), QTableView.EditTrigger.NoEditTriggers)
        self.assertEqual(table.model().item(0, 3).text(), "true")
        self.assertEqual(table.model().item(0, 4).text(), "false")
        review.assert_not_called()
        with patch.object(QDialog, "exec", return_value=QDialog.DialogCode.Accepted):
            page.focus_reference(DOC.digest, REPORT)
        review.assert_called_once_with(DOC.digest, ("kde-single-click",))
        page.reference_button.click()
        library.return_value.set_active_reference.assert_called_once_with(None)
        library.return_value.get_active_reference.return_value = ""
        page.focus_reference(DOC.digest, REPORT)
        self.assertFalse(page._selected_setup_id)
        apply.assert_not_called()

    @patch("core.tasks.setup_configurations.SetupProgressStore")
    @patch("core.tasks.setup_configurations.SetupLibrary")
    def test_settings_only_review_reloads_active_document(self, library, store):
        library.return_value.get.return_value = DOC
        library.return_value.get_active_reference.return_value = DOC.digest
        library.return_value.review_binding.return_value = "b" * 64
        page = Mock(_selected_setup_id=DOC.digest, _selected_revision=None)
        shell = Mock()
        MainWindowSetupMixin._review_reference_settings(shell, page, DOC.digest, ("kde-single-click",))
        library.return_value.review_binding.assert_called_once_with(DOC.digest, None)
        store.return_value.start.assert_called_once_with(DOC.digest, DOC.digest, ("setting:kde-single-click",), review_binding="b" * 64)
        shell._review_setup_profile.assert_called_once_with(page, store.return_value.start.return_value, DOC.profile)
        shell._apply_setup.assert_not_called()
        self.assertEqual(setup_setting_status("not_started"), "not_started")
        self.assertEqual(setup_setting_status("cancelled"), "interrupted")
