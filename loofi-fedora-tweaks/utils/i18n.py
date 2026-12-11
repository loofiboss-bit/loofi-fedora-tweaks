"""Locale management and Qt translator loading (English + Swedish)."""

from __future__ import annotations

import json
import logging
import os
from typing import Any, List

logger = logging.getLogger(__name__)

# Translation directory relative to package root
_TRANSLATIONS_DIR = os.path.join(
    os.path.dirname(os.path.dirname(__file__)), "resources", "translations"
)

SUPPORTED_LOCALES: tuple[str, ...] = ("en", "sv")
ALLOWED_PREFERENCES: frozenset[str] = frozenset({"en", "sv", "system"})


class I18nManager:
    """Manage desktop application locale and Qt `.qm` translators."""

    _current_locale: str = "en"
    _translator: Any = None
    _qt_translator: Any = None

    @staticmethod
    def translations_dir() -> str:
        """Return the path to the translations directory."""
        return _TRANSLATIONS_DIR

    @staticmethod
    def available_locales() -> List[str]:
        """Return supported application locales."""
        return list(SUPPORTED_LOCALES)

    @classmethod
    def get_locale(cls) -> str:
        """Return the active locale code."""
        return cls._current_locale

    @staticmethod
    def _resolve_system_locale() -> str:
        try:
            from PyQt6.QtCore import QLocale

            code = QLocale.system().name().split("_", 1)[0].lower()
            if code in SUPPORTED_LOCALES:
                return code
        except (ImportError, RuntimeError, AttributeError):
            pass
        lang = os.environ.get("LC_ALL") or os.environ.get("LANG") or ""
        short = lang.split("_", 1)[0].split(".", 1)[0].lower()
        return short if short in SUPPORTED_LOCALES else "en"

    @classmethod
    def set_locale(cls, app: Any, locale: str) -> bool:
        """Install Qt translators for ``en``, ``sv``, or ``system``."""
        if cls._translator is not None:
            app.removeTranslator(cls._translator)
            cls._translator = None
        if cls._qt_translator is not None:
            app.removeTranslator(cls._qt_translator)
            cls._qt_translator = None

        normalized = str(locale or "en").strip().lower()
        if normalized == "system":
            normalized = cls._resolve_system_locale()

        if normalized == "en":
            cls._current_locale = "en"
            return True

        if normalized not in SUPPORTED_LOCALES:
            cls._current_locale = "en"
            logger.warning("Unsupported application locale requested: %s", locale)
            return False

        qm_path = os.path.join(cls.translations_dir(), f"{normalized}.qm")
        if not os.path.isfile(qm_path):
            cls._current_locale = "en"
            logger.warning("Compiled translation bundle missing for %s: %s", normalized, qm_path)
            return False

        try:
            from PyQt6.QtCore import QLibraryInfo, QTranslator

            translator = QTranslator(app) if hasattr(app, "installTranslator") else QTranslator()
            if not translator.load(qm_path):
                cls._current_locale = "en"
                logger.warning("Failed to load Qt translation bundle: %s", qm_path)
                return False
            app.installTranslator(translator)
            cls._translator = translator

            # Optionally install Qt base translations (e.g. standard dialog buttons).
            qt_dir = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
            qt_translator = QTranslator()
            if qt_dir and qt_translator.load(f"qtbase_{normalized}", qt_dir):
                app.installTranslator(qt_translator)
                cls._qt_translator = qt_translator
        except (ImportError, RuntimeError, TypeError, AttributeError) as exc:
            cls._current_locale = "en"
            logger.warning("Could not install translator for %s: %s", normalized, exc)
            return False

        cls._current_locale = normalized
        return True

    @staticmethod
    def _settings_path() -> str:
        config_dir = os.path.expanduser("~/.config/loofi-fedora-tweaks")
        return os.path.join(config_dir, "settings.json")

    @classmethod
    def get_preferred_locale(cls) -> str:
        """Return the persisted locale preference (``en``, ``sv``, or ``system``)."""
        config_path = cls._settings_path()
        try:
            if not os.path.isfile(config_path):
                return "en"
            with open(config_path, "r", encoding="utf-8") as fh:
                settings = json.load(fh)
            raw = str(settings.get("locale", "en") or "en").strip().lower()
            return raw if raw in ALLOWED_PREFERENCES else "en"
        except (OSError, json.JSONDecodeError, AttributeError, TypeError):
            return "en"

    @classmethod
    def save_preferred_locale(cls, locale: str) -> None:
        """Persist a supported locale preference (``en``, ``sv``, or ``system``)."""
        normalized = str(locale or "en").strip().lower()
        target = normalized if normalized in ALLOWED_PREFERENCES else "en"
        try:
            config_path = cls._settings_path()
            config_dir = os.path.dirname(config_path)

            settings: dict[str, Any] = {}
            if os.path.isfile(config_path):
                with open(config_path, "r", encoding="utf-8") as fh:
                    loaded = json.load(fh)
                    if isinstance(loaded, dict):
                        settings = loaded

            settings["locale"] = target
            os.makedirs(config_dir, exist_ok=True)
            with open(config_path, "w", encoding="utf-8") as fh:
                json.dump(settings, fh, indent=2)
        except (OSError, json.JSONDecodeError) as e:
            logger.warning("Failed to save locale preference: %s", e)
