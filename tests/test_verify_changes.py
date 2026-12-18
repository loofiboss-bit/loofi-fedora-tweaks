"""Selection stays conservative when changed code crosses product boundaries."""

import unittest
from pathlib import Path

from scripts.verify_changes import AREAS, SAFETY, select


class VerificationTests(unittest.TestCase):
    def test_safety_is_unconditional(self):
        for paths in ([], ["README.md"], ["loofi-fedora-tweaks/core/navigation/search.py"]):
            _, files = select(paths)
            self.assertTrue(all(f"tests/test_{name}.py" in files for name in SAFETY))

    def test_focused_and_expanded(self):
        areas, files = select(["loofi-fedora-tweaks/core/navigation/search.py", "tests/test_ux_baseline.py"])
        self.assertEqual(["navigation"], areas)
        self.assertIn("tests/test_global_search_ui.py", files)
        self.assertIn("tests/test_ux_baseline.py", files)
        for paths in (["core/actions/new.py"], ["unknown.py"]):
            self.assertEqual(set(select(paths)[0]), set(AREAS))
        root = Path(__file__).resolve().parents[1]
        self.assertTrue(all((root / file).is_file() for file in select([], release=True)[1]))
