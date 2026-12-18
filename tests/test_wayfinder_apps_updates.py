"""Wayfinder application identities, retained selection, and update source UX."""
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QLabel

from core.catalog_models import FedoraVariant
from core.tasks import ApplicationContext, UpdateSourceState
from services.software.source_status import SourceScope, SourceState, SourceStatus, SourceStatusReason
from ui.install_workflow import InstallWorkflowPage
from ui.update_workflow import UpdateWorkflowPage


class TestWayfinderApplications(unittest.TestCase):
    def setUp(self):
        self.context = ApplicationContext(FedoraVariant.TRADITIONAL, frozenset({"fedora", "dnf5"}), online=True)
        self.page = InstallWorkflowPage(context=self.context)
        self.addCleanup(self.page.close)

    def test_rich_identity_and_bidirectional_selection_survive_filters(self):
        record, eligibility, item = self.page._rows["firefox"]
        row = self.page.application_list.itemWidget(item)
        self.assertEqual(row.findChild(QLabel, "applicationRowTitle").text(), record.name)
        self.assertEqual(row.findChild(QLabel, "applicationRowDescription").text(), record.description)
        self.assertIn(record.source_label, str(item.data(Qt.ItemDataRole.AccessibleTextRole)))
        self.assertNotIn("Installed", str(item.data(Qt.ItemDataRole.AccessibleTextRole)))
        self.page._row_checks[record.id].click()
        self.assertEqual(item.checkState(), Qt.CheckState.Checked)
        self.page.search_input.setText("git")
        self.assertEqual(self.page.selected_application_ids(), ("firefox",))
        self.page.search_input.clear()
        item = self.page._rows["firefox"][2]
        self.assertTrue(self.page._row_checks["firefox"].isChecked())
        item.setCheckState(Qt.CheckState.Unchecked)
        self.assertFalse(self.page._row_checks["firefox"].isChecked())
        self.assertFalse(self.page.review_button.isEnabled())

    def test_catalog_uses_body_scroll_and_discloses_actual_scope(self):
        self.assertEqual(self.page.application_list.verticalScrollBarPolicy(), Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.assertEqual(self.page.application_list.minimumHeight(), self.page.application_list.maximumHeight())
        record, _eligibility, item = self.page._rows["git"]
        row = self.page.application_list.itemWidget(item)
        self.assertEqual(row.findChild(QLabel, "applicationRowScope").text(), "System scope")
        flatpak_item = next(row[2] for row in self.page._rows.values() if row[0].source == "flatpak")
        flatpak_row = self.page.application_list.itemWidget(flatpak_item)
        self.assertEqual(flatpak_row.findChild(QLabel, "applicationRowScope").text(), "Configured Flatpak scope")

    def test_bundle_results_show_application_names_and_independent_failure(self):
        self.page._row_checks["firefox"].click()
        self.page._row_checks["git"].click()
        selection = self.page.review_selection()
        results = tuple(SimpleNamespace(item_id=item.item_id, action_id=item.action_id,
                                        status="succeeded" if index == 0 else "failed", message="Result")
                        for index, item in enumerate(selection.bundle.items))
        self.page.set_results(SimpleNamespace(items=results))
        self.assertIn("Firefox", self.page.results_list.item(0).text())
        self.assertIn("Git", self.page.results_list.item(1).text())
        self.assertIn("Failed", self.page.results_list.item(1).text())
        self.assertEqual(self.page.selected_application_ids(), ("firefox", "git"))

    def test_zero_matches_preserve_selection_and_footer_outside_content(self):
        self.page._row_checks["git"].click()
        self.page.search_input.setText("no-such-curated-application")
        self.assertIn("No applications match", self.page.match_summary.text())
        self.assertTrue(self.page.review_button.isEnabled())
        self.assertEqual(self.page.layout().indexOf(self.page.review_card), 1)


class TestWayfinderUpdateSources(unittest.TestCase):
    def setUp(self):
        self.page = UpdateWorkflowPage(service=Mock())
        self.addCleanup(self.page.close)

    def test_independent_status_timestamp_and_next_action(self):
        self.assertIn("Never", self.page._checked_labels["system"].text())
        self.assertEqual(self.page._cards["system"][1].text_label.text(), "Not checked")
        self.page.set_source(UpdateSourceState("system", "up_to_date", checked_at="2026-10-04T10:00:00Z", stale=False))
        self.assertEqual(self.page._cards["system"][1].text_label.text(), "No updates")
        self.assertIn("2026-10-04T10:00:00Z", self.page._checked_labels["system"].text())
        self.page.set_source(UpdateSourceState("flatpak", "error", message="Remote failed"))
        self.assertEqual(self.page._cards["flatpak"][1].text_label.text(), "Check failed")
        self.assertIn("Remote failed", self.page._cards["flatpak"][2].text())
        self.page.set_source(UpdateSourceState("firmware", "awaiting_reboot", reboot_required=True, stale=False))
        self.assertEqual(self.page._cards["firmware"][1].text_label.text(), "Reboot required")
        self.assertEqual(self.page.source_button("firmware").text(), "Continue")
        self.assertEqual(self.page.source_state("system").status, "up_to_date")

    def test_outdated_zero_and_failed_sources_do_not_claim_success(self):
        self.page.set_source(UpdateSourceState("flatpak", "up_to_date", stale=True))
        self.page.set_source(UpdateSourceState("system", "available", 4, stale=False, reboot_required=True))
        self.page.set_source(UpdateSourceState("firmware", "error", stale=True, reboot_required=True))
        self.assertIn("4 updates · 1 of 3", self.page.coverage_label.text())
        self.assertEqual(self.page._cards["flatpak"][1].text_label.text(), "Check required")
        self.assertIn("after installation", self.page._cards["system"][2].text())
        self.assertEqual(self.page.source_button("firmware").text(), "Check")
        self.page.apply_outcome("system", SimpleNamespace(status="interrupted", run_id="older"))
        self.assertEqual(self.page.source_state("system").status, "interrupted")
        self.assertEqual(self.page.source_button("system").text(), "Review")

    def test_partial_flatpak_checks_never_report_current_or_discard_evidence(self):
        for candidates in ([], [{"ref": "example"}]):
            self.page._on_flatpak_snapshot(dict(available=True, status="partial", candidates=candidates))
            source = self.page.source_state("flatpak")
            self.assertEqual(source.status, "error")
            self.assertEqual(source.item_count, len(candidates))
            self.assertTrue(source.stale)
            self.assertIn("No current checks", self.page.coverage_label.text())

    def test_scoped_flatpak_check_cannot_clear_a_pending_operation(self):
        self.page.flatpak_updates.preselect("user")
        self.page.flatpak_updates.apply_snapshot(dict(available=True, candidates=[]))
        self.assertEqual(self.page.source_state("flatpak").status, "unchecked")
        self.page.flatpak_updates.preselect()
        pending = UpdateSourceState("flatpak", "verifying", run_id="exact-operation")
        self.page.set_source(pending)
        self.page.flatpak_updates.checkStarted.emit()
        self.page.flatpak_updates.apply_snapshot(dict(available=True, candidates=[]))
        self.assertEqual(self.page.source_state("flatpak"), pending)

    def test_grid_stacks_narrow_and_equal_cards_wide(self):
        grid = self.page.source_grid
        grid._reflow(600)
        self.assertEqual(grid._columns, 1)
        grid._reflow(1000)
        self.assertEqual(grid._columns, 3)
        for index, source in enumerate(("system", "flatpak", "firmware")):
            self.assertIs(grid.grid.itemAtPosition(0, index).widget(), self.page._cards[source][0])


class TestWayfinderInstallSourceStatus(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PyQt6.QtWidgets import QApplication

        cls.app = QApplication.instance() or QApplication([])

    @patch("ui.operation_worker.OperationControllerQtAdapter.start", return_value=True)
    def test_flathub_scope_guidance_and_unknown_status_preserve_selection(self, start):
        service = Mock()
        page = InstallWorkflowPage(context=ApplicationContext(FedoraVariant.TRADITIONAL, frozenset({"fedora", "dnf5"}), online=True), source_status_service=service)
        self.addCleanup(page.close)
        start.assert_called_once()
        self.assertIs(start.call_args.args[0], service.snapshot)
        self.assertLess(page.scaffold.content_layout.indexOf(page.flathub_status_card), page.scaffold.content_layout.indexOf(page.application_list))

        page._row_checks["firefox"].click()
        page._apply_flathub_statuses((
            SourceStatus("flathub", SourceScope.SYSTEM, SourceState.ENABLED),
            SourceStatus("flathub", SourceScope.USER, SourceState.DISABLED),
        ))
        self.assertIn("System scope: Enabled", page.flathub_system_status.text())
        self.assertIn("User scope: Not enabled", page.flathub_user_status.text())
        self.assertTrue(page.flathub_guidance_button.isHidden())

        page._apply_flathub_statuses((
            SourceStatus("flathub", SourceScope.SYSTEM, SourceState.DISABLED),
            SourceStatus("flathub", SourceScope.USER, SourceState.ENABLED),
        ))
        self.assertFalse(page.flathub_guidance_button.isHidden())
        routes = []
        page.routeRequested.connect(routes.append)
        page.flathub_guidance_button.click()
        self.assertEqual(routes, ["software:repos"])
        self.assertEqual(page.selected_application_ids(), ("firefox",))

        page._apply_flathub_statuses((
            SourceStatus("flathub", SourceScope.SYSTEM, SourceState.UNKNOWN, SourceStatusReason.TIMEOUT),
            SourceStatus("flathub", SourceScope.USER, SourceState.UNKNOWN, SourceStatusReason.TOOL_UNAVAILABLE),
        ))
        self.assertIn("Could not check", page.flathub_system_status.text())
        self.assertIn("timed out", page.flathub_system_status.text())
        self.assertEqual(page.flathub_system_status.property("sourceState"), "unknown")
        self.assertFalse(page.flathub_guidance_button.isHidden())
        self.assertEqual(page.selected_application_ids(), ("firefox",))
