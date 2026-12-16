"""Read-only handoff to the profile library after an interrupted review."""
from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import QWidget

from ui.components.actions import SecondaryButton
from ui.components.cards import Card


class ProfileResumeCard(Card):
    openRequested = pyqtSignal()

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent=parent)
        self.description_label.setTextFormat(Qt.TextFormat.PlainText)
        self.review_button = SecondaryButton(self.tr("Open profiles"))
        self.review_button.clicked.connect(self.openRequested.emit)
        self.add_widget(self.review_button)
        self.hide()

    def refresh(self) -> None:
        """Read only the small private progress index on entry, never poll settings."""
        from core.tasks.profile_progress import ProfileProgressStore

        try:
            plans = ProfileProgressStore().pending()
        except (OSError, ValueError):
            self.set_heading(self.tr("Progress unavailable"), self.tr("Could not read the saved selection. Check Activity before trying again."))
            self.review_button.hide()
            self.show()
            return
        if not plans:
            self.hide()
            return
        completed = sum(step.status == "succeeded" for plan in plans for step in plan.steps)
        total = sum(len(plan.steps) for plan in plans)
        description = self.tr("%1 of %2 settings verified earlier. Review the remaining choices against your current desktop before applying them.")
        self.set_heading(self.tr("Unfinished settings"), description.replace("%1", str(completed)).replace("%2", str(total)))
        self.review_button.show()
        self.show()
