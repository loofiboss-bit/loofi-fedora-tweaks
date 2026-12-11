"""
Desktop environment utility helpers.

Provides colour-scheme detection for KDE Plasma 6 and GNOME/GTK desktops.
Migrated from utils/desktop_utils.py in v2.0.0 "Evolution".
"""

import os
import subprocess
from pathlib import Path


class DesktopUtils:
    """Static helpers for desktop environment detection."""

    @staticmethod
    def _detect_kde_color_scheme() -> str | None:
        """Read KDE Plasma colour scheme preference from kdeglobals when present."""
        config_home = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
        kdeglobals = config_home / "kdeglobals"
        try:
            text = kdeglobals.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return None
        in_general = False
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if line.startswith("[") and line.endswith("]"):
                in_general = line.lower() == "[general]"
                continue
            if in_general and line.startswith("ColorScheme="):
                scheme = line.split("=", 1)[1].strip().lower()
                if "light" in scheme:
                    return "light"
                if "dark" in scheme:
                    return "dark"
                if scheme:
                    return "light"
        return None

    @staticmethod
    def detect_color_scheme() -> str:
        """Detect the system colour-scheme preference (KDE Plasma 6 and GNOME).

        Returns
        -------
        str
            ``"dark"`` or ``"light"``.  Defaults to ``"dark"`` on failure.
        """
        desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").lower()
        if "kde" in desktop or "plasma" in desktop:
            kde_scheme = DesktopUtils._detect_kde_color_scheme()
            if kde_scheme is not None:
                return kde_scheme
        try:
            result = subprocess.run(
                ["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"],
                capture_output=True,
                text=True,
                timeout=3,
            )
            value = result.stdout.strip().strip("'\"")
            if "light" in value:
                return "light"
        except (OSError, subprocess.TimeoutExpired):
            pass
        return "dark"
