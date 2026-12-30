"""Direct, state-backed Fedora tweak controls for the utility shell."""

from __future__ import annotations

from typing import Any

from core.tasks.tweaks import BY_ID, TweakState, default_for, visible_tweaks
from core.tweak_commands import values_equal
from PyQt6.QtCore import QEvent, QTimer, Qt, pyqtSignal
from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import QButtonGroup, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMenu, QPushButton, QStackedWidget, QToolButton, QVBoxLayout, QWidget, QWidgetAction

from ui.components import Card, PageScaffold
from ui.components.settings import SettingRow
from ui.components.tweak_controls import TweakControl
from utils.settings import SettingsManager
from ui.icon_pack import get_qicon
from ui.design import semantic_color


from core.plugins.interface import PluginInterface


class TweaksPage(QWidget, PluginInterface):
    """Render inspected values; request changes without owning execution."""

    saveProfileRequested = pyqtSignal()
    loadProfileRequested = pyqtSignal()
    choosePresetRequested = pyqtSignal()
    profileActionRequested = pyqtSignal(str, object)
    profileSaveCopyRequested = pyqtSignal(object, bool, bool, bool)
    refreshRequested = pyqtSignal()
    continueSnapshotRequested = pyqtSignal()
    inspectRequested = pyqtSignal(str)
    changeRequested = pyqtSignal(str, str)
    restoreRequested = pyqtSignal(str, str)
    cancelSnapshotRequested = pyqtSignal()
    activityRequested = pyqtSignal(str)
    snapshotProgress = pyqtSignal(int, int)
    cursor_settings_requested = pyqtSignal()
    stopped = pyqtSignal()

    def __init__(self, profile: object = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.profile = profile
        self._shown_once = False
        self._busy = False
        self._rows: dict[str, tuple[SettingRow, TweakControl]] = {}
        self._states: dict[str, TweakState] = {}
        self.cursor_settings_buttons: dict[str, QPushButton] = {}
        self.cursor_settings_status: dict[str, QLabel] = {}
        self._cursor_settings_available = False
        self._cursor_manual_handoff = (
            getattr(getattr(profile, "desktop", None), "value", "") == "kde"
            and getattr(getattr(profile, "session_type", None), "value", "") == "x11"
        )
        self._groups: dict[str, Card] = {}
        self.native_cards: dict[str, Any] = {}
        self._native_group: Card | None = None
        self._group_rows: dict[str, list[SettingRow]] = {}
        self._last_changes: dict[str, tuple[str, bool, str, bool]] = {}
        self._restore_buttons: dict[str, QPushButton] = {}
        self._restore_notices: dict[str, QLabel] = {}
        self._reset_buttons: dict[str, QPushButton] = {}
        self._changed: set[str] = set()
        self._unavailable: set[str] = set()
        self._tweaks = {tweak.id: tweak for tweak in visible_tweaks(profile)}
        self._state_choices = {key: tweak.choices for key, tweak in self._tweaks.items()}
        self._settings = SettingsManager.instance()
        self._favorites = set(self._settings.get("favorite_tweaks", []))
        self._favorite_buttons: dict[str, QToolButton] = {}
        self._pending: dict[str, str] = {}
        self._activation_messages: dict[str, str] = {}
        self._reading = False
        self.setObjectName("tweaksPage")
        self.setAccessibleName(self.tr("Fedora tweaks"))
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        subview_bar = QFrame(self)
        subview_bar.setObjectName("tweaksSubviewBar")
        subview_row = QHBoxLayout(subview_bar)
        subview_row.setContentsMargins(24, 0, 24, 0)
        subview_row.setSpacing(4)
        self._subview_group = QButtonGroup(self)
        self._subview_group.setExclusive(True)
        self._subview_buttons: dict[str, QPushButton] = {}
        for key, label in (("settings", "Settings"), ("profiles", "Profiles")):
            button = QPushButton(self.tr(label))
            button.setObjectName(f"tweaksSubview_{key}")
            button.setCheckable(True)
            button.setAccessibleName(self.tr("Show tweak %1").replace("%1", self.tr(label)))
            self._subview_group.addButton(button)
            self._subview_buttons[key] = button
            button.clicked.connect(lambda _checked=False, selected=key: self.set_subview(selected))
            subview_row.addWidget(button)
        subview_row.addStretch()
        root.addWidget(subview_bar)
        self.scaffold = PageScaffold(
            self.tr("Tweaks"),
            self.tr("Change one supported setting at a time and see its verified value."),
            fluid=True,
        )
        root.addWidget(self.scaffold)
        self._active_subview = "settings"
        self._profile_editor_open = False
        self._profile_focus_pending = False
        self._profile_entries: tuple[Any, ...] = ()

        intro = Card()
        intro.setObjectName("tweaksFilters")
        intro.setProperty("surfaceRole", "toolbar")
        intro.body.setContentsMargins(0, 0, 0, 4)
        intro.body.setSpacing(4)
        self.scaffold.add_widget(intro)
        search_row = QGridLayout()
        self._toolbar_layout = search_row
        search_row.setContentsMargins(0, 0, 0, 0)
        search_row.setHorizontalSpacing(6)
        search_row.setVerticalSpacing(6)
        self.search_input = QLineEdit()
        self.search_input.setObjectName("tweaksSearch")
        self.search_input.setPlaceholderText(self.tr("Search settings…"))
        self.search_input.setAccessibleName(self.tr("Search tweaks"))
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self._filter_rows)
        search_row.addWidget(self.search_input, 0, 0)

        self.refresh_button = QPushButton(self.tr("Refresh"))
        self.refresh_button.setObjectName("tweaksRefresh")
        self.refresh_button.clicked.connect(self.refreshRequested.emit)
        search_row.addWidget(self.refresh_button, 0, 1)

        self.continue_snapshot_button = QPushButton(self.tr("Check remaining settings"))
        self.continue_snapshot_button.setObjectName("tweaksContinueCheck")
        self.continue_snapshot_button.setAccessibleName(self.tr("Check settings whose current values are still unknown"))
        self.continue_snapshot_button.clicked.connect(self.continueSnapshotRequested.emit)
        self.continue_snapshot_button.hide()

        self.cancel_snapshot_button = QPushButton(self.tr("Cancel check"))
        self.cancel_snapshot_button.setObjectName("tweaksCancelCheck")
        self.cancel_snapshot_button.setAccessibleName(self.tr("Cancel reading current settings"))
        self.cancel_snapshot_button.clicked.connect(self.cancelSnapshotRequested.emit)
        self.cancel_snapshot_button.hide()
        search_row.addWidget(self.cancel_snapshot_button, 0, 2)
        search_row.setColumnStretch(0, 1)

        intro.add_widget(self._wrap(search_row))
        filters = QGridLayout()
        filters.setContentsMargins(0, 2, 0, 2)
        filters.setHorizontalSpacing(6)
        filters.setVerticalSpacing(6)
        self._filter_layout = filters
        self.category_filter = QComboBox()
        self.category_filter.setAccessibleName(self.tr("Setting category"))
        self.category_filter.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.category_filter.addItem(self.tr("All categories"), "")
        for name in dict.fromkeys(tweak.group for tweak in self._tweaks.values()):
            self.category_filter.addItem(self.tr(name), name)
        self.category_filter.currentIndexChanged.connect(lambda _index: self._filter_rows(self.search_input.text()))
        self.category_filter.setMinimumWidth(max(self.category_filter.fontMetrics().horizontalAdvance(self.category_filter.itemText(i)) for i in range(self.category_filter.count())) + 56)
        filters.addWidget(self.category_filter, 0, 0)
        self._view_group = QButtonGroup(self)
        self._view_buttons: dict[str, QPushButton] = {}
        for name, label in (("all", "All"), ("favorites", "Favorites"), ("changed", "Changed"), ("unavailable", "Unavailable")):
            button = QPushButton(self.tr(label))
            button.setCheckable(True)
            button.setObjectName("tweaksView")
            button.setAccessibleName(self.tr("Show %1 settings").replace("%1", self.tr(label)))
            if name == "changed":
                button.setToolTip(self.tr("Shows settings that differ from Loofi's standard value."))
                button.setAccessibleDescription(self.tr("Shows settings that differ from Loofi's standard value."))
            self._view_group.addButton(button)
            self._view_buttons[name] = button
            button.toggled.connect(lambda _checked: self._filter_rows(self.search_input.text()))
            filters.addWidget(button, 0, len(self._view_buttons))
        self._view_buttons["all"].setChecked(True)
        self.changed_only = self._view_buttons["changed"]
        filters.setColumnStretch(5, 1)
        intro.add_widget(self._wrap(filters))

        status_row = QHBoxLayout()
        status_row.setContentsMargins(0, 2, 0, 0)
        status_row.setSpacing(12)
        status_copy = QVBoxLayout()
        status_copy.setContentsMargins(0, 0, 0, 0)
        status_copy.setSpacing(2)
        self.results_label = QLabel()
        self.results_label.setObjectName("tweaksResults")
        self.results_label.setWordWrap(True)
        status_copy.addWidget(self.results_label)

        self.status_label = QLabel(self.tr("Reading current settings…"))
        self.status_label.setObjectName("tweaksStatus")
        self.status_label.setWordWrap(True)
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        status_copy.addWidget(self.status_label)
        status_row.addLayout(status_copy, 1)
        status_row.addWidget(self.continue_snapshot_button, 0, Qt.AlignmentFlag.AlignVCenter)
        intro.add_widget(self._wrap(status_row))

        self.empty_state = Card(self.tr("No settings found"), self.tr("Try another search or clear your filters."))
        self.empty_state.setObjectName("tweaksEmpty")
        self.clear_filters_button = QPushButton(self.tr("Clear filters"))
        self.clear_filters_button.clicked.connect(self.clear_filters)
        self.empty_state.add_widget(self.clear_filters_button)
        self.empty_state.hide()
        self.scaffold.add_widget(self.empty_state)
        self.profile_result_card = Card(self.tr("Profile results"))
        self.profile_result_card.setObjectName("tweakProfileResults")
        self.profile_result_label = QLabel()
        self.profile_result_label.setWordWrap(True)
        self.profile_result_label.setTextFormat(Qt.TextFormat.PlainText)
        self.profile_result_card.add_widget(self.profile_result_label)
        self.profile_activity_links = QVBoxLayout()
        self.profile_activity_links.setContentsMargins(0, 0, 0, 0)
        self.profile_result_card.body.addLayout(self.profile_activity_links)
        self.profile_result_card.hide()
        self.scaffold.add_widget(self.profile_result_card)
        self._settings_view_widgets: list[QWidget] = [intro, self.empty_state]
        self.snapshotProgress.connect(self.set_snapshot_progress)

        for tweak in visible_tweaks(profile):
            group = self._groups.get(tweak.group)
            if group is None:
                group = Card(self.tr(tweak.group))
                group.setObjectName(f"tweaksGroup{tweak.group}")
                group.setProperty("surfaceRole", "settings")
                group.body.setContentsMargins(14, 6, 14, 6)
                group.body.setSpacing(0)
                self._groups[tweak.group] = group
                self._group_rows[tweak.group] = []
                self.scaffold.add_widget(group)
                self._settings_view_widgets.append(group)
            control = TweakControl(getattr(tweak, "control_kind", "auto"))
            control.setObjectName(f"tweakControl_{tweak.id}")
            control.setAccessibleName(self.tr(tweak.title))
            control.setEnabled(False)
            row = SettingRow(self.tr(tweak.title), self.tr(tweak.description), control)
            row.setObjectName(f"tweakRow_{tweak.id}")
            scope = self.tr("Review required · This computer") if tweak.system_wide else self.tr("Applies immediately · This user")
            row.description_label.setText(f"{tweak.description} · {scope}")
            row.description_label.setAccessibleName(self.tr("Description and change scope for %1").replace("%1", self.tr(tweak.title)))
            row.setAccessibleDescription(f"{tweak.description} · {scope}")
            group.add_widget(row)
            self._rows[tweak.id] = (row, control)
            self._group_rows[tweak.group].append(row)
            restore = QPushButton(self.tr("Restore previous value"))
            restore.setObjectName(f"tweakRestore_{tweak.id}")
            restore.setAccessibleName(self.tr("Restore previous value for %1").replace("%1", self.tr(tweak.title)))
            restore.setEnabled(False)
            restore.hide()
            restore.clicked.connect(lambda _checked=False, item=tweak.id: self._restore_selected(item))
            actions = QHBoxLayout()
            actions.setContentsMargins(0, 0, 0, 0)
            favorite = QToolButton()
            favorite.setObjectName("tweakFavorite")
            favorite.setIcon(get_qicon("favorite", size=20, tint=semantic_color("text_muted")))
            favorite.setCheckable(True)
            favorite.setChecked(tweak.id in self._favorites)
            favorite.toggled.connect(lambda _checked: self._refresh_favorite_icons())
            favorite.setAccessibleName(self.tr("Favorite %1").replace("%1", self.tr(tweak.title)))
            favorite.setToolTip(self.tr("Remove from favorites") if tweak.id in self._favorites else self.tr("Add to favorites"))
            favorite.clicked.connect(lambda checked, item=tweak.id: self._save_favorite(item, checked))
            self._favorite_buttons[tweak.id] = favorite
            actions.addWidget(favorite)
            actions.addWidget(restore)
            menu_button = QToolButton()
            menu_button.setText("⋯")
            menu_button.setObjectName("tweakRowActions")
            menu_button.setAccessibleName(self.tr("Actions for %1").replace("%1", self.tr(tweak.title)))
            menu_button.setToolTip(self.tr("Loofi standard value and technical details"))
            menu_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
            menu = QMenu(menu_button)
            menu_button.setMenu(menu)
            actions.addWidget(menu_button)
            row.control_layout.addLayout(actions)
            inspect_action = QAction(self.tr("Check current value"), menu)
            inspect_action.triggered.connect(lambda _checked=False, item=tweak.id: self.inspectRequested.emit(item))
            menu.addAction(inspect_action)
            history = menu.addAction(self.tr("View previous change in Activity"))
            if history is not None:
                history.triggered.connect(lambda _checked=False, button=restore:
                                          self.activityRequested.emit(str(button.property("sourceRunId") or "")))
                menu.aboutToShow.connect(lambda action=history, button=restore:
                                         action.setVisible(bool(button.property("sourceRunId"))))
            menu.addSeparator()
            self._restore_buttons[tweak.id] = restore
            reset = QPushButton(self.tr("Use Loofi standard value"))
            reset.setObjectName(f"tweakReset_{tweak.id}")
            reset.setAccessibleName(self.tr("Set %1 to Loofi's standard value").replace("%1", self.tr(tweak.title)))
            reset.setProperty("defaultValue", default_for(tweak))
            reset.setEnabled(False)
            reset.hide()
            reset.clicked.connect(lambda _checked=False, item=tweak.id: self._reset_selected(item))
            reset_action = QWidgetAction(menu)
            reset_action.setDefaultWidget(reset)
            menu.addAction(reset_action)
            details_action = QWidgetAction(menu)
            details = QLabel(self.tr("Setting ID: %1\nLoofi standard: %2\nScope: %3").replace("%1", tweak.id).replace("%2", self._label_for(tweak.id, default_for(tweak))).replace("%3", self.tr("System") if tweak.system_wide else self.tr("Current user")))
            if tweak.effect_hint:
                details.setText(details.text() + "\n" + self.tr(tweak.effect_hint))
            details.setWordWrap(True)
            details.setMargin(12)
            details_action.setDefaultWidget(details)
            menu.addAction(details_action)
            self._reset_buttons[tweak.id] = reset
            notice = QLabel()
            notice.setWordWrap(True)
            notice.hide()
            row_layout = row.layout()
            assert row_layout is not None
            row_layout.addWidget(notice)
            if tweak.id in {"kde-cursor-theme", "kde-cursor-size"} and self._cursor_manual_handoff:
                handoff_status = QLabel(self.tr("Checking availability of KDE Cursor Settings…"))
                handoff_status.setObjectName(f"cursorSettingsStatus_{tweak.id}")
                handoff_status.setWordWrap(True)
                handoff_button = QPushButton(self.tr("Open KDE Cursor Settings"))
                handoff_button.setObjectName(f"cursorSettingsButton_{tweak.id}")
                handoff_button.setAccessibleDescription(self.tr("Change cursor settings manually in KDE on X11."))
                handoff_button.setEnabled(False)
                handoff_button.clicked.connect(self.cursor_settings_requested.emit)
                row_layout.addWidget(handoff_status)
                row_layout.addWidget(handoff_button)
                self.cursor_settings_status[tweak.id] = handoff_status
                self.cursor_settings_buttons[tweak.id] = handoff_button
            self._restore_notices[tweak.id] = notice
            control.activated.connect(lambda _index, item=tweak.id: self._selected(item))
        if not self._rows:
            self.status_label.setText(self.tr("Tweak controls are unavailable until a supported Fedora desktop is detected."))
        if getattr(getattr(profile, "desktop", None), "value", "") == "kde":
            from core.catalog_models import NativeHandoffId
            from ui.components.layout import AdaptiveGrid
            from ui.native_handoff_card import ManagedNativeHandoffCard

            self._native_group = Card(self.tr("More KDE settings"), self.tr("Open the native settings for desktop features managed by KDE."))
            native_grid = AdaptiveGrid(min_column_width=320, column_breakpoints=((0, 1), (720, 2)))
            for key, handoff, title, description, button_label in (
                ("autostart", NativeHandoffId.AUTOSTART_SETTINGS, "Autostart applications", "Manage applications started when you log in.", "Open autostart settings"),
                ("icons", NativeHandoffId.ICON_SETTINGS, "Icon theme", "Choose an installed icon theme in KDE System Settings.", "Open icon settings"),
            ):
                card = ManagedNativeHandoffCard(handoff, title=self.tr(title), description=self.tr(description), button_text=self.tr(button_label), parent=self)
                card.stopped.connect(self._notify_native_stopped)
                self.native_cards[key] = card
                native_grid.add_card(card)
            self._native_group.add_widget(native_grid)
            self.scaffold.add_widget(self._native_group)
            self._settings_view_widgets.append(self._native_group)
        from ui.tweak_profile_views import ProfileLibraryView

        self.profile_status = QLabel()
        self.profile_status.setWordWrap(True)
        self.profile_status.setTextFormat(Qt.TextFormat.PlainText)
        self.profile_status.hide()
        self.scaffold.add_widget(self.profile_status)
        self.profile_cancel_button = QPushButton(self.tr("Cancel remaining changes"))
        self.profile_cancel_button.clicked.connect(self.cancelSnapshotRequested.emit)
        self.profile_cancel_button.hide()
        self.scaffold.add_widget(self.profile_cancel_button)
        self.profile_views = QStackedWidget()
        self.profile_views.setObjectName("tweakProfileViews")
        self.profile_library_view = ProfileLibraryView(self.profile_views)
        self.profile_library_view.actionRequested.connect(self.profileActionRequested.emit)
        self.profile_library_view.saveCurrentRequested.connect(self.saveProfileRequested.emit)
        self.profile_library_view.loadRequested.connect(self.loadProfileRequested.emit)
        self.profile_views.addWidget(self.profile_library_view)
        self.profile_editor_view: Any | None = None
        self.profile_views.hide()
        self.scaffold.add_widget(self.profile_views)
        self.scaffold.content_layout.addStretch()
        self._filter_rows("")
        self._refresh_favorite_icons()
        self._subview_buttons["settings"].setChecked(True)

    @property
    def busy(self) -> bool:
        return any(card.busy for card in self.native_cards.values())

    def request_stop(self) -> None:
        for card in self.native_cards.values():
            card.request_stop()

    def cleanup(self, timeout_ms: int = 1000) -> bool:
        results = [card.cleanup(timeout_ms) for card in self.native_cards.values()]
        return all(results)

    def _notify_native_stopped(self) -> None:
        if not self.busy:
            self.stopped.emit()

    @staticmethod
    def _wrap(layout: QHBoxLayout | QGridLayout | QVBoxLayout) -> QWidget:
        widget = QWidget()
        widget.setLayout(layout)
        return widget

    def showEvent(self, event: Any) -> None:
        super().showEvent(event)
        if self._rows and not self._shown_once:
            QTimer.singleShot(0, self._load_initial_settings)

    def _load_initial_settings(self) -> None:
        # Navigation can open a profile between showEvent and this timer.
        if self._shown_once or self._busy or self._active_subview != "settings" or not self.isVisible():
            return
        self._shown_once = True
        self.refreshRequested.emit()

    def _label_for(self, tweak_id: str, value: str) -> str:
        return next((self.tr(label) for key, label in self._state_choices[tweak_id] if values_equal(tweak_id, key, value)), value)

    def _save_favorite(self, tweak_id: str, checked: bool) -> None:
        previous = list(self._settings.get("favorite_tweaks", []))
        updated = [item for item in previous if item != tweak_id]
        if checked:
            updated.append(tweak_id)
        self._settings.set("favorite_tweaks", updated)
        if self._settings.save():
            self._favorites = set(updated)
        else:
            self._settings.set("favorite_tweaks", previous)
            self._favorite_buttons[tweak_id].setChecked(tweak_id in self._favorites)
            self.status_label.setText(self.tr("Could not save favorites. Your previous favorites were kept."))
        favorite = self._favorite_buttons[tweak_id]
        favorite.setToolTip(self.tr("Remove from favorites") if favorite.isChecked() else self.tr("Add to favorites"))
        self._filter_rows(self.search_input.text())

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "_toolbar_layout"):
            toolbar_controls = (self.refresh_button, self.cancel_snapshot_button)
            needed = self.search_input.minimumSizeHint().width() + sum(button.sizeHint().width() + 6 for button in toolbar_controls)
            self._toolbar_layout.removeWidget(self.search_input)
            for button in toolbar_controls:
                self._toolbar_layout.removeWidget(button)
            if needed > max(1, self.width() - 48):
                self._toolbar_layout.addWidget(self.search_input, 0, 0, 1, 2)
                self._toolbar_layout.addWidget(self.refresh_button, 1, 0)
                self._toolbar_layout.addWidget(self.cancel_snapshot_button, 1, 1)
            else:
                self._toolbar_layout.addWidget(self.search_input, 0, 0)
                self._toolbar_layout.addWidget(self.refresh_button, 0, 1)
                self._toolbar_layout.addWidget(self.cancel_snapshot_button, 0, 2)
            self._toolbar_layout.setColumnStretch(0, 1)
        if not hasattr(self, "_filter_layout"):
            return
        controls = (self.category_filter, *self._view_buttons.values())
        available = max(1, self.width() - 64)
        row, column, occupied = 0, 0, 0
        for control in controls:
            needed = max(control.minimumWidth(), control.sizeHint().width()) + 12
            if occupied and occupied + needed > available:
                row, column, occupied = row + 1, 0, 0
            self._filter_layout.removeWidget(control)
            self._filter_layout.addWidget(control, row, column)
            column += 1
            occupied += needed

    def clear_filters(self) -> None:
        self.search_input.clear()
        self.category_filter.setCurrentIndex(0)
        self._view_buttons["all"].setChecked(True)
        self._filter_rows("")

    def focus_tweak(self, tweak_id: str) -> bool:
        """Reveal and focus a catalog setting without changing its value."""
        self.set_subview("settings", load_profiles=False)
        entry = self._rows.get(str(tweak_id))
        if entry is None:
            self.status_label.setText(self.tr("This setting is not available for the current desktop."))
            self.status_label.setFocus(Qt.FocusReason.OtherFocusReason)
            return False
        self.search_input.clear()
        self.category_filter.setCurrentIndex(0)
        self._view_buttons["all"].setChecked(True)
        self._filter_rows("")
        row, control = entry
        scroll = row.parentWidget()
        while scroll is not None and not hasattr(scroll, "ensureWidgetVisible"):
            scroll = scroll.parentWidget()
        if scroll is not None:
            scroll.ensureWidgetVisible(row)
        if control.isEnabled() and bool(control.property("ready")):
            control.setFocus(Qt.FocusReason.OtherFocusReason)
        else:
            row.description_label.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            row.description_label.setFocus(Qt.FocusReason.OtherFocusReason)
        return True

    def _filter_rows(self, query: str) -> None:
        if not hasattr(self, "category_filter"):
            return
        needle = query.strip().casefold()
        category = str(self.category_filter.currentData() or "")
        view = next((name for name, button in self._view_buttons.items() if button.isChecked()), "all")
        count = 0
        for tweak_id, (row, _control) in self._rows.items():
            tweak = self._tweaks[tweak_id]
            aliases = " ".join(getattr(tweak, "search_terms", ()))
            text = f"{row.title_label.text()} {row.description_label.text()} {tweak.group} {aliases}".casefold()
            in_view = view == "all" or view == "favorites" and tweak_id in self._favorites or view == "changed" and tweak_id in self._changed or view == "unavailable" and tweak_id in self._unavailable
            matches = (not needle or needle in text) and (not category or tweak.group == category) and in_view
            row.setVisible(matches)
            count += int(matches)
        for group_name, rows in self._group_rows.items():
            self._groups[group_name].setVisible(any(not row.isHidden() for row in rows))
        for key, card in self.native_cards.items():
            text = f"{key} {card.title_label.text()} {card.description_label.text()}".casefold()
            card.setVisible(view == "all" and (not needle or needle in text) and (not category or (key == "icons" and category == "Appearance")))
        if self._native_group is not None:
            self._native_group.setVisible(any(not card.isHidden() for card in self.native_cards.values()))
        if hasattr(self, "results_label"):
            self.results_label.setText(self.tr("%1 of %2 settings").replace("%1", str(count)).replace("%2", str(len(self._rows))))
            self.empty_state.setVisible(count == 0 and bool(self._rows) and not any(not card.isHidden() for card in self.native_cards.values()))

    def changeEvent(self, event: Any) -> None:
        super().changeEvent(event)
        if event.type() in {QEvent.Type.StyleChange, QEvent.Type.PaletteChange}:
            QTimer.singleShot(0, self._refresh_favorite_icons)

    def _refresh_favorite_icons(self) -> None:
        for button in getattr(self, "_favorite_buttons", {}).values():
            role = "accent_text" if button.isChecked() else "text_muted"
            button.setIcon(get_qicon("favorite", size=20, tint=semantic_color(role)))

    def set_pending(self, tweak_id: str, value: str) -> None:
        self._pending[tweak_id] = value
        self._activation_messages.pop(tweak_id, None)
        row, control = self._rows[tweak_id]
        row.value_label.setText(
            self.tr("Verified: %1 · Requested: %2")
            .replace("%1", self._label_for(tweak_id, str(control.property("currentValue") or "")))
            .replace("%2", self._label_for(tweak_id, value))
        )
        row.value_label.show()

    def set_activation(self, tweak_id: str, message: str) -> None:
        self._activation_messages[tweak_id] = message
        self._rows[tweak_id][0].set_feedback(message, kind="saved")

    def set_cursor_settings_availability(self, available: bool, detail: str) -> None:
        """Present the owner's asynchronous native-handoff availability result."""
        self._cursor_settings_available = available
        for label in self.cursor_settings_status.values():
            label.setText(detail)
            label.setAccessibleName(detail)
        for button in self.cursor_settings_buttons.values():
            button.setEnabled(available and not self._busy)

    def _selected(self, tweak_id: str) -> None:
        if self._busy:
            return
        row, control = self._rows[tweak_id]
        value = str(control.currentData() or "")
        if not value or value == str(control.property("currentValue") or ""):
            return
        self.set_pending(tweak_id, value)
        self.changeRequested.emit(tweak_id, value)

    def _reset_selected(self, tweak_id: str) -> None:
        button = self._reset_buttons[tweak_id]
        value = str(button.property("defaultValue") or "")
        if not self._busy and button.isEnabled() and value:
            self.set_pending(tweak_id, value)
            self.changeRequested.emit(tweak_id, value)

    def _restore_selected(self, tweak_id: str) -> None:
        button = self._restore_buttons[tweak_id]
        source_id = str(button.property("sourceRunId") or "")
        if not self._busy and button.isEnabled() and source_id:
            self.set_pending(tweak_id, str(button.property("restoreValue") or ""))
            self.restoreRequested.emit(tweak_id, source_id)

    def restore_selection(self, tweak_id: str) -> None:
        _row, control = self._rows[tweak_id]
        index = control.findData(control.property("currentValue"))
        if index >= 0:
            control.setCurrentIndex(index)
        self._pending.pop(tweak_id, None)
        row = self._rows[tweak_id][0]
        row.value_label.setText(self.tr("Verified: %1").replace("%1", self._label_for(tweak_id, str(control.property("currentValue") or ""))))

    def set_busy(self, busy: bool, message: str = "", *, cancellable: bool = False) -> None:
        self._busy = busy
        self._reading = busy and cancellable
        for button in self.cursor_settings_buttons.values():
            button.setEnabled(self._cursor_settings_available and not busy)
        if hasattr(self, "profile_views"):
            self.profile_views.setEnabled(not busy)
        self.profile_cancel_button.setVisible(self._reading and self._active_subview == "profiles")
        self.profile_cancel_button.setText(self.tr("Cancel check"))
        if message:
            self.profile_status.setText(message)
        self.cancel_snapshot_button.setText(self.tr("Cancel check"))
        self.refresh_button.setEnabled(not busy)
        self.cancel_snapshot_button.setVisible(self._reading)
        self.cancel_snapshot_button.setEnabled(self._reading)
        self.continue_snapshot_button.setEnabled(not busy)
        for _row, control in self._rows.values():
            control.setEnabled(not busy and bool(control.property("ready")))
        for button in self._restore_buttons.values():
            button.setEnabled(not busy and bool(button.property("ready")) and bool(button.property("sourceRunId")))
        for button in self._reset_buttons.values():
            button.setEnabled(not busy and bool(button.property("ready")))
        if message:
            self.status_label.setText(message)

    def set_snapshot_progress(self, completed: int, total: int) -> None:
        """Show inspection progress emitted from the background worker."""
        if self._reading:
            self.status_label.setText(
                self.tr("Checking settings: %1 of %2").replace("%1", str(completed)).replace("%2", str(total))
            )

    def set_states(self, states: tuple[TweakState, ...]) -> None:
        updated_states = tuple(states)
        for state in updated_states:
            self._states[state.tweak.id] = state
        remaining = self.remaining_inspection_ids()
        not_checked = len(remaining)
        checked = sum(
            tweak_id in self._states
            and self._states[tweak_id].inspection_reason not in {"budget_expired", "cancelled"}
            for tweak_id in self._tweaks
        )
        if not_checked:
            message = (
                self.tr("%1 of %2 settings checked; %3 remain unknown. Check the remaining settings to continue.")
                .replace("%1", str(checked))
                .replace("%2", str(len(self._tweaks)))
                .replace("%3", str(not_checked))
            )
        else:
            message = self.tr("Checked %1 settings. Choose one value to change it.").replace("%1", str(len(self._states)))
        self.set_busy(False, message)
        self.continue_snapshot_button.setVisible(bool(remaining))
        # Partial checks must only repaint rows that were read in this result.
        # Repainting the cache could restore a value after a failed/cancelled check.
        for state in updated_states:
            pair = self._rows.get(state.tweak.id)
            if pair is None:
                continue
            row, control = pair
            self._state_choices[state.tweak.id] = state.choices
            restore = self._restore_buttons[state.tweak.id]
            restore.setProperty("sourceRunId", state.restore_run_id)
            restore.setProperty("restoreValue", state.restore_value)
            restore.setProperty("ready", state.status == "ready")
            restore.setEnabled(state.status == "ready" and state.restore_allowed and not self._busy)
            restore.setVisible(bool(state.restore_run_id or state.restore_message))
            notice = self._restore_notices[state.tweak.id]
            if state.restore_reason_code in {"external-change", "restore-value-unavailable", "current-value-unknown"}:
                current_label = self._label_for(state.tweak.id, state.restore_current_value) if state.restore_current_value else self.tr("Unknown")
                restore_text = "\n".join((
                    self.tr(state.restore_message),
                    self.tr("Previous value: %1").replace("%1", self._label_for(state.tweak.id, state.restore_value)),
                    self.tr("Last verified value: %1").replace("%1", self._label_for(state.tweak.id, state.restore_verified_value)),
                    self.tr("Current value: %1").replace("%1", current_label),
                ))
            else:
                restore_text = self.tr("Previous value: %1").replace("%1", self._label_for(state.tweak.id, state.restore_value)) if state.restore_run_id else self.tr(state.restore_message)
            restore.setText(self.tr("Restore %1").replace("%1", self._label_for(state.tweak.id, state.restore_value)) if state.restore_run_id else self.tr("Restore previous value"))
            notice.setText(restore_text)
            notice.setVisible(bool(restore_text))
            control.blockSignals(True)
            control.clear()
            control.setProperty("ready", state.status == "ready")
            control.setProperty("currentValue", state.value)
            if state.value and state.value not in {value for value, _label in state.choices}:
                control.addItem(self.tr("Current custom value: %1").replace("%1", state.value), state.value)
            for value, label in state.choices:
                control.addItem(self.tr(label), value)
            control.rebuild()
            index = control.findData(state.value)
            control.setCurrentIndex(index)
            self._pending.pop(state.tweak.id, None)
            row.value_label.setText(self.tr("Verified: %1").replace("%1", self._label_for(state.tweak.id, state.value)) if state.status == "ready" else self.tr("Current value unavailable"))
            row.value_label.show()
            if state.status == "ready":
                self._unavailable.discard(state.tweak.id)
            else:
                self._unavailable.add(state.tweak.id)
            control.setEnabled(state.status == "ready" and not self._busy)
            control.blockSignals(False)
            default = str(self._reset_buttons[state.tweak.id].property("defaultValue") or "")
            is_changed = (
                state.status == "ready"
                and bool(default)
                and any(value == default for value, _label in state.choices)
                and not values_equal(state.tweak.id, state.value, default)
            )
            if is_changed:
                row.value_label.setText(row.value_label.text() + self.tr(" · Loofi standard: %1").replace(
                    "%1", self._label_for(state.tweak.id, default)
                ))
            reset = self._reset_buttons[state.tweak.id]
            reset.setProperty("ready", is_changed)
            reset.setEnabled(is_changed and not self._busy)
            reset.setVisible(is_changed)
            if is_changed:
                self._changed.add(state.tweak.id)
            else:
                self._changed.discard(state.tweak.id)
            if state.status != "ready":
                row.set_feedback(state.message or self.tr("This setting is unavailable."), kind="dependency")
            elif state.tweak.id in self._last_changes:
                target, success, message, restored = self._last_changes[state.tweak.id]
                if success and values_equal(state.tweak.id, state.value, target):
                    text = (
                        self.tr("Previous value restored. Requested: %1 · Verified: %2")
                        if restored
                        else self.tr("Requested: %1 · Verified: %2")
                    )
                    text = text.replace("%1", self._label_for(state.tweak.id, target)).replace(
                        "%2", self._label_for(state.tweak.id, state.value)
                    )
                    effect = getattr(state.tweak, "effect_hint", "")
                    if state.tweak.id in self._activation_messages:
                        text += " " + self.tr("Session activation: %1").replace(
                            "%1", self._activation_messages[state.tweak.id]
                        )
                    elif effect:
                        text += " " + self.tr("Session activation: %1").replace("%1", self.tr(effect))
                    row.set_feedback(text, kind="saved")
                else:
                    detail = message or self.tr("The change could not be verified.")
                    row.set_feedback(self.tr("Current value: %1. %2 Refresh and try again.").replace("%1", state.value).replace("%2", detail), kind="error")
            else:
                row.clear_feedback()
        self._filter_rows(self.search_input.text())

    def remaining_inspection_ids(self) -> tuple[str, ...]:
        """Return settings that are absent or were skipped by a bounded check."""
        return tuple(
            tweak_id for tweak_id in self._tweaks
            if tweak_id not in self._states
            or self._states[tweak_id].inspection_reason in {"budget_expired", "cancelled"}
        )

    def set_profile_result(self, result: object) -> None:
        """Keep profile outcomes visible while the affected values are rechecked."""
        while self.profile_activity_links.count():
            item = self.profile_activity_links.takeAt(0)
            if item is None:
                break
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
            child_layout = item.layout()
            if child_layout is not None:
                while child_layout.count():
                    child = child_layout.takeAt(0)
                    if child is None:
                        break
                    child_widget = child.widget()
                    if child_widget is not None:
                        child_widget.deleteLater()
                child_layout.deleteLater()
        entries = tuple(getattr(result, "entries", ()))
        self.profile_result_label.setText(str(getattr(result, "message", "")))
        for index, entry in enumerate(entries):
            tweak_id = str(getattr(entry, "id", ""))
            tweak = BY_ID.get(tweak_id)
            title = self.tr(tweak.title) if tweak is not None else tweak_id
            status = self.tr(str(getattr(entry, "status", "Unknown")).replace("_", " ").title())
            message = str(getattr(entry, "message", ""))
            row = QHBoxLayout()
            label = QLabel(f"{title} — {status}" + (f": {message}" if message else ""))
            label.setWordWrap(True)
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setAccessibleName(self.tr("Profile result for %1").replace("%1", title))
            row.addWidget(label, 1)
            run_id = str(getattr(entry, "run_id", "") or "")
            if run_id:
                activity = QPushButton(self.tr("Activity"))
                activity.setObjectName(f"tweakProfileActivity_{index}")
                activity.setAccessibleName(self.tr("Open Activity result for %1").replace("%1", title))
                activity.clicked.connect(lambda _checked=False, selected=run_id: self.activityRequested.emit(selected))
                row.addWidget(activity)
            self.profile_activity_links.addLayout(row)
        self.profile_result_card.setVisible(True)

    def set_outcome(self, tweak_id: str, target: str, outcome: object, *, restored: bool = False) -> None:
        success = bool(getattr(outcome, "success", False))
        message = str(getattr(outcome, "message", ""))
        self._last_changes[tweak_id] = (target, success, message, restored)
        row, _control = self._rows[tweak_id]
        if success:
            row.set_feedback(
                self.tr("Requested: %1 · Verification pending").replace("%1", self._label_for(tweak_id, target)),
                kind="changed",
            )
        else:
            self.restore_selection(tweak_id)
            row.set_feedback(
                self.tr("Requested: %1 · %2").replace("%1", self._label_for(tweak_id, target)).replace(
                    "%2", message or self.tr("The change was not verified.")
                ),
                kind="error",
            )
        self.status_label.setText(message or self.tr("Refreshing current settings…"))

    def set_check_error(self, tweak_id: str, message: str) -> None:
        """Mark one stale row unknown after its requested check fails."""
        self._states.pop(tweak_id, None)
        pair = self._rows.get(tweak_id)
        self.set_busy(False, message)
        self.continue_snapshot_button.setVisible(bool(self.remaining_inspection_ids()))
        if pair is None:
            return
        row, control = pair
        self._last_changes.pop(tweak_id, None)
        control.setProperty("ready", False)
        control.setEnabled(False)
        self._restore_buttons[tweak_id].setProperty("ready", False)
        self._restore_buttons[tweak_id].setProperty("sourceRunId", "")
        self._restore_buttons[tweak_id].setEnabled(False)
        self._restore_buttons[tweak_id].setVisible(False)
        self._restore_notices[tweak_id].clear()
        self._restore_notices[tweak_id].hide()
        self._reset_buttons[tweak_id].setProperty("ready", False)
        self._reset_buttons[tweak_id].setEnabled(False)
        self._reset_buttons[tweak_id].hide()
        row.value_label.setText(self.tr("Current value unavailable"))
        row.set_feedback(message, kind="error")
        self._unavailable.add(tweak_id)
        self._changed.discard(tweak_id)
        self._filter_rows(self.search_input.text())

    def set_restore_error(self, tweak_id: str, message: str) -> None:
        """Invalidate one restoration offer without misreporting other rows."""
        self._states.pop(tweak_id, None)
        self.set_busy(False, message)
        self.continue_snapshot_button.setVisible(bool(self.remaining_inspection_ids()))
        self._last_changes.pop(tweak_id, None)
        row, control = self._rows[tweak_id]
        control.setProperty("ready", False)
        control.setEnabled(False)
        row.value_label.setText(self.tr("Current value unavailable"))
        button = self._restore_buttons[tweak_id]
        button.setProperty("ready", False)
        button.setProperty("sourceRunId", "")
        button.setEnabled(False)
        button.setVisible(False)
        reset = self._reset_buttons[tweak_id]
        reset.setProperty("ready", False)
        reset.setEnabled(False)
        reset.hide()
        self._unavailable.add(tweak_id)
        self._changed.discard(tweak_id)
        row.set_feedback(message, kind="error")
        notice = self._restore_notices[tweak_id]
        notice.setText(message)
        notice.show()

    def set_error(self, message: str) -> None:
        self._pending.clear()
        self._states.clear()
        self._unavailable.update(self._tweaks)
        self._changed.clear()
        self.set_busy(False, self.tr("Could not read current settings: %1. Refresh to retry.").replace("%1", message))
        for button in self._restore_buttons.values():
            button.setProperty("ready", False)
            button.setProperty("sourceRunId", "")
            button.setEnabled(False)
            button.hide()
        for button in self._reset_buttons.values():
            button.setProperty("ready", False)
            button.setEnabled(False)
            button.hide()
        for notice in self._restore_notices.values():
            notice.clear()
            notice.hide()
        for tweak_id, (row, control) in self._rows.items():
            row.value_label.setText(self.tr("Current value unavailable"))
            control.setProperty("ready", False)
            index = control.findData(control.property("currentValue"))
            if index >= 0:
                control.setCurrentIndex(index)
            control.setEnabled(False)
            row.set_feedback(self.tr("Current value could not be confirmed. Refresh before changing it."), kind="error")
        self.continue_snapshot_button.setVisible(bool(self.remaining_inspection_ids()))

    def focus_task(self, task_id: str) -> bool:
        key = str(task_id).removeprefix("tune:")
        if key == "profile-library":
            self._profile_focus_pending = True
            self.set_subview("profiles")
            editor = self.profile_editor_view
            if editor is not None and self.profile_views.currentWidget() is editor:
                name_input = getattr(editor, "name", None)
                if name_input is not None:
                    name_input.setFocus(Qt.FocusReason.OtherFocusReason)
            else:
                self.profile_library_view.focus_entries()
            return True
        if key in self._rows:
            return self.focus_tweak(key)
        self.set_subview("settings", load_profiles=False)
        self.search_input.setFocus()
        return key in {"tune", "tweaks", "desktop"}

    def set_subview(self, subview: str, *, load_profiles: bool = True) -> None:
        """Switch between settings and the inline profile workspace."""
        selected = "profiles" if subview == "profiles" else "settings"
        if selected == self._active_subview:
            self._subview_buttons[selected].setChecked(True)
            if selected == "profiles" and load_profiles and not self._profile_editor_open:
                if self._profile_entries:
                    if self._profile_focus_pending:
                        self.profile_library_view.focus_entries()
                        self._profile_focus_pending = False
                else:
                    self.profile_views.setCurrentWidget(self.profile_library_view)
                    self.choosePresetRequested.emit()
            return
        self._active_subview = selected
        self._subview_buttons[selected].setChecked(True)
        show_settings = selected == "settings"
        for widget in self._settings_view_widgets:
            widget.setVisible(show_settings)
        self.profile_views.setVisible(not show_settings)
        self.profile_status.setVisible(not show_settings)
        self.profile_cancel_button.setVisible(not show_settings and self._reading)
        if show_settings and self._rows and not self._shown_once:
            QTimer.singleShot(0, self._load_initial_settings)
        if selected == "profiles" and load_profiles and not self._profile_editor_open:
            self.profile_views.setCurrentWidget(self.profile_library_view)
            self.choosePresetRequested.emit()

    def set_profile_entries(self, entries: Any, *, selected_id: str = "", focus: bool = False, errors: Any = ()) -> None:
        self._profile_entries = tuple(entries)
        self.profile_library_view.set_entries(self._profile_entries, selected_id=selected_id, errors=errors)
        self.profile_views.setCurrentWidget(self.profile_library_view)
        self._profile_editor_open = False
        self.status_label.setText(self.tr("Profile library ready."))
        if focus or self._profile_focus_pending:
            self.profile_library_view.focus_entries()
        self._profile_focus_pending = False

    def show_profile_editor(self, profile: Any, states: tuple[TweakState, ...]) -> None:
        from ui.tweak_profile_editor import ProfileEditorWidget

        if self.profile_editor_view is not None:
            self.profile_views.removeWidget(self.profile_editor_view)
            self.profile_editor_view.deleteLater()
        editor = ProfileEditorWidget(profile, states, self.profile_views)
        editor.saveRequested.connect(self.profileSaveCopyRequested.emit)
        editor.exitRequested.connect(self._return_to_profile_library)
        self.profile_editor_view = editor
        self.profile_views.addWidget(editor)
        self.profile_views.setCurrentWidget(editor)
        self._profile_editor_open = True
        self.set_subview("profiles", load_profiles=False)

    def _return_to_profile_library(self) -> None:
        self.profile_views.setCurrentWidget(self.profile_library_view)
        self._profile_editor_open = False
        self.set_subview("profiles", load_profiles=False)

    def set_profile_notice(self, message: str, *, error: bool = False) -> None:
        self.profile_status.setText(str(message))
        self.status_label.setText(str(message))
        self.status_label.setProperty("feedbackKind", "error" if error else "info")
        if error and self.profile_editor_view is not None:
            self.profile_editor_view.set_save_error(str(message))

    def set_profile_saving(self, saving: bool) -> None:
        if self.profile_editor_view is not None:
            self.profile_editor_view.set_saving(saving)

    def request_close_for_profile(self) -> str:
        """Ask the inline editor to save, discard, or keep a dirty draft."""
        editor = self.profile_editor_view
        if not self._profile_editor_open or editor is None:
            return "allow"
        return str(editor.request_close())
