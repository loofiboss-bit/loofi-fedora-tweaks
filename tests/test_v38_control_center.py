"""Desktop goals, read-only review routes and interrupted selection handoffs."""
from __future__ import annotations

from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from core.tasks.next_steps import NextStep
from ui.care_navigation import CareNavigationMixin
from ui.main_window_guides import GuideNavigationMixin
from ui.overview_page import OverviewPage


def platform(desktop="kde", backend="dnf5"):
    return SimpleNamespace(is_fedora=True, desktop=SimpleNamespace(value=desktop),
                           deployment_backend=SimpleNamespace(value=backend))


class TestControlCenter(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    @patch("utils.settings.SettingsManager.instance")
    def setUp(self, settings):
        settings.return_value.get.return_value = False
        self.page = OverviewPage(platform())
        self.addCleanup(self.page.deleteLater)
        self.addCleanup(self.page.close)
        self.addCleanup(self.page.cleanup)

    @patch("utils.settings.SettingsManager.instance")
    def test_smart_start_filters_desktop_and_backend_and_never_auto_applies(self, settings):
        settings.return_value.get.return_value = False
        page = self.page
        requested = []
        page.contextRouteRequested.connect(lambda *args: requested.append(args))
        self.assertGreaterEqual(page.goal.findData("folder-workspace"), 0)
        page.set_platform_profile(platform("gnome", "rpm_ostree"))
        self.assertEqual(page.goal.findData("folder-workspace"), -1)
        page.goal.setCurrentIndex(page.goal.findData("file-navigation"))
        self.assertIn("double-click", page.goal_detail.text())
        self.assertEqual(requested, [])
        QTest.keyClick(page.review_goal, Qt.Key.Key_Space)
        self.assertEqual(requested, [("tune", {"section": "profiles", "preset_id": "file-navigation"})])
        page.set_platform_profile(platform("gnome", "unknown"))
        self.assertTrue(page.review_goal.isHidden())
        self.assertEqual(page.goal.count(), 0)
        page.review_goal.click()
        self.assertEqual(len(requested), 1)

    def test_review_route_rejects_malformed_and_unsupported_goals(self):
        owner = Mock(_platform_profile=platform("gnome"), _sidebar_index={"utility_tune": object()})
        owner._review_smart_preset.side_effect = lambda key: GuideNavigationMixin._review_smart_preset(owner, key)
        for key in ("bogus", "folder-workspace", ["reduced-motion"]):
            CareNavigationMixin._open_route_request(owner, "tune", {"section": "profiles", "preset_id": key})
        owner.switch_to_route.assert_not_called()
        CareNavigationMixin._open_route_request(owner, "tune", {"section": "profiles", "preset_id": "reduced-motion"})
        owner._start_tweak_preset.assert_called_once_with(owner._real_widget_for_entry.return_value, preset_id="reduced-motion")

    @patch("core.tasks.profile_progress.ProfileProgressStore.pending")
    def test_resume_only_opens_library_and_never_guesses_corrupt_state(self, pending):
        page = self.page
        card = page.resume_card
        requested = []
        page.contextRouteRequested.connect(lambda *args: requested.append(args))
        pending.return_value = (SimpleNamespace(steps=(SimpleNamespace(status="succeeded"), SimpleNamespace(status="running"))),)
        card.refresh()
        self.assertIn("1 of 2", card.description_label.text())
        self.assertFalse(card.isHidden())
        card.review_button.click()
        self.assertEqual(requested, [("tune", {"section": "profiles"})])
        pending.side_effect = ValueError()
        card.refresh()
        self.assertTrue(card.review_button.isHidden())
        self.assertIn("unavailable", card.title_label.text())
        pending.side_effect = None
        pending.return_value = ()
        card.refresh()
        self.assertTrue(card.isHidden())

    def test_technical_details_stay_open_after_refresh(self):
        from dataclasses import replace
        page = self.page
        step = NextStep("test", "Check", "Why", "health", "Review", evidence=(("Source", "first"),))
        page._show_next_steps((step,))
        details = page._next_step_rows[0].layout().itemAt(3).widget()
        details.toggle_button.click()
        page._show_next_steps((replace(step, evidence=(("Source", "latest"),)),))
        self.assertTrue(details.toggle_button.isChecked())
        self.assertIn("latest", details.details.toPlainText())
        page._reflow(420)
        self.assertEqual(page.maintenance_grid.getItemPosition(2)[:2], (2, 0))

    def test_swedish_reference_keeps_name_and_localizes_observations(self):
        from pathlib import Path
        from PyQt6.QtCore import QTranslator

        translator = QTranslator()
        catalog = Path(__file__).resolve().parents[1] / "loofi-fedora-tweaks/resources/translations/sv.qm"
        self.assertTrue(translator.load(str(catalog)))
        self.assertTrue(self.app.installTranslator(translator))
        self.addCleanup(self.app.removeTranslator, translator)
        step = NextStep("blueprint-drift", "Changes", "Why", "setup", "Review Blueprint",
                        sampled_at=1000, sources=("blueprint",),
                        evidence=(("Reference", "Work & <home>"), ("Differences", "2 changed, 1 missing")))
        self.page._show_next_steps((step,))
        row = self.page._next_step_rows[0].layout()
        self.assertEqual(row.itemAt(0).widget().text(), "Avvikelser från Work & <home>")
        self.assertIn("valda referensen", row.itemAt(1).widget().text())
        text = row.itemAt(3).widget().details.toPlainText()
        self.assertIn("Källa: Blueprint", text)
        self.assertIn("Senaste mätning", text)
        self.assertIn("Ändrade: 2, Saknade: 1", text)

    @patch("ui.tweak_profiles.ProfileProgressStore")
    @patch("ui.tweak_profiles.ProfileSelectionDialog")
    def test_resume_cancel_returns_focus_and_new_approval_uses_exact_selection(self, dialog, store):
        from PyQt6.QtWidgets import QDialog
        from ui.tweak_profiles import TweakProfilesMixin

        shell = Mock()
        shell.tr.side_effect = lambda value: value
        page = Mock()
        page.tr.side_effect = lambda value: value
        previous = Mock()
        review = SimpleNamespace(name="Personal", entries=(
            SimpleNamespace(id="kde-single-click", title="Single click", before="false", value="false", status="completed", message=""),
            SimpleNamespace(id="kde-autolock", title="Lock screen", before="false", value="true", status="ready", message=""),
        ))
        dialog.return_value.exec.return_value = QDialog.DialogCode.Rejected
        TweakProfilesMixin._review_tweak_profile_import(shell, page, review, previous=previous)
        page.profile_library_view.resume_button.setFocus.assert_called_once()
        shell._new_utility_operation_adapter.assert_not_called()
        store.assert_not_called()
        rows = dialog.call_args.args[2]
        self.assertEqual([(r[0], r[2]) for r in rows], [("kde-single-click", False), ("kde-autolock", True)])
        self.assertTrue(dialog.call_args.kwargs["require_selection"])
        dialog.return_value.exec.return_value = QDialog.DialogCode.Accepted
        dialog.return_value.selected_ids.return_value = ("kde-autolock",)
        adapter = shell._new_utility_operation_adapter.return_value
        adapter.start.side_effect = lambda task: task()
        TweakProfilesMixin._review_tweak_profile_import(shell, page, review, previous=previous)
        store.return_value.apply.assert_called_once()
        call = store.return_value.apply.call_args
        self.assertIs(call.args[0], review)
        self.assertIs(call.kwargs["previous"], previous)
        self.assertTrue(call.kwargs["confirmed"])
        self.assertEqual(call.kwargs["selected_ids"], ("kde-autolock",))
