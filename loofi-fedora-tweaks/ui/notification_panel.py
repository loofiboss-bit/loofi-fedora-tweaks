"""
Notification Panel - Slide-out notification display.
Part of v13.5 UX Polish.
"""

import time

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QToolButton,
    QVBoxLayout,
    QWidget,
)


class NotificationCard(QFrame):
    """Single notification card widget."""

    def __init__(self, notification, on_dismiss=None, parent=None):
        super().__init__(parent)
        self.notification = notification
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setObjectName("notifCard")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)

        # Header row
        header = QHBoxLayout()
        title = QLabel(str(notification.title))
        title.setTextFormat(Qt.TextFormat.PlainText)
        title.setWordWrap(True)
        title_font = QFont(title.font())
        title_font.setWeight(QFont.Weight.DemiBold)
        title.setFont(title_font)
        header.addWidget(title, 1)

        dismiss_btn = QToolButton()
        dismiss_btn.setText("×")
        dismiss_btn.setAccessibleName(self.tr("Dismiss notification"))
        dismiss_btn.setToolTip(self.tr("Dismiss"))
        dismiss_btn.setObjectName("notifDismissBtn")
        if on_dismiss:
            dismiss_btn.clicked.connect(lambda: on_dismiss(notification.id))
        header.addWidget(dismiss_btn, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(header)

        # Message
        msg = QLabel(str(notification.message))
        msg.setTextFormat(Qt.TextFormat.PlainText)
        msg.setWordWrap(True)
        msg.setObjectName("notifMessage")
        layout.addWidget(msg)

        # Timestamp
        elapsed = max(0, int(time.time() - notification.timestamp))
        if elapsed < 60:
            time_str = self.tr("Just now")
        elif elapsed < 3600:
            time_str = self.tr("%1m ago").replace("%1", str(elapsed // 60))
        elif elapsed < 86400:
            time_str = self.tr("%1h ago").replace("%1", str(elapsed // 3600))
        else:
            time_str = self.tr("%1d ago").replace("%1", str(elapsed // 86400))

        ts = QLabel(time_str)
        ts.setObjectName("notifTimestamp")
        layout.addWidget(ts)


class NotificationPanel(QWidget):
    """Slide-out notification panel."""

    # Keep the panel bounded to the available screen edge.
    MIN_HEIGHT = 150
    MAX_HEIGHT = 500
    PANEL_WIDTH = 350
    EDGE_MARGIN = 8

    def __init__(self, parent=None):
        super().__init__(parent)
        line_height = max(14, self.fontMetrics().height())
        scaled_width = max(self.PANEL_WIDTH, int(line_height * 22))
        self.setMinimumWidth(self.PANEL_WIDTH)
        self.resize(scaled_width, self.MIN_HEIGHT)
        self.setObjectName("notificationPanel")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)

        # Header
        header = QHBoxLayout()
        title = QLabel(self.tr("Notifications"))
        title.setTextFormat(Qt.TextFormat.PlainText)
        title_font = QFont(title.font())
        title_font.setWeight(QFont.Weight.DemiBold)
        title.setFont(title_font)
        title.setObjectName("notifTitle")
        header.addWidget(title)

        self.badge = QLabel("0")
        self.badge.setObjectName("notifBadge")
        header.addWidget(self.badge)
        header.addStretch()

        mark_read_btn = QPushButton(self.tr("Mark all read"))
        mark_read_btn.setObjectName("notifMarkReadBtn")
        mark_read_btn.clicked.connect(self._mark_all_read)
        header.addWidget(mark_read_btn)

        layout.addLayout(header)

        # Scroll area for cards
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setObjectName("notifScrollArea")

        self.cards_widget = QWidget()
        self.cards_layout = QVBoxLayout(self.cards_widget)
        self.cards_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        scroll.setWidget(self.cards_widget)

        layout.addWidget(scroll)

        # Start hidden — MainWindow._toggle_notification_panel() controls visibility
        self.hide()
        self.refresh()

    def refresh(self):
        """Refresh notification cards."""
        # Clear existing cards
        while self.cards_layout.count():
            item = self.cards_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        from utils.notification_center import NotificationCenter
        nc = NotificationCenter()

        notifications = nc.get_recent(20)
        self.badge.setText(str(nc.get_unread_count()))
        self.badge.setVisible(nc.get_unread_count() > 0)

        if not notifications:
            empty = QLabel(self.tr("No notifications"))
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setObjectName("notifEmpty")
            self.cards_layout.addWidget(empty)
        else:
            for notif in notifications:
                card = NotificationCard(notif, on_dismiss=self._dismiss)
                self.cards_layout.addWidget(card)

    def _dismiss(self, notification_id: str):
        from utils.notification_center import NotificationCenter
        NotificationCenter().dismiss(notification_id)
        self.refresh()

    def _mark_all_read(self):
        from utils.notification_center import NotificationCenter
        NotificationCenter().mark_all_read()
        self.refresh()
