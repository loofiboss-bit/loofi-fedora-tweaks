"""Responsive page scaffolding and compatibility layout primitives."""

from __future__ import annotations

from dataclasses import dataclass

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont, QFontMetrics
from PyQt6.QtWidgets import (
    QBoxLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ui.components.actions import ActionBar
from ui.components.feedback import StatusBadge
from ui.design import DesignTokens, semantic_color
from ui.icon_pack import get_qicon
from ui.presentation import button_label, visible_label


@dataclass(frozen=True)
class LayoutMetrics:
    """Font-derived dimensions used by the desktop shell."""

    line_height: int
    spacing_small: int
    spacing_medium: int
    spacing_large: int
    page_margin: int
    sidebar_width: int
    sidebar_collapsed_width: int
    header_height: int
    status_height: int

    @classmethod
    def from_widget(cls, widget: QWidget) -> "LayoutMetrics":
        try:
            fm = QFontMetrics(widget.font())
            line_height = max(14, fm.height())
        except (AttributeError, TypeError):
            line_height = 16
        return cls(
            line_height=line_height,
            spacing_small=max(8, ((int(line_height * 0.45) + 3) // 4) * 4),
            spacing_medium=max(12, ((int(line_height * 0.75) + 3) // 4) * 4),
            spacing_large=max(20, ((int(line_height * 1.3) + 3) // 4) * 4),
            page_margin=max(20, int(line_height * 1.5)),
            sidebar_width=min(248, max(224, int(line_height * 15))),
            sidebar_collapsed_width=min(68, max(60, int(line_height * 3.8))),
            header_height=max(60, int(line_height * 4.0)),
            status_height=max(28, int(line_height * 2.0)),
        )


class PageHeader(QFrame):
    """Page title, location, description, and compact caller-owned actions."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("pageHeader")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 14, 24, 10)
        layout.setSpacing(4)

        top_row = QGridLayout()
        self._header_grid = top_row
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(12)
        top_row.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        self.eyebrow = QPushButton("")
        self.eyebrow.setObjectName("pageHeaderEyebrow")
        self.eyebrow.setFlat(True)
        self.eyebrow.setCursor(Qt.CursorShape.PointingHandCursor)
        self.eyebrow.setMinimumSize(36, 36)
        self.eyebrow.setVisible(False)
        top_row.addWidget(self.eyebrow, 0, 0)
        self.title = QLabel("")
        self.title.setObjectName("pageHeaderTitle")
        self.title.setWordWrap(True)
        self.title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        title_font = QFont(self.font())
        title_font.setPointSizeF(max(10.0, title_font.pointSizeF()) * DesignTokens().typography.page_title_scale)
        title_font.setWeight(QFont.Weight.DemiBold)
        self.title.setFont(title_font)
        top_row.addWidget(self.title, 0, 1)
        top_row.setColumnStretch(1, 1)
        self.action_bar = ActionBar(self)
        self.action_bar.setAccessibleName(self.tr("Page actions"))
        self.actions_layout = self.action_bar.row_layout
        top_row.addWidget(self.action_bar, 0, 2)

        self.activity_button = QToolButton(self)
        self.activity_button.setObjectName("pageHeaderActivityButton")
        self.activity_button.setMinimumSize(36, 36)
        self.activity_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.activity_button.setIcon(get_qicon("history", size=20, tint=semantic_color("text")))
        self.activity_button.setAccessibleName(self.tr("Activity"))
        self.activity_button.setToolTip(self.tr("Activity"))
        top_row.addWidget(self.activity_button, 0, 3)

        self.settings_button = QToolButton(self)
        self.settings_button.setObjectName("pageHeaderSettingsButton")
        self.settings_button.setMinimumSize(36, 36)
        self.settings_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.settings_button.setIcon(get_qicon("settings", size=20, tint=semantic_color("text")))
        self.settings_button.setAccessibleName(self.tr("Application settings"))
        self.settings_button.setToolTip(self.tr("Settings"))
        top_row.addWidget(self.settings_button, 0, 4)

        self.description = QLabel("")
        self.description.setObjectName("pageHeaderDescription")
        self.description.setWordWrap(True)

        self.status = StatusBadge("")
        self.status.setProperty("pageHeaderStatus", True)
        self.status.setVisible(False)

        layout.addLayout(top_row)
        layout.addWidget(self.description)
        layout.addWidget(self.status, 0, Qt.AlignmentFlag.AlignLeft)
        self.setAccessibleName(self.tr("Page header"))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._reflow_title()

    def _reflow_title(self) -> None:
        """Reflow titles and actions before enlarged controls become clipped."""
        controls = (self.eyebrow, self.action_bar, self.activity_button, self.settings_button)
        action_width = 0
        for index in range(self.actions_layout.count()):
            item = self.actions_layout.itemAt(index)
            action_widget = item.widget() if item is not None else None
            if action_widget is not None and not action_widget.isHidden():
                extra = 0
                if isinstance(action_widget, QToolButton) and action_widget.popupMode() == QToolButton.ToolButtonPopupMode.MenuButtonPopup:
                    extra = 26
                action_width += max(action_widget.sizeHint().width(), action_widget.minimumSizeHint().width()) + extra + 8
        adjacent_width = sum(control.sizeHint().width() + 12 for control in
                             (self.eyebrow, self.activity_button, self.settings_button) if not control.isHidden())
        # Grid columns retain their spacing when the title spans another row.
        # Include that space before adjacent buttons are allowed to shrink.
        grid_spacing = max(0, self._header_grid.horizontalSpacing()) * 4
        vertical_actions = action_width + adjacent_width + 48 + grid_spacing > self.width()
        stack_actions = action_width + 48 > self.width()
        self.actions_layout.setDirection(QBoxLayout.Direction.TopToBottom if stack_actions else QBoxLayout.Direction.LeftToRight)
        required = QFontMetrics(self.title.font()).horizontalAdvance(self.title.text())
        for widget in controls:
            if not widget.isHidden():
                required += widget.sizeHint().width() + 12
        compact = vertical_actions or required + 48 > self.width()
        for layout_widget in (self.title, *controls):
            self._header_grid.removeWidget(layout_widget)
        self._header_grid.addWidget(self.eyebrow, 0, 0)
        self._header_grid.addWidget(self.title, 1 if compact else 0, 0 if compact else 1, 1, 5 if compact else 1)
        self._header_grid.addWidget(self.action_bar, 2 if vertical_actions else 0, 0 if vertical_actions else 2, 1, 5 if vertical_actions else 1)
        self._header_grid.addWidget(self.activity_button, 0, 3)
        self._header_grid.addWidget(self.settings_button, 0, 4)
        self.title.setMinimumHeight(max(1, self.title.heightForWidth(max(1, self.width() - 48 if compact else self.title.width()))))

    def set_content(self, area: str, title: str, description: str = "") -> None:
        area_text = visible_label(area)
        title_text = visible_label(title)
        self.eyebrow.setText(button_label(area_text))
        self.eyebrow.setAccessibleName(area_text)
        normalized_area = area_text.casefold()
        normalized_title = title_text.casefold()
        self.eyebrow.setVisible(
            bool(normalized_area) and normalized_area != normalized_title
        )
        self.title.setText(title_text)
        self._reflow_title()
        self.description.setText(description)
        self.description.setVisible(bool(description))
        self.setAccessibleName(title_text or self.tr("Page header"))
        self.setAccessibleDescription(description)

    def set_status(self, text: str = "", *, kind: str = "info", description: str = "") -> None:
        """Show one optional non-color-only current page status."""
        self.status.setVisible(bool(text))
        if text:
            self.status.set_status(text, kind=kind, description=description)

    def add_action(self, widget: QWidget, *, primary: bool = False) -> None:
        self.action_bar.add_action(widget, primary=primary)
        self._reflow_title()

    def clear_actions(self) -> None:
        """Detach route-owned actions before the shell changes page."""
        self.action_bar.clear_actions()
        self._reflow_title()


class CurrentPageStack(QWidget):
    """Keep hidden workflow views out of scroll-area height calculations."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pages: list[QWidget] = []
        self._current_index = -1
        self._body = QVBoxLayout(self)
        self._body.setContentsMargins(0, 0, 0, 0)
        self._body.setSpacing(0)

    def addWidget(self, page: QWidget) -> int:
        index = len(self._pages)
        self._pages.append(page)
        self._body.addWidget(page)
        page.setVisible(index == 0)
        if index == 0:
            self._current_index = 0
        return index

    def currentIndex(self) -> int:
        return self._current_index

    def currentWidget(self) -> QWidget | None:
        return self._pages[self._current_index] if self._current_index >= 0 else None

    def setCurrentIndex(self, index: int) -> None:
        if not 0 <= index < len(self._pages):
            return
        self._current_index = index
        for position, page in enumerate(self._pages):
            page.setVisible(position == index)
        self.updateGeometry()


class ContentColumn(QWidget):
    """Bounded or fluid content area aligned with the shell page header."""

    def __init__(self, parent: QWidget | None = None, *, fluid: bool = False) -> None:
        super().__init__(parent)
        tokens = DesignTokens()
        self.setObjectName("contentColumn")
        self._fluid = bool(fluid)
        if not self._fluid:
            self.setMaximumWidth(tokens.content_max_width)
        # Responsive pages must be allowed to shrink below their current
        # multi-column size hint so child grids can reflow before the shared
        # vertical scroll area calculates its range.
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(tokens.space_6, tokens.space_3, tokens.space_6, tokens.space_6)
        self.body.setSpacing(tokens.space_3)
        self.setAccessibleName(self.tr("Page content"))

    def add_widget(self, widget: QWidget, stretch: int = 0) -> None:
        self.body.addWidget(widget, stretch)

    def add_layout(self, layout, stretch: int = 0) -> None:
        self.body.addLayout(layout, stretch)


class SectionHeader(QFrame):
    """Consistent in-page section title, purpose, and optional single action."""

    def __init__(
        self,
        title: str,
        description: str = "",
        *,
        action: QWidget | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("sectionHeader")
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 4, 0, 4)
        row.setSpacing(12)
        copy = QVBoxLayout()
        copy.setContentsMargins(0, 0, 0, 0)
        copy.setSpacing(4)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("sectionHeaderTitle")
        section_font = QFont(self.font())
        section_font.setPointSizeF(max(10.0, section_font.pointSizeF()) * DesignTokens().typography.section_title_scale)
        section_font.setWeight(QFont.Weight.DemiBold)
        self.title_label.setFont(section_font)
        self.title_label.setWordWrap(True)
        self.description_label = QLabel(description)
        self.description_label.setObjectName("sectionHeaderDescription")
        self.description_label.setWordWrap(True)
        self.description_label.setVisible(bool(description))
        copy.addWidget(self.title_label)
        copy.addWidget(self.description_label)
        row.addLayout(copy, 1)
        self.action = action
        if action is not None:
            row.addWidget(action, 0, Qt.AlignmentFlag.AlignTop)
        self.setAccessibleName(title)
        self.setAccessibleDescription(description)


class PageScaffold(QWidget):
    """Stable content hierarchy below the shell-owned page header."""

    def __init__(
        self,
        accessible_name: str = "",
        description: str = "",
        parent: QWidget | None = None,
        *,
        fluid: bool = False,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("pageScaffold")
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        content_row = QHBoxLayout()
        content_row.setContentsMargins(0, 0, 0, 0)
        content_row.setSpacing(0)
        self.content = ContentColumn(self, fluid=fluid)
        self.content_column = self.content
        self.content_layout = self.content.body
        content_row.addWidget(self.content, 1)
        if not fluid:
            content_row.addStretch()
        outer.addLayout(content_row, 1)
        self.setAccessibleName(accessible_name or self.tr("Page content"))
        self.setAccessibleDescription(description)

    def set_page_description(self, accessible_name: str, description: str = "") -> None:
        self.setAccessibleName(accessible_name or self.tr("Page content"))
        self.setAccessibleDescription(description)

    def add_widget(self, widget: QWidget, stretch: int = 0) -> None:
        self.content.add_widget(widget, stretch)

    def add_layout(self, layout, stretch: int = 0) -> None:
        self.content.add_layout(layout, stretch)


class AdaptiveGrid(QWidget):
    """Responsive one-to-three-column grid for shared cards."""

    def __init__(
        self,
        min_column_width: int = 260,
        parent: QWidget | None = None,
        *,
        column_breakpoints: tuple[tuple[int, int], ...] = (),
    ) -> None:
        super().__init__(parent)
        self.min_column_width = min_column_width
        self.column_breakpoints = tuple(sorted(column_breakpoints))
        self._items: list[QWidget] = []
        self._columns = 0
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Minimum)
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(16)
        self.grid.setVerticalSpacing(16)

    def add_card(self, widget: QWidget) -> None:
        self._items.append(widget)
        self._reflow(max(1, self.width()))

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int):  # noqa: N802 - Qt layout compatibility
        return self.grid.itemAt(index)

    def resizeEvent(self, event) -> None:
        self._reflow(max(1, self.width()))
        super().resizeEvent(event)

    def _reflow(self, width: int) -> None:
        if self.column_breakpoints:
            columns = 1
            for minimum_width, count in self.column_breakpoints:
                if width >= minimum_width:
                    columns = max(1, count)
        else:
            columns = max(1, min(3, width // self.min_column_width))
        if columns == self._columns and self.grid.count() == len(self._items):
            return
        self._columns = columns
        while self.grid.count():
            self.grid.takeAt(0)
        for index, widget in enumerate(self._items):
            row, col = divmod(index, columns)
            self.grid.addWidget(widget, row, col)
        for col in range(columns):
            self.grid.setColumnStretch(col, 1)


def make_page_title(text: str) -> QLabel:
    """Return a compatibility title label for pages not yet scaffolded."""
    label = QLabel(text)
    label.setObjectName("header")
    font = QFont(label.font())
    font.setBold(True)
    label.setFont(font)
    label.setWordWrap(True)
    label.setAccessibleName(text)
    return label
