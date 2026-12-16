"""Regressions for accessible reviews, Smart Start and interruption recovery."""

import importlib.util
import os
from pathlib import Path
import unittest
from unittest.mock import patch
import json
import subprocess
import tempfile


class TestReviewAccessibilityMatrix(unittest.TestCase):
    @patch("sys.argv", new_callable=list)
    @patch("builtins.print")
    @patch("subprocess.run")
    def test_matrix_children_isolate_all_xdg_storage(self, mock_run, _print, arguments):
        path = Path(__file__).resolve().parents[1] / "scripts" / "check_gui_accessibility.py"
        spec = importlib.util.spec_from_file_location("gui_accessibility_matrix_isolation", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        environments = []

        def run(command, **kwargs):
            environments.append(kwargs["env"])
            return subprocess.CompletedProcess(command, 0, json.dumps({"checks": []}), "")

        with tempfile.TemporaryDirectory() as output:
            mock_run.side_effect = run
            arguments.extend([str(path), "--output-dir", output])
            self.assertEqual(module.main(), 0)
        self.assertEqual(len(environments), 24)
        self.assertEqual(len({env["HOME"] for env in environments}), 24)
        for env in environments:
            home = Path(env["HOME"])
            self.assertIn("loofi-accessibility-", home.name)
            self.assertFalse(home.exists())
            for kind in ("CONFIG", "DATA", "CACHE", "STATE"):
                self.assertEqual(Path(env[f"XDG_{kind}_HOME"]).parent, home)

    def test_three_themes_and_enlarged_text_keep_primary_controls_reachable(self):
        path = Path(__file__).resolve().parents[1] / "scripts" / "check_gui_accessibility.py"
        spec = importlib.util.spec_from_file_location("gui_accessibility_matrix", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        for theme in ("light", "dark", "highcontrast"):
            for points in (12, 18):
                with self.subTest(theme=theme, points=points):
                    home = os.environ.get("HOME")
                    report = module.check_case(theme, points)
                    self.assertEqual(os.environ.get("HOME"), home)
                    checks = {
                        "resume_progress_and_name", "resume_opens_profiles", "smart_start_focus",
                        "goal_accessible_name_and_detail", "goal_wrapped_detail", "goal_tab_to_review", "goal_explicit_review",
                        "profile_bounded_geometry", "profile_accessible_name", "profile_completed_disabled", "profile_space_toggles_remaining",
                        "profile_tab_to_buttons", "profile_cancel_default", "profile_escape_cancels",
                        "focused_review_text_visible", "focused_resume_text_visible",
                    }
                    self.assertTrue(checks.issubset(report["checks"]))
                    self.assertTrue({"sv_" + check for check in checks}.issubset(report["checks"]))
                    self.assertIn("space_accepts_explicitly", report["checks"])
                    self.assertLessEqual(report["dialog_size"][0], report["logical_test_area"][0])
