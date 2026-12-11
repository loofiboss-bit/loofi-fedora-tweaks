"""Phase 6 UI/UX regression tests for Blueprint sidebar, Overview insights, and Health System Check link."""

from __future__ import annotations

import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "loofi-fedora-tweaks"))

from PyQt6.QtWidgets import QApplication

from core.tasks.next_steps import NextStep, NextStepContext
from ui.fix_workflow import FixWorkflowPage
from ui.overview_page import OverviewPage
from ui.setup_configurations import SetupConfigurationsPage


class TestPhase6UnifiedUI(unittest.TestCase):
    """Verify Nexus Phase 6 unified UI contracts."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_overview_renders_severity_evidence_and_benefit_for_insights(self) -> None:
        page = OverviewPage()
        self.addCleanup(page.deleteLater)
        step = NextStep(
            id="pending",
            title="Continue verification",
            reason="Reboot required to verify update.",
            route="maintenance:updates",
            button="Review verification",
            sampled_at=1000.0,
            context=NextStepContext(run_id="run-1"),
            severity="critical",
            benefit="Confirms whether the completed system change took effect cleanly.",
            evidence=(("Operation", "offline-system-update"),),
            category="reboot_verification",
        )
        page._show_next_steps((step,))
        self.assertEqual(len(page._next_step_rows), 1)
        row = page._next_step_rows[0]
        title_text = row.layout().itemAt(0).widget().text()
        detail_text = row.layout().itemAt(1).widget().text()
        self.assertIn("[Critical]", title_text)
        self.assertIn("Continue verification", title_text)
        self.assertIn("offline-system-update", detail_text)
        self.assertIn("Confirms whether", detail_text)

    def test_health_page_exposes_one_click_system_check_and_trends_route(self) -> None:
        page = FixWorkflowPage()
        self.addCleanup(page.deleteLater)
        routed: list[tuple[str, object]] = []
        page.routeRequested.connect(lambda route, ctx: routed.append((route, ctx)))
        page.open_system_check_button.click()
        self.assertEqual(routed, [("maintenance:health-timeline", {})])

    def test_blueprint_page_owns_scroll_and_exposes_reference_and_diff_controls(self) -> None:
        page = SetupConfigurationsPage()
        self.addCleanup(page.deleteLater)
        self.assertTrue(getattr(page, "owns_scroll", False))
        self.assertIsNotNone(page.reference_button)
        self.assertIsNotNone(page.diff_saved_button)

    def test_blueprint_set_as_reference_and_diff_saved_flows(self) -> None:
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        from core.tasks.setup_configurations import SetupApplication, SetupDocument, SetupLibrary, SetupProgressStore
        from core.tasks.tweak_profiles import TweakProfile

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            library = SetupLibrary(root / "setup_library.json")
            first_id = library.add(
                SetupDocument(
                    name="Base",
                    applications=(SetupApplication("fedora", "firefox", "firefox", "system", "", "Firefox"),),
                    profile=TweakProfile(name="Base", desktop="kde", settings=()),
                )
            )
            second_id = library.add(
                SetupDocument(
                    name="Work",
                    applications=(
                        SetupApplication("fedora", "firefox", "firefox", "system", "", "Firefox"),
                        SetupApplication("fedora", "gimp", "gimp", "system", "", "GIMP"),
                    ),
                    profile=TweakProfile(name="Work", desktop="kde", settings=()),
                )
            )
            page = SetupConfigurationsPage()
            self.addCleanup(page.deleteLater)
            with (
                patch("ui.setup_configurations.SetupLibrary", return_value=library),
                patch("ui.setup_configurations.SetupProgressStore", return_value=SetupProgressStore(root / "setup_runs.json")),
            ):
                page.set_setups(library.list())
                page._selected_setup_id = first_id
                page._set_as_reference()
                self.assertEqual(library.get_active_reference(), first_id)
                self.assertIn("Base", page.status.text())

                with patch("PyQt6.QtWidgets.QInputDialog.getItem", return_value=(f"Work ({second_id[:8]})", True)):
                    page._diff_saved_configurations()
                self.assertIn("added", page.comparison_summary_label.text())
                self.assertIn("GIMP", page.comparison_summary_label.text())

    def test_settings_tab_language_selector_persists_choice(self) -> None:
        from unittest.mock import patch
        from ui.settings_tab import SettingsTab

        with (
            patch("utils.i18n.I18nManager.get_preferred_locale", return_value="en"),
            patch("utils.i18n.I18nManager.save_preferred_locale") as mock_save,
            patch("utils.i18n.I18nManager.set_locale", return_value=True) as mock_set,
        ):
            tab = SettingsTab()
            self.addCleanup(tab.deleteLater)
            idx = tab.language_combo.findData("sv")
            self.assertGreaterEqual(idx, 0)
            tab.language_combo.setCurrentIndex(idx)
            mock_save.assert_called_with("sv")
            mock_set.assert_called()


if __name__ == "__main__":
    unittest.main()
