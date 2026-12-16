#!/usr/bin/env python3
"""Exercise Overview and review dialogs at several Qt scales, themes and text sizes.

This fixture never reads or changes desktop settings. Native-platform runs
briefly show these widgets; they do not drive another application's input.
Human screen-reader usability and hardware behavior require separate evidence.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def _isolated_paths(directory: str) -> dict[str, str]:
    return {"HOME": directory, **{
        f"XDG_{kind}_HOME": str(Path(directory) / kind.lower())
        for kind in ("CONFIG", "DATA", "CACHE", "STATE")
    }}


def _scroll_to_focused_button(area, button) -> None:
    # A stretched button may be wider than the logical screen at 200% scale.
    # Require the full label and button height inside the scrolled viewport.
    assert area.focusWidget() is button
    area.ensureWidgetVisible(button, 0, 10)
    viewport = area.viewport()
    center = button.mapTo(viewport, button.rect().center())
    label = button.fontMetrics().boundingRect(button.text())
    label.setHeight(button.height())
    label.moveCenter(center)
    assert viewport.rect().contains(label), (viewport.rect(), label)


def _check_control_center(app, width: int, height: int, screenshot: Path | None, *, sv: bool = False) -> list[str]:
    """Exercise navigation only. No controller or system writer is attached."""
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QScrollArea
    from core.tasks.profile_progress import ProfileProgress, ProgressStep
    from ui.overview_page import OverviewPage

    platform = SimpleNamespace(is_fedora=True, desktop=SimpleNamespace(value="kde"),
                               deployment_backend=SimpleNamespace(value="dnf5"))
    plan = ProfileProgress("a" * 32, "Workspace", "kde", (
        ProgressStep("kde-dolphin-editable-location", "true", "succeeded", "run1"),
        ProgressStep("kde-dolphin-remember-tabs", "false", "interrupted"),
    ))
    with patch("core.tasks.profile_progress.ProfileProgressStore.pending", return_value=(plan,)), \
            patch("utils.settings.SettingsManager.instance") as settings:
        settings.return_value.get.return_value = False
        page = OverviewPage(platform)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(page)
        area.resize(width, height)
        routes = []
        page.contextRouteRequested.connect(lambda *args: routes.append(args))
        try:
            area.show()
            assert QTest.qWaitForWindowExposed(area, 3000)
            app.processEvents()
            card = page.resume_card
            assert card.isVisible() and ("1 av 2" if sv else "1 of 2") in card.description_label.text()
            assert card.accessibleName() == ("Oavslutade inställningar" if sv else "Unfinished settings")
            assert card.accessibleDescription() == card.description_label.text()
            assert card.review_button.accessibleName() == ("Öppna profiler" if sv else "Open profiles")
            card.review_button.setFocus()
            _scroll_to_focused_button(area, card.review_button)
            if screenshot is not None:
                assert area.grab().save(str(screenshot.with_name("resume-" + screenshot.name)))
            QTest.keyClick(card.review_button, Qt.Key.Key_Space)
            assert routes == [("tune", {"section": "profiles"})]
            assert page.jump_start_button.accessibleName() == ("Smart start" if sv else "Smart Start")
            page.jump_start_button.setFocus()
            QTest.keyClick(page.jump_start_button, Qt.Key.Key_Space)
            assert area.focusWidget() is page.goal
            assert page.goal.accessibleName() == ("Välj ett mål för skrivbordet" if sv else "Choose a desktop goal")
            index = page.goal.findData("folder-workspace")
            assert index >= 0
            QTest.keyClick(page.goal, Qt.Key.Key_Home)
            for _ in range(index):
                QTest.keyClick(page.goal, Qt.Key.Key_Down)
            assert page.goal.currentData() == "folder-workspace"
            assert page.goal.currentText() == ("Mappar och flikar" if sv else "Folder workspace")
            if sv:
                assert page.goal_detail.text().startswith("Öppna tidigare mappar")
            assert page.review_goal.accessibleName() == ("Granska inställningar" if sv else "Review settings")
            assert page.review_goal.accessibleDescription() == page.goal_detail.text() != ""
            app.processEvents()
            QTest.keyClick(page.goal, Qt.Key.Key_Tab)
            assert area.focusWidget() is page.review_goal
            app.processEvents()
            _scroll_to_focused_button(area, page.review_goal)
            detail = page.goal_detail
            assert detail.height() >= detail.heightForWidth(detail.width()), (detail.size(), detail.heightForWidth(detail.width()))
            assert len(routes) == 1
            if screenshot is not None:
                assert area.grab().save(str(screenshot.with_name("overview-" + screenshot.name)))
            QTest.keyClick(page.review_goal, Qt.Key.Key_Space)
            assert routes[1:] == [("tune", {"section": "profiles", "preset_id": "folder-workspace"})]
            return ["resume_progress_and_name", "focused_resume_text_visible", "resume_opens_profiles", "smart_start_focus",
                    "goal_accessible_name_and_detail", "goal_wrapped_detail", "goal_tab_to_review", "focused_review_text_visible", "goal_explicit_review"]
        finally:
            page.cleanup()
            area.close()


def _check_profile_review(app, width: int, height: int, screenshot: Path | None, *, sv: bool = False) -> list[str]:
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QDialog, QDialogButtonBox
    from ui.tweak_profiles import ProfileSelectionDialog

    def tr(text: str) -> str:
        return app.translate("MainWindow", text)

    review = ProfileSelectionDialog(
        tr("Review unfinished plan: %1").replace("%1", "Workspace"),
        tr("Current values were read again. Only checked changes will be applied. Cancel to keep this plan for later."),
        [("kde-dolphin-editable-location", f"Dolphin 1 [{tr('Verified earlier')}]", False),
         ("kde-dolphin-remember-tabs", f"Dolphin 2 [{tr('Ready to change')}]", True)],
        require_selection=True,
    )
    try:
        review.resize(width, height)
        review.show()
        assert QTest.qWaitForWindowExposed(review, 3000)
        app.processEvents()
        buttons = review.findChild(QDialogButtonBox)
        accept = buttons.button(QDialogButtonBox.StandardButton.Ok)
        cancel = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        assert review.width() <= width and review.height() <= height, (review.size(), width, height)
        assert accept.accessibleName() == ("Använd valda inställningar" if sv else "Apply selected settings")
        assert cancel.accessibleName() == ("Avbryt" if sv else "Cancel")
        if sv:
            assert review.windowTitle() == "Granska oavslutad plan: Workspace"
            assert "Verifierad tidigare" in review.entries.item(0).text()
            assert "Redo att ändras" in review.entries.item(1).text()
        assert cancel.isDefault() and not accept.isDefault()
        assert review.entries.accessibleName() == ("Profilinställningar" if sv else "Profile settings")
        assert not review.entries.item(0).flags() & Qt.ItemFlag.ItemIsEnabled
        assert review.selected_ids() == ("kde-dolphin-remember-tabs",)
        review.entries.setFocus()
        QTest.keyClick(review.entries, Qt.Key.Key_End)
        assert review.entries.currentRow() == 1
        QTest.keyClick(review.entries, Qt.Key.Key_Space)
        assert not review.selected_ids() and not accept.isEnabled()
        QTest.keyClick(review.entries, Qt.Key.Key_Space)
        assert review.selected_ids() == ("kde-dolphin-remember-tabs",) and accept.isEnabled()
        QTest.keyClick(review.entries, Qt.Key.Key_Tab)
        assert review.focusWidget() in (cancel, accept)
        if screenshot is not None:
            assert review.grab().save(str(screenshot.with_name("profile-" + screenshot.name)))
        QTest.keyClick(review.focusWidget(), Qt.Key.Key_Escape)
        assert not review.isVisible() and review.result() == QDialog.DialogCode.Rejected
        return ["profile_bounded_geometry", "profile_accessible_name", "profile_completed_disabled", "profile_space_toggles_remaining",
                "profile_tab_to_buttons", "profile_cancel_default", "profile_escape_cancels"]
    finally:
        review.close()


def _check_swedish(app, width: int, height: int, screenshot: Path | None) -> list[str]:
    from PyQt6.QtCore import QTranslator

    translator = QTranslator()
    assert translator.load(str(ROOT / "loofi-fedora-tweaks/resources/translations/sv.qm"))
    assert app.installTranslator(translator)
    try:
        image = screenshot.with_name("sv-" + screenshot.name) if screenshot is not None else None
        checks = _check_control_center(app, width, height, image, sv=True)
        checks.extend(_check_profile_review(app, width, height, image, sv=True))
        return ["sv_" + check for check in checks]
    finally:
        app.removeTranslator(translator)


def check_case(theme: str, point_size: int, screenshot: Path | None = None) -> dict[str, object]:
    with tempfile.TemporaryDirectory(prefix="loofi-accessibility-") as home, patch.dict(os.environ, _isolated_paths(home)):
        return _check_case(theme, point_size, screenshot)


def _check_case(theme: str, point_size: int, screenshot: Path | None) -> dict[str, object]:
    from PyQt6.QtCore import QPoint, Qt
    from PyQt6.QtGui import QFont
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication, QDialog
    from ui.confirm_dialog import ReviewedActionDialog
    from ui.design.theme_manager import ThemeManager

    app = QApplication.instance() or QApplication([])
    original_font, original_style = app.font(), app.styleSheet()
    app.setFont(QFont("Sans Serif", point_size))
    ThemeManager().apply(app, theme)
    dialog = ReviewedActionDialog(
        "Change system setting: Parallel downloads",
        "Apply this exact setting value and verify it before reporting success.",
        "Setting: Parallel downloads\nCurrent: 3\nSelected: 10\nScope: this computer, all users.",
        "Automatic rollback is unavailable. After a verified change, Tweaks can offer the recorded previous value for a separate verified restore.",
        require_no_rollback_acceptance=True,
    )
    try:
        available = dialog.screen().availableGeometry()
        width, height = min(720, available.width()), min(500, available.height())
        dialog.resize(width, height)
        dialog.show()
        QTest.qWaitForWindowExposed(dialog, 3000)
        app.processEvents()
        assert dialog.width() <= width, f"Review exceeds logical work-area width: {dialog.width()} > {width}"
        assert dialog.height() <= height, f"Review exceeds logical work-area height: {dialog.height()} > {height}"
        for button in (dialog.cancel_button, dialog.accept_button):
            position = button.mapTo(dialog, QPoint(0, 0))
            assert dialog.rect().contains(position)
            assert dialog.rect().contains(position + QPoint(button.width() - 1, button.height() - 1))
        assert dialog.scope_view.accessibleName()
        assert dialog.no_rollback_checkbox.accessibleDescription()
        assert dialog.cancel_button.isDefault()
        assert not dialog.accept_button.isEnabled()
        dialog.scope_view.setFocus()
        QTest.keyClick(dialog.scope_view, Qt.Key.Key_Tab)
        assert dialog.focusWidget() is dialog.no_rollback_checkbox, "Tab is trapped in scope text"
        QTest.keyClick(dialog.no_rollback_checkbox, Qt.Key.Key_Space)
        assert dialog.accepts_no_rollback and dialog.accept_button.isEnabled()
        if screenshot is not None:
            screenshot.parent.mkdir(parents=True, exist_ok=True)
            assert dialog.grab().save(str(screenshot))
        QTest.keyClick(dialog.no_rollback_checkbox, Qt.Key.Key_Escape)
        assert dialog.result() == QDialog.DialogCode.Rejected
        return {
            "theme": theme, "font_points": point_size,
            "platform": app.platformName(), "device_pixel_ratio": dialog.devicePixelRatioF(),
            "logical_test_area": [width, height],
            "dialog_size": [dialog.width(), dialog.height()],
            "checks": ["bounded_geometry", "visible_primary_buttons", "accessible_scope_and_acceptance",
                       "cancel_default", "tab_leaves_scope", "space_accepts_explicitly", "escape_cancels",
                       *_check_control_center(app, width, height, screenshot),
                       *_check_profile_review(app, width, height, screenshot),
                       *_check_swedish(app, width, height, screenshot)],
        }
    finally:
        dialog.close()
        app.setFont(original_font)
        app.setStyleSheet(original_style)
        app.processEvents()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", choices=("offscreen", "wayland", "xcb"), default="offscreen")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "test-results" / "accessibility")
    parser.add_argument("--case", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--theme", default="dark", help=argparse.SUPPRESS)
    parser.add_argument("--font-points", type=int, default=12, help=argparse.SUPPRESS)
    parser.add_argument("--scale", default="1", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.case:
        sys.path.insert(0, str(ROOT / "loofi-fedora-tweaks"))
        os.environ["QT_QPA_PLATFORM"] = args.platform
        os.environ["QT_SCALE_FACTOR"] = args.scale
        image = args.output_dir / f"review-{args.theme}-{args.scale}-{args.font_points}.png"
        print(json.dumps(check_case(args.theme, args.font_points, image), sort_keys=True))
        return 0
    args.output_dir.mkdir(parents=True, exist_ok=True)
    results = []
    for scale in ("1", "1.25", "1.5", "2"):
        for theme in ("light", "dark", "highcontrast"):
            for points in (12, 18):
                with tempfile.TemporaryDirectory(prefix="loofi-accessibility-") as directory:
                    env = os.environ.copy()
                    env.update(_isolated_paths(directory))
                    result = subprocess.run(
                        [sys.executable, str(Path(__file__).resolve()), "--case", "--platform", args.platform,
                         "--output-dir", str(args.output_dir), "--theme", theme, "--font-points", str(points), "--scale", scale],
                        capture_output=True, text=True, check=True, timeout=30, env=env,
                    )
                results.append(json.loads(result.stdout))
    report = {"cases": results, "case_count": len(results), "scope": "Qt review geometry, English and Swedish Smart Start, interrupted profiles and keyboard navigation"}
    (args.output_dir / "summary.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
