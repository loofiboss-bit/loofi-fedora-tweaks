"""
Notification Toast — v29.0 "Usability & Polish"

Slide-in toast widget that appears at the top-right of the main window
when a new notification is added to NotificationCenter.

Usage::

    from ui.notification_toast import NotificationToast

    toast = NotificationToast(parent_window)
    toast.show_toast("Update Complete", "All packages updated successfully.")
"""

from PyQt6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, Qt, QTimer
from PyQt6.QtGui import QPainter, QPainterPath
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QToolButton, QVBoxLayout, QWidget

from ui.design import semantic_color, semantic_qcolor
from ui.icon_pack import get_qicon

# Categories resolve through semantic roles so live theme changes stay coherent.
_CATEGORY_ROLES = {
    "general": "accent",
    "overview": "accent",
    "manage": "accent",
    "hardware": "warning",
    "network & security": "error",
    "personalize": "accent",
    "developer": "success",
    "automation": "accent",
    "health & logs": "success",
    "health": "success",
    "profile": "accent",
    "security": "error",
    "system": "warning",
}


class NotificationToast(QWidget):
    """Animated slide-in toast notification widget."""

    DISPLAY_MS = 4000  # Auto-hide after 4 seconds
    TOAST_WIDTH = 360
    TOAST_HEIGHT = 72

    def __init__(self, parent=None):
        super().__init__(parent)
        line_height = max(14, self.fontMetrics().height())
        scaled_width = max(self.TOAST_WIDTH, int(line_height * 22))
        self.setMinimumSize(self.TOAST_WIDTH, self.TOAST_HEIGHT)
        self.setMaximumWidth(max(scaled_width, self.TOAST_WIDTH + 80))
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)

        self._accent_role = "accent"
        self._anim: QPropertyAnimation | None = None
        self._anim_out: QPropertyAnimation | None = None
        self._auto_hide_timer = QTimer(self)
        self._auto_hide_timer.setSingleShot(True)
        self._auto_hide_timer.timeout.connect(self._slide_out)

        # Layout
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 10, 10, 10)
        layout.setSpacing(10)

        # Accent bar is painted in paintEvent

        self._icon_label = QLabel()
        self._icon_label.setObjectName("toastIcon")
        self._icon_label.setAccessibleName(self.tr("Notification"))
        self._icon_label.setPixmap(get_qicon("info", 18, semantic_color(self._accent_role)).pixmap(18, 18))
        layout.addWidget(self._icon_label, 0, Qt.AlignmentFlag.AlignTop)

        # Text area
        text_col = QVBoxLayout()
        text_col.setSpacing(2)

        self._title_label = QLabel("")
        self._title_label.setObjectName("toastTitle")
        self._title_label.setTextFormat(Qt.TextFormat.PlainText)
        self._title_label.setWordWrap(True)
        text_col.addWidget(self._title_label)

        self._message_label = QLabel("")
        self._message_label.setObjectName("toastMessage")
        self._message_label.setTextFormat(Qt.TextFormat.PlainText)
        self._message_label.setWordWrap(True)
        text_col.addWidget(self._message_label)

        layout.addLayout(text_col, 1)

        # Close button
        close_btn = QToolButton()
        close_btn.setText("×")
        close_btn.setAccessibleName(self.tr("Close notification"))
        close_btn.setToolTip(self.tr("Close"))
        close_btn.setObjectName("toastCloseBtn")
        close_btn.clicked.connect(self._slide_out)
        layout.addWidget(close_btn, 0, Qt.AlignmentFlag.AlignTop)

    def show_toast(
        self,
        title: str,
        message: str,
        category: str = "general",
    ) -> None:
        """Display a toast notification with slide-in animation."""
        self._title_label.setText(title)
        self._message_label.setText(message[:120])  # Truncate long messages
        self._accent_role = _CATEGORY_ROLES.get(category, "accent")
        icon_label = getattr(self, "_icon_label", None)
        if isinstance(icon_label, QLabel):
            icon_label.setPixmap(get_qicon("info", 18, semantic_color(self._accent_role)).pixmap(18, 18))

        for anim_attr in ("_anim", "_anim_out"):
            running = self.__dict__.get(anim_attr)
            stop = getattr(running, "stop", None)
            if callable(stop):
                stop()

        if type(self) is NotificationToast:
            self.adjustSize()

        # Position at top-right of parent
        if self.parent():
            parent = self.parent()
            raw_width = self.width() if type(self) is NotificationToast else self.TOAST_WIDTH
            raw_height = self.height() if type(self) is NotificationToast else self.TOAST_HEIGHT
            toast_width = raw_width if isinstance(raw_width, int) and raw_width > 0 else self.TOAST_WIDTH
            toast_height = raw_height if isinstance(raw_height, int) and raw_height > 0 else self.TOAST_HEIGHT
            x = max(16, parent.width() - toast_width - 16)  # type: ignore[union-attr]
            y_start = -toast_height
            y_end = 60  # Below breadcrumb bar

            self.move(x, y_start)
            self.show()
            self.raise_()

            # Slide-in animation
            self._anim = QPropertyAnimation(self, b"pos")
            self._anim.setDuration(300)
            self._anim.setStartValue(QPoint(x, y_start))
            self._anim.setEndValue(QPoint(x, y_end))
            self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
            self._anim.start()

            self._auto_hide_timer.start(self.DISPLAY_MS)
        else:
            self.show()
            self._auto_hide_timer.start(self.DISPLAY_MS)

    def _slide_out(self) -> None:
        """Slide out and hide."""
        self._auto_hide_timer.stop()

        if self.parent():
            current_pos = self.pos()
            raw_height = self.height() if type(self) is NotificationToast else self.TOAST_HEIGHT
            toast_height = raw_height if isinstance(raw_height, int) and raw_height > 0 else self.TOAST_HEIGHT
            end_pos = QPoint(current_pos.x(), -toast_height)

            self._anim_out = QPropertyAnimation(self, b"pos")
            self._anim_out.setDuration(200)
            self._anim_out.setStartValue(current_pos)
            self._anim_out.setEndValue(end_pos)
            self._anim_out.setEasingCurve(QEasingCurve.Type.InCubic)
            self._anim_out.finished.connect(self.hide)
            self._anim_out.start()
        else:
            self.hide()

    def paintEvent(self, event):
        """Custom paint with rounded rectangle background and accent bar."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Background
        path = QPainterPath()
        path.addRoundedRect(0.0, 0.0, float(self.width()), float(self.height()), 10.0, 10.0)
        painter.fillPath(path, semantic_qcolor("surface"))

        # Left accent bar
        accent_path = QPainterPath()
        accent_path.addRoundedRect(0.0, 0.0, 4.0, float(self.height()), 2.0, 2.0)
        painter.fillPath(accent_path, semantic_qcolor(self._accent_role))

        # Border
        painter.setPen(semantic_qcolor("border"))
        painter.drawPath(path)

        painter.end()
