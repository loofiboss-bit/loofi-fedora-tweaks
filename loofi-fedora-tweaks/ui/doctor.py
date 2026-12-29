"""
Dependency Doctor — System health check dialog.
Part of v10.0 "Aurora", refactored in v38.0 "Clarity".

Checks for critical and recommended system tools, offers to install
missing dependencies via the correct package manager (dnf or rpm-ostree).

Missing packages are handed to Action Center instead of being installed from
the dialog. All user-visible strings are wrapped in self.tr().
"""

from services.system.system import cached_which

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)
from services.system import SystemManager
from ui.design import semantic_qcolor


class DependencyDoctor(QDialog):
    actionCenterRequested = pyqtSignal(str, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(self.tr("Dependency Doctor"))
        line_height = max(14, self.fontMetrics().height())
        self.setMinimumSize(400, 440)
        self.resize(max(440, int(line_height * 28)), max(500, int(line_height * 32)))

        layout = QVBoxLayout()
        self.setLayout(layout)

        # Header
        header = QLabel(self.tr("System Health Check"))
        header.setObjectName("doctorHeader")
        layout.addWidget(header)

        desc = QLabel(
            self.tr("The following tools are recommended for full functionality.")
        )
        desc.setWordWrap(True)
        layout.addWidget(desc)

        # List of Tools
        self.tool_list = QListWidget()
        self.tool_list.setAccessibleName(self.tr("Tool status list"))
        layout.addWidget(self.tool_list)

        self.tools = {
            "gamemode": self.tr("Gaming optimization daemon"),
            "mangohud": self.tr("Gaming FPS overlay"),
            "timeshift": self.tr("System backup/snapshot tool"),
            "flatpak": self.tr("Application sandboxing"),
            "git": self.tr("Version control (for updates)"),
            SystemManager.get_package_manager(): self.tr("Package manager (Critical)"),
            "pkexec": self.tr("Authorization agent (Critical)"),
        }

        self.missing_tools = []

        # Action Buttons
        btn_layout = QHBoxLayout()

        self.btn_fix = QPushButton(self.tr("Fix Missing Dependencies"))
        self.btn_fix.setObjectName("doctorFixButton")
        self.btn_fix.setAccessibleName(self.tr("Install missing tools"))
        self.btn_fix.clicked.connect(self.fix_dependencies)
        self.btn_fix.setEnabled(False)
        btn_layout.addWidget(self.btn_fix)

        self.btn_close = QPushButton(self.tr("Close"))
        self.btn_close.setAccessibleName(self.tr("Close doctor dialog"))
        self.btn_close.clicked.connect(self.close)
        btn_layout.addWidget(self.btn_close)

        layout.addLayout(btn_layout)

        # Populate tool list after action buttons are created.
        self.check_tools()

    def check_tools(self):
        self.tool_list.clear()
        self.missing_tools = []

        for tool, desc in self.tools.items():
            item = QListWidgetItem(f"{tool} - {desc}")
            path = cached_which(tool)

            if path:
                item.setIcon(QIcon.fromTheme("emblem-default"))
                item.setForeground(semantic_qcolor("success"))
                item.setData(Qt.ItemDataRole.UserRole + 90, "success")
            else:
                item.setIcon(QIcon.fromTheme("emblem-important"))
                item.setForeground(semantic_qcolor("error"))
                item.setData(Qt.ItemDataRole.UserRole + 90, "error")
                self.missing_tools.append(tool)

            self.tool_list.addItem(item)

        if self.missing_tools:
            self.btn_fix.setEnabled(True)
            self.btn_fix.setText(
                self.tr("Review {n} Missing Tools").format(n=len(self.missing_tools))
            )
        else:
            self.btn_fix.setEnabled(False)
            self.btn_fix.setText(self.tr("All Systems Go!"))

    def fix_dependencies(self):
        if not self.missing_tools:
            return

        installable = [
            tool
            for tool in self.missing_tools
            if tool not in {SystemManager.get_package_manager(), "pkexec"}
        ]
        action_id = "install-application" if installable else "legacy-ui-manual-review"
        parameters = (
            {"source": "fedora", "package_id": installable[0]}
            if installable
            else {}
        )
        self.accept()
        self.actionCenterRequested.emit(action_id, parameters)

    def on_fix_complete(self, exit_code):
        self.tool_list.setEnabled(True)
        self.check_tools()  # Re-check

        if exit_code == 0:
            QMessageBox.information(
                self,
                self.tr("Success"),
                self.tr("Dependencies installed successfully!"),
            )
        else:
            QMessageBox.warning(
                self,
                self.tr("Error"),
                self.tr(
                    "Failed to install dependencies. "
                    "Check your internet connection or try manually."
                ),
            )
