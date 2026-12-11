"""Tests for I18nManager — English and Swedish Qt translator support."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "loofi-fedora-tweaks"))

from PyQt6.QtCore import QCoreApplication
from PyQt6.QtWidgets import QApplication

from utils.i18n import I18nManager


class TestI18nManager(unittest.TestCase):
    """Tests for I18nManager supporting English, Swedish, and system locale."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def tearDown(self) -> None:
        I18nManager.set_locale(self.app, "en")

    def test_available_locales_includes_english_and_swedish(self) -> None:
        self.assertEqual(I18nManager.available_locales(), ["en", "sv"])

    def test_translations_dir_contains_compiled_swedish_bundle(self) -> None:
        qm_path = Path(I18nManager.translations_dir()) / "sv.qm"
        self.assertTrue(qm_path.is_file(), f"Missing compiled bundle: {qm_path}")

    def test_set_locale_english_clears_translator(self) -> None:
        app = MagicMock()
        I18nManager._translator = MagicMock()
        result = I18nManager.set_locale(app, "en")
        self.assertTrue(result)
        self.assertEqual(I18nManager.get_locale(), "en")
        app.removeTranslator.assert_called_once()

    def test_set_locale_swedish_loads_real_qm_and_translates_everyday_strings(self) -> None:
        result = I18nManager.set_locale(self.app, "sv")
        self.assertTrue(result)
        self.assertEqual(I18nManager.get_locale(), "sv")
        self.assertEqual(QCoreApplication.translate("OverviewPage", "Updates are available"), "Uppdateringar tillgängliga")
        self.assertEqual(QCoreApplication.translate("DestinationSidebar", "Overview"), "Översikt")
        self.assertEqual(QCoreApplication.translate("SettingsTab", "Language"), "Språk")

    def test_set_locale_rejects_unsupported_locale(self) -> None:
        app = MagicMock()
        I18nManager._translator = None
        result = I18nManager.set_locale(app, "zz")
        self.assertFalse(result)
        self.assertEqual(I18nManager.get_locale(), "en")

    def test_save_and_read_preferred_locale(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            settings_file = str(Path(tmp) / "settings.json")
            with patch.object(I18nManager, "_settings_path", return_value=settings_file):
                self.assertEqual(I18nManager.get_preferred_locale(), "en")
                I18nManager.save_preferred_locale("sv")
                self.assertEqual(I18nManager.get_preferred_locale(), "sv")
                I18nManager.save_preferred_locale("system")
                self.assertEqual(I18nManager.get_preferred_locale(), "system")
                I18nManager.save_preferred_locale("unsupported")
                self.assertEqual(I18nManager.get_preferred_locale(), "en")
                data = json.loads(Path(settings_file).read_text(encoding="utf-8"))
                self.assertEqual(data["locale"], "en")

    def test_get_preferred_locale_handles_unreadable_file(self) -> None:
        with patch.object(I18nManager, "_settings_path", return_value="/tmp/nonexistent-loofi-locale.json"):
            with patch("os.path.isfile", return_value=True):
                with patch("builtins.open", side_effect=OSError("IO error")):
                    self.assertEqual(I18nManager.get_preferred_locale(), "en")

    def test_system_locale_resolution_for_swedish_and_fallback_english(self) -> None:
        with patch("PyQt6.QtCore.QLocale.system") as mock_sys:
            mock_sys.return_value.name.return_value = "sv_SE"
            self.assertEqual(I18nManager._resolve_system_locale(), "sv")
            self.assertTrue(I18nManager.set_locale(self.app, "system"))
            self.assertEqual(I18nManager.get_locale(), "sv")

            mock_sys.return_value.name.return_value = "de_DE"
            with patch.dict(os.environ, {"LC_ALL": "sv_SE.UTF-8"}, clear=False):
                self.assertEqual(I18nManager._resolve_system_locale(), "sv")
            with patch.dict(os.environ, {"LC_ALL": "fr_FR.UTF-8", "LANG": "fr_FR.UTF-8"}, clear=False):
                self.assertEqual(I18nManager._resolve_system_locale(), "en")


if __name__ == "__main__":
    unittest.main()
