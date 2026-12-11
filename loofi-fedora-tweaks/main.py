import argparse
import logging
import os
import sys

# Ensure we can import from local modules
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from version import __version__

# Keep the startup log path available for error messages, but defer filesystem
# writes until after the root-launch guard has run.
LOG_DIR = os.path.expanduser("~/.local/share/loofi-fedora-tweaks")
LOG_FILE = os.path.join(LOG_DIR, "startup.log")


def _is_root_process() -> bool:
    """Return whether the current process has root effective privileges."""
    geteuid = getattr(os, "geteuid", None)
    if not callable(geteuid):
        return False
    try:
        return int(geteuid()) == 0
    except OSError:
        return False


def _configure_logging() -> None:
    """Set up startup logging after launch policy checks have completed."""
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        logging.basicConfig(
            filename=LOG_FILE,
            level=logging.DEBUG,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    except OSError:
        # Logging must not prevent a normal-user launch when the log directory
        # is unavailable or not writable.
        logging.basicConfig(
            level=logging.DEBUG,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )


_log = logging.getLogger("loofi.main")


def _notify_error(title: str, message: str):
    """Send a desktop notification when the GUI can't start."""
    import subprocess as _sp

    try:
        _sp.Popen(
            [
                "notify-send",
                "--app-name=Loofi Fedora Tweaks",
                "--icon=dialog-error",
                title,
                message,
            ],
            stdout=_sp.DEVNULL,
            stderr=_sp.DEVNULL,
        )
    except FileNotFoundError:
        pass  # notify-send not installed, nothing we can do


def _check_pyqt6():
    """Pre-flight check for PyQt6 availability with a helpful message."""
    try:
        from PyQt6.QtWidgets import QApplication  # noqa: F401

        return True
    except ImportError as exc:
        msg = str(exc)
        if "libGL" in msg:
            from utils.install_hints import build_install_hint

            hint = f"PyQt6 cannot load because libGL is missing.\nFix:  {build_install_hint('mesa-libGL mesa-libEGL')}"
        elif "No module named" in msg:
            from utils.install_hints import build_install_hint

            hint = f"PyQt6 is not installed.\nFix:  {build_install_hint('python3-pyqt6')}"
        else:
            hint = f"PyQt6 import failed: {msg}"

        _log.critical("PyQt6 check failed: %s", hint)
        print(f"ERROR: {hint}", file=sys.stderr)
        _notify_error("Loofi Fedora Tweaks — Cannot Start", hint)
        return False


def _startup_theme_name() -> str:
    """Return the saved or system theme name for GUI startup."""
    try:
        from utils.settings import SettingsManager

        settings = SettingsManager.instance()
        if settings.get("follow_system_theme", False):
            return "system"
        else:
            theme = settings.get("theme", "dark")
    except (ImportError, KeyError, RuntimeError, OSError, ValueError, TypeError) as exc:
        _log.debug("Theme preference lookup failed, using dark theme: %s", exc)
        theme = "dark"
    return theme if theme in {"dark", "light", "highcontrast"} else "dark"


def _theme_file_for(name: str) -> str | None:
    """Return the shared structural QSS filename for GUI theme startup."""
    return "base.qss"


def _forwarded_cli_help(arguments: list[str]) -> list[str] | None:
    """Return CLI arguments when help belongs to the ``--cli`` surface."""
    positions = [
        arguments.index(flag)
        for flag in ("--cli", "-c")
        if flag in arguments
    ]
    if not positions:
        return None
    position = min(positions)
    forwarded = arguments[position + 1 :]
    return forwarded if any(item in {"--help", "-h"} for item in forwarded) else None


def main(argv: list[str] | None = None):
    """Main entry point with argument parsing."""
    arguments = list(sys.argv[1:] if argv is None else argv)

    if _is_root_process():
        print(
            "ERROR: Do not run loofi-fedora-tweaks as root or with sudo. "
            "Run it as a regular desktop user; privileged changes use pkexec.",
            file=sys.stderr,
        )
        return 1

    _configure_logging()
    cli_help = _forwarded_cli_help(arguments)
    if cli_help is not None:
        from cli.main import main as cli_main

        return cli_main(cli_help)

    parser = argparse.ArgumentParser(
        prog="loofi-fedora-tweaks",
        description="System tweaks and maintenance for Fedora",
    )
    parser.add_argument(
        "--cli",
        "-c",
        action="store_true",
        help="Run in command-line mode (pass remaining args to CLI)",
    )
    parser.add_argument("--version", "-v", action="version", version=f"%(prog)s {__version__}")

    args, remaining = parser.parse_known_args(arguments)

    if args.cli:
        # Run CLI mode
        from cli.main import main as cli_main

        sys.exit(cli_main(remaining))
    else:
        # Run GUI
        _log.info("Starting Loofi Fedora Tweaks v%s (GUI)", __version__)

        if not _check_pyqt6():
            sys.exit(1)

        try:
            from PyQt6.QtWidgets import QApplication, QMessageBox
            from core.application_runtime import ApplicationRuntime, ShutdownResource
            from ui.main_window import MainWindow
            from utils.event_bus import EventBus
            from utils.log import configure_log_level
            from utils.settings import SettingsManager

            configure_log_level(SettingsManager.instance().get("log_level", "INFO"))
        except ImportError as exc:
            _log.critical("Failed to import GUI modules: %s", exc, exc_info=True)
            _notify_error("Loofi — Import Error", str(exc))
            sys.exit(1)

        try:
            app = QApplication(sys.argv)
            app.setApplicationName("loofi-fedora-tweaks")
            app.setDesktopFileName("loofi-fedora-tweaks")
            from PyQt6.QtGui import QIcon

            icon = QIcon.fromTheme("loofi-fedora-tweaks")
            if icon.isNull():
                asset_icon = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "loofi-fedora-tweaks.png")
                if os.path.exists(asset_icon):
                    icon = QIcon(asset_icon)
            if not icon.isNull():
                app.setWindowIcon(icon)

            runtime = ApplicationRuntime()
            event_bus = EventBus()
            runtime.register(
                "event-bus",
                ShutdownResource(
                    request_stop=event_bus.request_stop,
                    wait_for_stop=event_bus.wait_for_stop,
                ),
            )

            # Install the centralized error handler before runtime dispatch.
            from utils.error_handler import install_error_handler
            from utils.i18n import I18nManager

            install_error_handler()
            I18nManager.set_locale(app, I18nManager.get_preferred_locale())

            # Always load structural styling; ThemeManager only changes palette tokens.
            theme_name = _startup_theme_name()
            from ui.design import ThemeManager

            ThemeManager().apply(app, theme_name)

            window = MainWindow(runtime=runtime)
            # Keep QObject cleanup on the GUI thread before the runtime starts
            # its bounded resource workers.
            app.aboutToQuit.connect(window._request_runtime_stop)
            app.aboutToQuit.connect(runtime.shutdown)
            window.show()
            from PyQt6.QtCore import QTimer

            QTimer.singleShot(0, window.startup_after_show)
            _log.info("MainWindow shown successfully")
            sys.exit(app.exec())

        except (OSError, RuntimeError, ValueError, ImportError, TypeError, AttributeError) as exc:
            _log.critical("GUI startup crashed: %s", exc, exc_info=True)
            # Try to show a Qt error dialog if QApplication exists
            try:
                if QApplication.instance():
                    QMessageBox.critical(
                        None,
                        "Loofi Fedora Tweaks — Startup Error",
                        f"The application failed to start:\n\n{exc}\n\nCheck the log at:\n{LOG_FILE}",
                    )
            except (RuntimeError, OSError, ValueError, TypeError, AttributeError) as e:
                _log.debug("Failed to show Qt error dialog: %s", e)
            _notify_error("Loofi — Startup Crash", str(exc))
            print(f"FATAL: {exc}", file=sys.stderr)
            print(f"Log file: {LOG_FILE}", file=sys.stderr)
            sys.exit(1)


if __name__ == "__main__":
    raise SystemExit(main())
