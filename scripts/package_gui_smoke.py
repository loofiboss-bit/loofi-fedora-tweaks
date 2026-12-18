"""Start the installed RPM offscreen as a regular user and check its first view."""

import os
from pathlib import Path
import sys
import tempfile


def smoke() -> int:
    if os.geteuid() == 0:
        raise SystemExit("Run the GUI smoke test as a regular user.")
    installed = Path("/usr/lib/loofi-fedora-tweaks")
    if not (installed / "main.py").is_file():
        raise SystemExit("Installed entry point missing")
    sys.path.insert(0, str(installed))
    with tempfile.TemporaryDirectory() as home:
        os.environ.update(HOME=home, QT_QPA_PLATFORM="offscreen", XDG_RUNTIME_DIR=home)
        for key in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME"):
            os.environ.pop(key, None)
        from PyQt6.QtCore import QTimer
        from PyQt6.QtWidgets import QApplication
        from main import main
        from ui.main_window import MainWindow
        from ui.overview_page import OverviewPage

        run = QApplication.exec
        shown = False

        def inspect() -> None:
            nonlocal shown
            shown = any(
                isinstance(window, MainWindow) and window.isVisible()
                and any(page.isVisible() for page in window.findChildren(OverviewPage))
                for window in QApplication.topLevelWidgets()
            )
            QApplication.quit()

        def run_checked() -> int:
            QTimer.singleShot(500, inspect)
            return run()

        QApplication.exec = staticmethod(run_checked)
        try:
            main([])
        except SystemExit as exc:
            if exc.code != 0:
                raise
        if not shown:
            raise SystemExit("Installed Overview did not become visible")
        print("Installed GUI showed Overview offscreen and exited.")
        return 0


if __name__ == "__main__":
    raise SystemExit(smoke())
