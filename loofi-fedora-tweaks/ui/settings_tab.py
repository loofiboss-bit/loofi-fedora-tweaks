"""
Settings Tab - User-facing preferences UI.
Part of v13.5 "UX Polish" update.

Five stable subroutes selected by the application section navigator:
  Appearance, Behavior, Application, Repair Loofi, and About.
"""

import platform

from core.plugins.interface import PluginInterface
from core.plugins.metadata import PluginMetadata
from core.product_catalog import plugin_metadata_for_module
from core.fedora_release_policy import FEDORA_RELEASE_POLICY
from PyQt6.QtCore import PYQT_VERSION_STR, QT_VERSION_STR, QSignalBlocker
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFormLayout,
    QFileDialog,
    QFrame,
    QGroupBox,
    QLabel,
    QMessageBox,
    QScrollArea,
    QStackedWidget,
    QTabBar,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)
from utils.settings import SettingsManager
from core.settings.execution import ExecutionSettingsStore, ExecutionSettingsFutureSchemaError
from version import __app_name__, __version__, __version_codename__

from ui.components import (
    ActionBar,
    Card,
    DangerButton,
    PageScaffold,
    SecondaryButton,
)
from ui.components.settings import SettingRow


class SettingsTab(QWidget, PluginInterface):
    """Application settings, local state repair, and build information."""

    _METADATA = plugin_metadata_for_module(__name__)
    _CLOSED_SETTING_VALUES = {
        "theme": frozenset({"dark", "light", "highcontrast"}),
        "log_level": frozenset({"DEBUG", "INFO", "WARNING", "ERROR"}),
    }

    def __init__(self):
        super().__init__()
        self._main_window = None
        self._mgr = SettingsManager.instance()
        self._ui_initialized = False
        self._setting_rows: dict[str, SettingRow] = {}
        # Guard against headless/non-Qt execution paths that import tabs without a QApplication.
        if QApplication.instance() is not None:
            self._init_ui()

    def metadata(self) -> PluginMetadata:
        return self._METADATA

    def create_widget(self) -> QWidget:
        return self

    def set_context(self, context: dict) -> None:
        self._main_window = context.get("main_window")
        if not self._ui_initialized:
            self._init_ui()
        self._update_component_status()

    # ------------------------------------------------------------------ UI --

    def _init_ui(self):
        if self._ui_initialized:
            return
        self._ui_initialized = True

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        tabs = QStackedWidget()
        tabs.setObjectName("settingsRouteStack")
        tabs.addWidget(self._scaffold_page(
            self._build_appearance_tab(),
            self.tr("Appearance"),
            self.tr("Choose the application theme. Changes are saved automatically."),
        ))
        tabs.addWidget(self._scaffold_page(
            self._build_behavior_tab(),
            self.tr("Behavior"),
            self.tr("Configure startup, notifications, confirmations, and route restoration."),
        ))
        tabs.addWidget(self._scaffold_page(
            self._build_application_tab(),
            self.tr("Advanced"),
            self.tr("Review diagnostic logging and application maintenance."),
        ))
        tabs.addWidget(self._scaffold_page(
            self._build_state_tab(),
            self.tr("Repair Loofi"),
            self.tr("Inspect local state before exporting or resetting application data."),
        ))
        tabs.addWidget(self._scaffold_page(
            self._build_about_tab(),
            self.tr("About"),
            self.tr("Review application, runtime, support, and compatibility information."),
        ))
        self.settings_tabs = tabs
        self.section_selector = QTabBar()
        self.section_selector.setObjectName("settingsSectionSelector")
        self.section_selector.setAccessibleName(self.tr("Settings section"))
        self.section_selector.setExpanding(False)
        self.section_selector.setUsesScrollButtons(True)
        self._section_routes = (
            "settings:appearance", "settings:behavior", "settings:application",
            "settings:repair", "settings:about",
        )
        for title in ("Appearance", "Behavior", "Advanced", "Repair Loofi", "About"):
            self.section_selector.addTab(self.tr(title))
        self.section_selector.currentChanged.connect(self._select_section)
        outer.addWidget(self.section_selector)
        outer.addWidget(tabs)

    @staticmethod
    def _scaffold_page(page: QWidget, accessible_name: str, description: str) -> QScrollArea:
        """Wrap one settings route in the shared bounded page scaffold."""
        page.setObjectName("settingsContent")
        scaffold = PageScaffold(accessible_name, description, fluid=True)
        scaffold.add_widget(page)
        scaffold.content_layout.addStretch()
        scroll = QScrollArea()
        scroll.setObjectName("settingsRouteScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(scaffold)
        return scroll

    def activate_route(self, route) -> bool:
        """Activate stable settings subroutes without relying on translated labels."""
        route_to_index = {
            "settings": 0,
            "settings:appearance": 0,
            "settings:behavior": 1,
            "settings:application": 2,
            "settings:repair": 3,
            "settings:about": 4,
        }
        index = route_to_index.get(str(getattr(route, "id", route)))
        if index is None:
            return False
        self.settings_tabs.setCurrentIndex(index)
        blocker = QSignalBlocker(self.section_selector)
        self.section_selector.setCurrentIndex(index)
        blocker.unblock()
        return True

    def _select_section(self, index: int) -> None:
        """Use shell navigation when available and keep standalone pages usable."""
        if not 0 <= index < len(self._section_routes):
            return
        route_id = self._section_routes[index]
        navigate = getattr(self._main_window, "switch_to_route", None)
        if callable(navigate) and not navigate(route_id):
            blocker = QSignalBlocker(self.section_selector)
            self.section_selector.setCurrentIndex(self.settings_tabs.currentIndex())
            blocker.unblock()
            return
        self.activate_route(route_id)

    # --------------------------------------------------------- Appearance --

    def _build_appearance_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        card = Card()
        card.setProperty("surfaceRole", "settings")
        card.body.setContentsMargins(16, 8, 16, 8)
        card.body.setSpacing(0)

        self.theme_combo = QComboBox()
        self.theme_combo.setAccessibleName(self.tr("Theme selector"))
        self.theme_combo.setMaximumWidth(260)
        self.theme_combo.addItems(["dark", "light", "highcontrast"])
        self.theme_combo.setCurrentText(self._mgr.get("theme"))
        self.theme_combo.currentTextChanged.connect(self._on_theme_changed)
        self._setting_rows["theme"] = SettingRow(
            self.tr("Theme"),
            self.tr("Choose dark, light, or high contrast when system theme following is off."),
            self.theme_combo,
        )
        card.add_widget(self._setting_rows["theme"])

        self.follow_system_cb = QCheckBox(self.tr("Follow system theme"))
        self.follow_system_cb.setAccessibleName(self.tr("Follow system theme"))
        self.follow_system_cb.setChecked(self._mgr.get("follow_system_theme"))
        self.follow_system_cb.toggled.connect(self._on_follow_system_toggled)
        self._setting_rows["follow_system_theme"] = SettingRow(
            self.tr("System theme"),
            self.tr("Follow the desktop light or dark mode with Loofi colors."),
            self.follow_system_cb,
        )
        card.add_widget(self._setting_rows["follow_system_theme"])
        self._sync_theme_dependency()

        from utils.i18n import I18nManager

        self.language_combo = QComboBox()
        self.language_combo.setObjectName("settingsLanguageCombo")
        self.language_combo.setAccessibleName(self.tr("Application language"))
        self.language_combo.setMaximumWidth(260)
        self.language_combo.addItem(self.tr("English"), "en")
        self.language_combo.addItem(self.tr("Svenska (Swedish)"), "sv")
        self.language_combo.addItem(self.tr("System default"), "system")
        pref_locale = I18nManager.get_preferred_locale()
        lang_idx = self.language_combo.findData(pref_locale)
        self.language_combo.setCurrentIndex(lang_idx if lang_idx >= 0 else 0)
        self.language_combo.currentIndexChanged.connect(self._on_language_changed)
        self._setting_rows["locale"] = SettingRow(
            self.tr("Language"),
            self.tr("Choose English, Swedish, or system language. Reopen Loofi to apply all translated labels."),
            self.language_combo,
        )
        card.add_widget(self._setting_rows["locale"])
        layout.addWidget(card)

        reset_appearance_btn = SecondaryButton(self.tr("Reset Appearance"))
        reset_appearance_btn.setAccessibleName(self.tr("Reset Appearance"))
        reset_appearance_btn.setToolTip(self.tr("Reset theme settings to defaults"))
        reset_appearance_btn.clicked.connect(self._reset_appearance)
        appearance_actions = ActionBar()
        appearance_actions.add_action(reset_appearance_btn)
        layout.addWidget(appearance_actions)
        layout.addStretch()

        return page

    # ----------------------------------------------------------- Behavior --

    def _build_behavior_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(8)

        self._build_execution_settings(layout)

        self.start_minimized_cb = QCheckBox(self.tr("Start minimized to tray"))
        self.start_minimized_cb.setAccessibleName(self.tr("Start minimized to tray"))
        self.start_minimized_cb.setChecked(self._mgr.get("start_minimized"))
        self.start_minimized_cb.toggled.connect(
            lambda v: self._toggle_setting("start_minimized", v)
        )
        self._setting_rows["start_minimized"] = SettingRow(
            self.tr("Startup"),
            self.tr("Open in the notification area only when your desktop provides a working system tray; otherwise show the window."),
            self.start_minimized_cb,
        )
        layout.addWidget(self._setting_rows["start_minimized"])

        self.notifications_cb = QCheckBox(self.tr("Show desktop notifications"))
        self.notifications_cb.setAccessibleName(self.tr("Show desktop notifications"))
        self.notifications_cb.setChecked(self._mgr.get("show_notifications"))
        self.notifications_cb.toggled.connect(
            lambda v: self._toggle_setting("show_notifications", v)
        )
        self._setting_rows["show_notifications"] = SettingRow(
            self.tr("Notifications"),
            self.tr("Show Loofi toast and system-tray notifications for application activity."),
            self.notifications_cb,
        )
        layout.addWidget(self._setting_rows["show_notifications"])

        self.confirm_cb = QCheckBox(self.tr("Confirm dangerous actions"))
        self.confirm_cb.setAccessibleName(self.tr("Confirm dangerous actions"))
        self.confirm_cb.setChecked(self._mgr.get("confirm_dangerous_actions"))
        self.confirm_cb.toggled.connect(
            lambda v: self._toggle_setting("confirm_dangerous_actions", v)
        )
        self._setting_rows["confirm_dangerous_actions"] = SettingRow(
            self.tr("Confirmations"),
            self.tr("Keep explicit confirmation before dangerous application actions."),
            self.confirm_cb,
        )
        layout.addWidget(self._setting_rows["confirm_dangerous_actions"])

        self.restore_tab_cb = QCheckBox(self.tr("Restore last active tab on start"))
        self.restore_tab_cb.setAccessibleName(self.tr("Restore last active tab on start"))
        self.restore_tab_cb.setChecked(self._mgr.get("restore_last_tab"))
        self.restore_tab_cb.toggled.connect(
            lambda v: self._toggle_setting("restore_last_tab", v)
        )
        self._setting_rows["restore_last_tab"] = SettingRow(
            self.tr("Route restoration"),
            self.tr("Return to the last available route after startup."),
            self.restore_tab_cb,
        )
        layout.addWidget(self._setting_rows["restore_last_tab"])

        self.advanced_tools_cb = QCheckBox(self.tr("Show advanced tools"))
        self.advanced_tools_cb.setAccessibleName(self.tr("Show advanced tools"))
        self.advanced_tools_cb.setChecked(bool(self._mgr.get("show_advanced_tools")))
        self.advanced_tools_cb.toggled.connect(self._on_advanced_tools_toggled)
        self._setting_rows["show_advanced_tools"] = SettingRow(
            self.tr("Advanced tools"),
            self.tr("Add System, Storage, Network, Security, and Logs to the sidebar."),
            self.advanced_tools_cb,
        )
        layout.addWidget(self._setting_rows["show_advanced_tools"])

        reset_behavior_btn = SecondaryButton(self.tr("Reset Behavior"))
        reset_behavior_btn.setAccessibleName(self.tr("Reset Behavior"))
        reset_behavior_btn.setToolTip(self.tr("Reset behavior settings to defaults"))
        reset_behavior_btn.clicked.connect(self._reset_behavior)
        behavior_actions = ActionBar()
        behavior_actions.add_action(reset_behavior_btn)
        layout.addWidget(behavior_actions)
        layout.addStretch()

        return page

    def _build_execution_settings(self, layout: QVBoxLayout) -> None:
        """Expose the v25 policy controls inside the existing Behavior route."""
        self.execution_settings_store = ExecutionSettingsStore()
        self.execution_settings = self.execution_settings_store.load()
        group = QGroupBox(self.tr("Safety & Execution"))
        group.setObjectName("safetyExecutionGroup")
        form = QFormLayout(group)

        self.execution_mode_combo = QComboBox()
        self.execution_mode_combo.setObjectName("executionModeCombo")
        self.execution_mode_combo.setAccessibleName(self.tr("Execution mode"))
        self.execution_mode_combo.addItem(self.tr("Direct"), "direct")
        self.execution_mode_combo.addItem(self.tr("Review first"), "review_first")
        self.execution_mode_combo.setCurrentIndex(
            0 if self.execution_settings.effective_mode == "direct" else 1
        )
        self.execution_mode_combo.currentIndexChanged.connect(self._save_execution_mode)
        form.addRow(self.tr("Execution mode:"), self.execution_mode_combo)

        self.confirm_medium_risk_cb = QCheckBox(self.tr("Confirm medium-risk actions"))
        self.confirm_medium_risk_cb.setObjectName("confirmMediumRisk")
        self.confirm_medium_risk_cb.setAccessibleName(self.tr("Confirm medium-risk actions"))
        self.confirm_medium_risk_cb.setChecked(self.execution_settings.confirm_medium_risk)
        self.confirm_medium_risk_cb.toggled.connect(
            lambda value: self._save_execution_setting("confirm_medium_risk", value)
        )
        form.addRow("", self.confirm_medium_risk_cb)

        self.show_command_preview_cb = QCheckBox(self.tr("Show command preview before running"))
        self.show_command_preview_cb.setObjectName("showCommandPreview")
        self.show_command_preview_cb.setChecked(self.execution_settings.show_command_preview)
        self.show_command_preview_cb.toggled.connect(
            lambda value: self._save_execution_setting("show_command_preview", value)
        )
        form.addRow("", self.show_command_preview_cb)

        self.auto_verify_cb = QCheckBox(self.tr("Automatically verify completed actions"))
        self.auto_verify_cb.setObjectName("automaticallyVerify")
        self.auto_verify_cb.setChecked(self.execution_settings.automatically_verify)
        self.auto_verify_cb.toggled.connect(
            lambda value: self._save_execution_setting("automatically_verify", value)
        )
        form.addRow("", self.auto_verify_cb)

        self.open_action_center_on_failure_cb = QCheckBox(
            self.tr("Open Activity when verification fails")
        )
        self.open_action_center_on_failure_cb.setObjectName("openActionCenterOnVerificationFailure")
        self.open_action_center_on_failure_cb.setChecked(
            self.execution_settings.open_action_center_on_verification_failure
        )
        self.open_action_center_on_failure_cb.toggled.connect(
            lambda value: self._save_execution_setting(
                "open_action_center_on_verification_failure", value
            )
        )
        form.addRow("", self.open_action_center_on_failure_cb)

        self.execution_settings_status = QLabel()
        self.execution_settings_status.setObjectName("executionSettingsStatus")
        self.execution_settings_status.setWordWrap(True)
        notice = self.execution_settings.migration_notice or str(
            getattr(self.execution_settings_store, "last_error", "") or ""
        )
        self.execution_settings_status.setText(
            notice or self.tr("Direct mode still uses fresh preflight, the internal orchestrator, and independent verification.")
        )
        form.addRow("", self.execution_settings_status)
        layout.addWidget(group)

    def _save_execution_mode(self, index: int) -> None:
        mode = str(self.execution_mode_combo.itemData(index) or "review_first")
        self._save_execution_setting("execution_mode", mode)

    def _save_execution_setting(self, key: str, value: object) -> None:
        try:
            self.execution_settings = self.execution_settings_store.update(**{key: value})
            self.execution_settings_status.setText(
                self.tr("Safety & Execution settings saved. Direct actions remain bounded by the verified operation controller.")
            )
        except (ExecutionSettingsFutureSchemaError, OSError, RuntimeError, TypeError, ValueError) as exc:
            self.execution_settings_status.setText(self.tr("Settings are read-only: %1").replace("%1", str(exc)))

    # --------------------------------------------------------- Application --

    def _build_application_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(12)

        mode_group = QGroupBox(self.tr("Maintenance availability"))
        mode_form = QFormLayout(mode_group)
        self._mode_desc = QLabel(
            self.tr(
                "The maintained Fedora workflows are available in this build. Everyday updates run from their owning page; sensitive changes still ask for explicit confirmation."
            )
        )
        self._mode_desc.setWordWrap(True)
        self._mode_desc.setObjectName("settingsHelpText")
        mode_form.addRow("", self._mode_desc)

        self._component_status = QLabel()
        self._component_status.setWordWrap(True)
        self._component_status.setObjectName("settingsHelpText")
        mode_form.addRow(self.tr("Components:"), self._component_status)
        self._update_component_status()
        layout.addWidget(mode_group)

        # Log level
        log_group = QGroupBox(self.tr("Logging"))
        log_form = QFormLayout(log_group)
        self.log_combo = QComboBox()
        self.log_combo.setAccessibleName(self.tr("Log level selector"))
        self.log_combo.addItems(["DEBUG", "INFO", "WARNING", "ERROR"])
        self.log_combo.setCurrentText(self._mgr.get("log_level"))
        self.log_combo.currentTextChanged.connect(self._on_log_level_changed)
        self._setting_rows["log_level"] = SettingRow(
            self.tr("Log level"),
            self.tr("Choose how much diagnostic detail Loofi records locally."),
            self.log_combo,
        )
        log_form.addRow(self._setting_rows["log_level"])
        layout.addWidget(log_group)

        # Update checking
        self.updates_cb = QCheckBox(self.tr("Check for updates on start"))
        self.updates_cb.setAccessibleName(self.tr("Check for updates on start"))
        self.updates_cb.setChecked(self._mgr.get("check_updates_on_start"))
        self.updates_cb.toggled.connect(
            lambda v: self._toggle_setting("check_updates_on_start", v)
        )
        self._setting_rows["check_updates_on_start"] = SettingRow(
            self.tr("Update checks"),
            self.tr("Check once for a newer Loofi release after startup. This is off by default; nothing is downloaded or installed."),
            self.updates_cb,
        )
        layout.addWidget(self._setting_rows["check_updates_on_start"])

        # Reset
        reset_group = QGroupBox(self.tr("Reset"))
        reset_layout = QVBoxLayout(reset_group)
        reset_btn = DangerButton(self.tr("Reset All Settings to Defaults"))
        reset_btn.setAccessibleName(self.tr("Reset All Settings to Defaults"))
        reset_btn.clicked.connect(self._on_reset)
        reset_actions = ActionBar()
        reset_actions.add_action(reset_btn, primary=True)
        reset_layout.addWidget(reset_actions)
        layout.addWidget(reset_group)

        layout.addStretch()
        return page

    def _build_state_tab(self) -> QWidget:
        """Repair Loofi presentation over the unchanged v14 state services."""
        page = QWidget()
        layout = QVBoxLayout(page)
        intro = QLabel(self.tr(
            "Repair Loofi checks local files, schemas, locks, permissions, and collector freshness. "
            "The check is read-only. This page repairs and archives Loofi application state only; "
            "it does not create system recovery points, personal-file backups, rollback deployments, "
            "or support bundles. State backups exclude credentials, raw logs, plugin code, and caches."
        ))
        intro.setWordWrap(True)
        layout.addWidget(intro)
        self.state_status = QTextEdit()
        self.state_status.setReadOnly(True)
        self.state_status.setAccessibleName(self.tr("Repair Loofi results"))
        self.state_status.setPlainText(self.tr("Select Inspect Loofi State to run the read-only check."))
        layout.addWidget(self.state_status)
        doctor_button = SecondaryButton(self.tr("Inspect Loofi State"))
        doctor_button.clicked.connect(self._run_state_doctor)
        backup_button = SecondaryButton(self.tr("Create Privacy-Safe Backup…"))
        backup_button.clicked.connect(self._create_state_backup)
        restore_button = SecondaryButton(self.tr("Preview State Restore…"))
        restore_button.clicked.connect(self._preview_state_restore)
        state_actions = ActionBar()
        state_actions.add_action(doctor_button)
        state_actions.add_action(backup_button)
        state_actions.add_action(restore_button)
        layout.addWidget(state_actions)
        layout.addStretch()
        return page

    def _build_about_tab(self) -> QWidget:
        """Build static version, runtime, and support information."""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(12)

        form = QFormLayout()
        form.addRow(self.tr("Application:"), QLabel(__app_name__))
        form.addRow(self.tr("Version:"), QLabel(__version__))
        form.addRow(self.tr("Build identity:"), QLabel(__version_codename__))
        form.addRow(self.tr("Python:"), QLabel(platform.python_version()))
        form.addRow(self.tr("Qt:"), QLabel(QT_VERSION_STR))
        form.addRow(self.tr("PyQt:"), QLabel(PYQT_VERSION_STR))
        layout.addLayout(form)

        support = QLabel(
            self.tr("Fedora %s is the supported target. Fedora %s remains preview/advisory and capability-aware.")
            % (FEDORA_RELEASE_POLICY.stable_release, FEDORA_RELEASE_POLICY.preview_release)
        )
        support.setObjectName("settingsHelpText")
        support.setWordWrap(True)
        layout.addWidget(support)

        links = QLabel(
            '<a href="https://github.com/loofiboss-bit/loofi-fedora-tweaks/wiki">Documentation</a>'
            ' · <a href="https://github.com/loofiboss-bit/loofi-fedora-tweaks/issues">Support and issues</a>'
        )
        links.setAccessibleName(self.tr("Documentation and support links"))
        links.setOpenExternalLinks(True)
        layout.addWidget(links)
        layout.addStretch()
        return page

    def _run_state_doctor(self):
        from core.state import StateDoctor

        result = StateDoctor().run()
        lines = [self.tr("Overall status: %s") % result["status"], self.tr("Registered domains: %d") % len(result["domains"])]
        for finding in result["findings"]:
            lines.append(f"[{finding['severity'].upper()}] {finding['domain']}: {finding['summary']}\n  {finding['next_step']}")
        if not result["findings"]:
            lines.append(self.tr("No state integrity problems found."))
        self.state_status.setPlainText("\n".join(lines))

    def _create_state_backup(self):
        from pathlib import Path
        from core.state import StateArchiveService

        destination, _ = QFileDialog.getSaveFileName(self, self.tr("Create State Backup"), "loofi-state.zip", self.tr("ZIP archive (*.zip)"))
        if not destination:
            return
        manifest = StateArchiveService().backup(Path(destination))
        self.state_status.setPlainText(self.tr("Backup created: %s\nIncluded domains: %d") % (destination, len(manifest["entries"])))

    def _preview_state_restore(self, archive_path: str = ""):
        from pathlib import Path
        from core.state import StateArchiveService

        source = archive_path
        if not source:
            source, _ = QFileDialog.getOpenFileName(self, self.tr("Preview State Restore"), "", self.tr("ZIP archive (*.zip)"))
        if not source:
            return
        plan = StateArchiveService().plan_restore(Path(source))
        lines = [self.tr("Restore preview — no state has changed."), self.tr("Plan ID: %s") % plan["plan_id"]]
        lines.extend(f"{action['status'].upper()}: {action['domain']} → {action['target']}" for action in plan["actions"])
        self.state_status.setPlainText("\n".join(lines))

    def _show_collector_status(self):
        from core.observability import ObservabilityService

        status = ObservabilityService().status(source="gui")
        self.state_status.setPlainText(self.tr(
            "Collector status\nOwner: %s\nSnapshots: %d\nFreshness: %s\nRecovery: %s"
        ) % (status.collector_owner, status.snapshot_count, status.freshness_seconds, status.recovery_status))

    # ------------------------------------------------------------ Slots --

    def _update_component_status(self) -> None:
        """Explain logical component availability without installing anything."""
        label = getattr(self, "_component_status", None)
        if label is None:
            return
        text = self.tr(
            "The Fedora Maintenance Core is built in. Optional desktop tools are opened through the native desktop settings when available."
        )
        label.setText(text)

    def _on_language_changed(self, index: int) -> None:
        from PyQt6.QtWidgets import QApplication
        from utils.i18n import I18nManager

        code = str(self.language_combo.itemData(index) or "en")
        I18nManager.save_preferred_locale(code)
        app = QApplication.instance()
        if app is not None:
            I18nManager.set_locale(app, code)

    def _on_theme_changed(self, theme_name: str):
        if not self._save_setting("theme", theme_name):
            return
        if (
            not self._mgr.get("follow_system_theme")
            and self._main_window
            and hasattr(self._main_window, "load_theme")
        ):
            self._main_window.load_theme(theme_name)

    def _on_follow_system_toggled(self, checked: bool):
        saved = self._save_setting("follow_system_theme", checked)
        if not saved:
            return
        self._sync_theme_dependency()
        if self._main_window and hasattr(self._main_window, "load_theme"):
            self._main_window.load_theme("system" if checked else self.theme_combo.currentText())

    def _toggle_setting(self, key: str, value: bool):
        self._save_setting(key, value)

    def _on_advanced_tools_toggled(self, checked: bool) -> None:
        """Persist the switch and update the sidebar immediately."""
        if not self._save_setting("show_advanced_tools", bool(checked)):
            return
        apply = getattr(self._main_window, "apply_advanced_tools", None)
        if callable(apply):
            apply(bool(checked))

    def _on_log_level_changed(self, level: str):
        self._save_setting("log_level", level)

    def _save_setting(self, key: str, value) -> bool:
        """Persist one row and keep success or failure visible next to it."""
        row = self._setting_rows.get(key)
        allowed = self._CLOSED_SETTING_VALUES.get(key)
        if allowed is not None and value not in allowed:
            if row is not None:
                row.set_feedback(
                    self.tr("Choose one of the available values before saving."),
                    kind="error",
                )
            return False
        previous = self._mgr.get(key)
        try:
            self._mgr.set(key, value)
            saved = bool(self._mgr.save())
        except (KeyError, OSError, RuntimeError, TypeError, ValueError):
            saved = False
        if not saved:
            try:
                self._mgr.set(key, previous)
            except (KeyError, RuntimeError, TypeError, ValueError):
                pass
            self._restore_setting_control(key, previous)
        elif key == "log_level":
            from utils.log import configure_log_level

            configure_log_level(str(value))
        if row is not None:
            if saved:
                immediate = key in {"log_level", "show_notifications", "show_advanced_tools"}
                row.set_feedback(
                    self.tr("Saved and applied now.") if immediate else self.tr("Saved for the next session."),
                    kind="saved",
                )
            else:
                row.set_feedback(
                    self.tr("The change could not be written. Check the configuration directory and try again."),
                    kind="error",
                )
        return saved

    def _restore_setting_control(self, key: str, value) -> None:
        """Restore the visible control after persistence rejects a setting."""
        controls = {
            "theme": ("theme_combo", "currentText"),
            "follow_system_theme": ("follow_system_cb", "checked"),
            "start_minimized": ("start_minimized_cb", "checked"),
            "show_notifications": ("notifications_cb", "checked"),
            "confirm_dangerous_actions": ("confirm_cb", "checked"),
            "restore_last_tab": ("restore_tab_cb", "checked"),
            "log_level": ("log_combo", "currentText"),
            "check_updates_on_start": ("updates_cb", "checked"),
            "show_advanced_tools": ("advanced_tools_cb", "checked"),
        }
        item = controls.get(key)
        control = getattr(self, item[0], None) if item else None
        setter = getattr(control, f"set{item[1][0].upper()}{item[1][1:]}", None) if item else None
        if not callable(setter):
            return
        blocker = QSignalBlocker(control)
        setter(value)
        del blocker

    def _sync_theme_dependency(self) -> None:
        row = self._setting_rows.get("theme")
        if row is None:
            return
        row.set_dependency(
            self.tr("Turn off Follow system theme to choose a theme here."),
            blocked=bool(self.follow_system_cb.isChecked()),
        )

    def _set_persistence_feedback(
        self,
        keys: tuple[str, ...],
        *,
        saved: bool,
        success_message: str,
    ) -> None:
        """Apply one reset result consistently to every affected setting row."""
        for key in keys:
            row = self._setting_rows.get(key)
            if row is None:
                continue
            if saved:
                row.set_feedback(success_message, kind="saved")
            else:
                row.set_feedback(
                    self.tr("The change could not be written. Check the configuration directory and try again."),
                    kind="error",
                )

    def _on_reset(self):
        reply = QMessageBox.question(
            self,
            self.tr("Reset Settings"),
            self.tr(
                "This will restore all settings to their default values. Continue?"
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        reset_saved = bool(self._mgr.reset())

        # Refresh widgets to reflect defaults
        self.theme_combo.setCurrentText(self._mgr.get("theme"))
        self.follow_system_cb.setChecked(self._mgr.get("follow_system_theme"))
        self.start_minimized_cb.setChecked(self._mgr.get("start_minimized"))
        self.notifications_cb.setChecked(self._mgr.get("show_notifications"))
        self.confirm_cb.setChecked(self._mgr.get("confirm_dangerous_actions"))
        self.restore_tab_cb.setChecked(self._mgr.get("restore_last_tab"))
        self.log_combo.setCurrentText(self._mgr.get("log_level"))
        self.updates_cb.setChecked(self._mgr.get("check_updates_on_start"))
        self._sync_mode_controls()
        self._set_persistence_feedback(
            tuple(self._setting_rows),
            saved=reset_saved,
            success_message=self.tr("All settings were reset to defaults."),
        )
        self._sync_theme_dependency()

        if reset_saved:
            from utils.log import configure_log_level

            configure_log_level(str(self._mgr.get("log_level", "INFO")))

        if reset_saved and self._main_window and hasattr(self._main_window, "load_theme"):
            selected = "system" if self._mgr.get("follow_system_theme") else self._mgr.get("theme")
            self._main_window.load_theme(selected)

    # Group-level reset helpers

    def _reset_appearance(self):
        """Reset appearance settings to defaults."""
        reset_saved = bool(
            self._mgr.reset_group(["theme", "follow_system_theme"])
        )
        self.theme_combo.setCurrentText(self._mgr.get("theme"))
        self.follow_system_cb.setChecked(self._mgr.get("follow_system_theme"))
        self._set_persistence_feedback(
            ("theme", "follow_system_theme"),
            saved=reset_saved,
            success_message=self.tr("Appearance settings were reset to defaults."),
        )
        self._sync_theme_dependency()
        if reset_saved and self._main_window and hasattr(self._main_window, "load_theme"):
            selected = "system" if self._mgr.get("follow_system_theme") else self._mgr.get("theme")
            self._main_window.load_theme(selected)

    def _reset_behavior(self):
        """Reset behavior settings to defaults."""
        keys = (
            "start_minimized",
            "show_notifications",
            "confirm_dangerous_actions",
            "restore_last_tab",
            "show_advanced_tools",
        )
        reset_saved = bool(
            self._mgr.reset_group([*keys, "last_tab_index"])
        )
        self.start_minimized_cb.setChecked(self._mgr.get("start_minimized"))
        self.notifications_cb.setChecked(self._mgr.get("show_notifications"))
        self.confirm_cb.setChecked(self._mgr.get("confirm_dangerous_actions"))
        self.restore_tab_cb.setChecked(self._mgr.get("restore_last_tab"))
        self.advanced_tools_cb.setChecked(bool(self._mgr.get("show_advanced_tools")))
        self._set_persistence_feedback(
            keys,
            saved=reset_saved,
            success_message=self.tr("Behavior settings were reset to defaults."),
        )

    def _sync_mode_controls(self) -> None:
        """Refresh the local application maintenance description after reset."""
        self._mode_desc.setText(
            self.tr(
                "Core tools are always available. Direct actions still use fresh preflight, internal operation authority, and independent verification."
            )
        )
