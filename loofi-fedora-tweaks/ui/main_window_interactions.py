"""Interaction, responsive-shell, tray, and theme services for MainWindow."""

from __future__ import annotations

# flake8: noqa: F401
import logging
import os
import typing
from dataclasses import dataclass, field, replace
from time import monotonic
from typing import TYPE_CHECKING

from core.navigation import (
    DirectLinkBehavior,
    FedoraVariant,
    NavigationContext,
    NavigationDecision,
    NavigationPolicy,
    NavigationRoute,
    area_for_plugin,
    destinations_for_mode,
    get_destination,
    placement_for_route,
    resolve,
)
from core.plugins import PluginInterface, PluginRegistry
from core.plugins.metadata import CompatStatus, PluginMetadata
from core.plugins.registry import CATEGORY_ICONS

try:
    from PyQt6.QtCore import QEvent, QRect, Qt, QTimer
except ImportError:  # pragma: no cover - lightweight test doubles may omit QEvent
    from PyQt6.QtCore import QRect, Qt, QTimer

    class _FallbackEventType:
        FontChange = object()

    class QEvent:  # type: ignore[no-redef]
        Type = _FallbackEventType()
from PyQt6.QtGui import QKeySequence, QPainter, QShortcut
from PyQt6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTabWidget,
    QToolButton,
    QTreeWidgetItem,
    QTreeWidgetItemIterator,
    QVBoxLayout,
    QWidget,
)
from services.system import SystemManager  # noqa: F401  (re-exported for legacy callers)
from utils.config_manager import ConfigManager
from utils.favorites import FavoritesManager
from utils.focus_mode import FocusMode
from utils.history import HistoryManager
from utils.log import get_logger
from version import __version__

from ui.design import semantic_qcolor
from ui.icon_pack import get_qicon, icon_tint_variant
from ui.layout_primitives import LayoutMetrics, PageHeader
from ui.lazy_widget import LazyWidget
from ui.navigation import DestinationHost, DestinationSidebar

if TYPE_CHECKING:
    from core.plugins.spec import PluginSpec
    from PyQt6.QtWidgets import QSystemTrayIcon

    from ui.notification_toast import NotificationToast

logger = get_logger(__name__)

# Qt parent ownership alone does not retain Python wrappers after an ignored
# close event. Keep pending windows alive until every worker is terminal.
_PENDING_SHUTDOWN_WINDOWS: set[object] = set()

# Custom data roles for sidebar items
_ROLE_DESC = Qt.ItemDataRole.UserRole + 1  # Tab description string
_ROLE_BADGE = Qt.ItemDataRole.UserRole + 2  # "recommended" | "advanced" | ""
_ROLE_STATUS = Qt.ItemDataRole.UserRole + 3  # "ok" | "warning" | "error" | ""
_ROLE_NAME = Qt.ItemDataRole.UserRole + 4  # Raw tab name (without badges/status)
_ROLE_ICON = Qt.ItemDataRole.UserRole + 5  # Semantic icon token
_ROLE_ROUTE_ID = Qt.ItemDataRole.UserRole + 6  # Stable route/plugin ID
_BADGE_SUFFIXES = {
    "recommended": "  [recommended]",
    "advanced": "  [advanced]",
}


class MainWindowInteractionMixin:
    _startup_update_worker: object | None

    """Behavioral shell mixin kept separate from route/page construction."""

    _pending_runtime_shutdown: str | None
    tray_icon: QSystemTrayIcon | None
    _toast_widget: NotificationToast | None

    def _setup_command_palette_shortcut(self: typing.Any) -> typing.Any:
        """Compatibility name for registering both global-search shortcuts."""
        self._setup_global_search_shortcuts()

    def _setup_global_search_shortcuts(self: typing.Any) -> None:
        """Bind route/settings search and action search to the same dialog."""
        global_shortcut = QShortcut(QKeySequence("Ctrl+K"), self)
        global_shortcut.activated.connect(lambda: self._show_global_search(actions_only=False))
        action_shortcut = QShortcut(QKeySequence("Ctrl+Shift+K"), self)
        action_shortcut.activated.connect(lambda: self._show_global_search(actions_only=True))
        self._global_search_shortcuts = (global_shortcut, action_shortcut)

    def _show_command_palette(self: typing.Any) -> typing.Any:
        """Compatibility entry point for the shared global search."""
        self._show_global_search(actions_only=False)

    def _setup_quick_actions(self: typing.Any) -> typing.Any:
        """Compatibility no-op; action discovery uses global search shortcuts."""

    def _show_quick_actions(self: typing.Any) -> typing.Any:
        """Compatibility entry point for action-filtered global search."""
        self._show_global_search(actions_only=True)

    def _show_global_search(self: typing.Any, *, actions_only: bool = False) -> None:
        """Show the single policy-backed global discovery surface."""
        try:
            from core.navigation import GlobalSearchModel, SearchFilter
            from utils.quick_actions_config import QuickActionsConfig

            from ui.global_search import GlobalSearchDialog

            context = getattr(self, "_navigation_context", NavigationContext())
            configured_actions = QuickActionsConfig.get_actions()
            cache_key = (context, tuple(configured_actions or ()))
            cached_key = getattr(self, "_cached_search_key", None)
            cached_model = getattr(self, "_cached_search_model", None)
            if cached_model is not None and cached_key == cache_key:
                model = cached_model
            else:
                model = GlobalSearchModel(
                    context,
                    configured_quick_actions=configured_actions,
                )
                self._cached_search_key = cache_key
                self._cached_search_model = model
            dialog = GlobalSearchDialog(
                model,
                self._activate_global_search_result,
                search_filter=(SearchFilter.ACTIONS if actions_only else SearchFilter.ALL),
                parent=self,
            )
            dialog.exec()
        except ImportError:
            logger.debug("Global search module not available", exc_info=True)

    def _activate_global_search_result(self: typing.Any, result: typing.Any) -> bool:
        """Navigate to a result and focus a goal without executing it."""
        route_id = str(getattr(result, "route_id", "") or "")
        task_id = str(getattr(result, "task_id", "") or "")
        action_id = str(getattr(result, "action_id", "") or "")
        if action_id and not task_id and route_id == "maintenance:action-center":
            navigated = self._switch_to_internal_action_route()
        else:
            navigated = bool(route_id) and self.switch_to_route(route_id)
        if not navigated:
            return False
        symptom_profile_id = str(getattr(result, "symptom_profile_id", "") or "")
        if symptom_profile_id:
            entry = getattr(self, "_sidebar_index", {}).get("utility_fix")
            if entry is None:
                return False
            widget = self._real_widget_for_entry(entry)
            preselect = getattr(widget, "preselect_profile", None)
            return bool(preselect(symptom_profile_id)) if callable(preselect) else False
        tweak_id = str(getattr(result, "tweak_id", "") or "")
        if tweak_id:
            entry = getattr(self, "_sidebar_index", {}).get("utility_tune")
            page_widget = getattr(entry, "page_widget", None)
            real_widget = getattr(page_widget, "get_real_widget", None)
            if callable(real_widget):
                page_widget = real_widget()
            focus = getattr(page_widget, "focus_tweak", None)
            return bool(focus(tweak_id)) if callable(focus) else False
        guide_id = str(getattr(result, "guide_id", "") or "")
        if guide_id:
            entry = getattr(self, "_sidebar_index", {}).get("overview")
            if entry is None:
                return False
            page = self._real_widget_for_entry(entry)
            open_guide = getattr(page, "open_guide", None)
            return bool(open_guide(guide_id)) if callable(open_guide) else False
        if task_id:
            self._focus_utility_task(task_id, route_id)
            return True
        action_id = str(getattr(result, "action_id", "") or "")
        if action_id:
            self._preselect_action_center(action_id)
        return True

    def _focus_utility_task(self: typing.Any, task_id: str, route_id: str) -> bool:
        """Focus a task card after global goal search navigation."""
        route = self._resolve_shell_route(route_id) if hasattr(self, "_resolve_shell_route") else None
        plugin_id = str(getattr(route, "plugin_id", "")) if route is not None else ""
        if not plugin_id and route_id in {"install", "tune", "fix", "update"}:
            plugin_id = f"utility_{route_id}"
        entry = getattr(self, "_sidebar_index", {}).get(plugin_id)
        if entry is None:
            return False
        widget = self._real_widget_for_entry(entry)
        focus = getattr(widget, "focus_task", None)
        return bool(focus(task_id)) if callable(focus) else False

    def _open_overview_task(self: typing.Any, task_id: str) -> None:
        """Open an Overview shortcut without activating a system change."""
        task_id = str(task_id)
        if task_id == "installed":
            if not self.switch_to_route("install"):
                return
            route = self._resolve_shell_route("install")
            entry = self._sidebar_index.get(getattr(route, "plugin_id", ""))
            page = self._real_widget_for_entry(entry) if entry is not None else None
            view_filter = getattr(page, "view_filter", None)
            if view_filter is not None:
                index = view_filter.findData("installed")
                if index >= 0:
                    view_filter.setCurrentIndex(index)
            return
        if task_id not in {"click-behavior", "reduced-motion"}:
            return
        if not self.switch_to_route("tune"):
            return
        route = self._resolve_shell_route("tune")
        entry = self._sidebar_index.get(getattr(route, "plugin_id", ""))
        page = self._real_widget_for_entry(entry) if entry is not None else None
        if page is None:
            return
        if task_id == "reduced-motion":
            self._start_tweak_preset(page, preset_id="reduced-motion")
            return
        desktop = str(getattr(getattr(self._platform_profile, "desktop", None), "value", ""))
        tweak_id = "kde-single-click" if desktop == "kde" else "gnome-files-click-policy" if desktop == "gnome" else ""
        focus = getattr(page, "focus_tweak", None)
        if tweak_id and callable(focus):
            focus(tweak_id)

    def _preselect_action_center(
        self: typing.Any,
        action_id: str,
        parameters: typing.Any = None,
        finding_context: typing.Any = None,
    ) -> bool:
        """Select an Action Center candidate without planning or running it."""
        route = resolve("maintenance:action-center")
        entry = self._sidebar_index.get(route.plugin_id) if route else None
        # Compatibility fallback for callers that provide a pre-v27 registry.
        entry = entry or self._sidebar_index.get("maintenance")
        if entry is None:
            return False
        widget = self._real_widget_for_entry(entry)
        preselect = getattr(widget, "preselect_action", None)
        if not callable(preselect):
            return False
        if finding_context is not None:
            return bool(
                preselect(
                    action_id,
                    parameters,
                    finding_context=finding_context,
                )
            )
        if parameters is None:
            return bool(preselect(action_id))
        return bool(preselect(action_id, parameters))

    def _open_activity_status_result(self: typing.Any) -> None:
        """Open Activity and select the exact run that produced this result."""
        if not self.switch_to_route("activity"):
            return
        run_id = str(getattr(self, "_last_operation_run_id", "") or "")
        if not run_id:
            return
        entry = self._sidebar_index.get("activity")
        if entry is None:
            return
        widget = self._real_widget_for_entry(entry)
        remember = getattr(widget, "remember_run_id", None)
        if callable(remember):
            remember(run_id)

    def _verify_activity_action_run(self: typing.Any, run_id: str) -> None:
        """Verify the exact selected Activity run through the shared controller."""
        selected_run_id = str(run_id or "").strip()
        if not selected_run_id:
            return
        active = getattr(self, "_utility_operation_adapter", None)
        if active is not None and bool(getattr(active, "busy", False)):
            self._record_global_operation_result(None, self.tr("Wait for the current operation to finish before checking this result."))
            return
        try:
            from core.actions.operation_controller import OperationController

            controller = getattr(self, "_utility_operation_controller", None)
            if controller is None:
                controller = OperationController()
                setattr(self, "_utility_operation_controller", controller)
            adapter = self._new_utility_operation_adapter(
                phase="verification", operation_name=self.tr("Verifying Activity result")
            )
            adapter.finished.connect(
                lambda _outcome, selected=selected_run_id: self._reload_activity_action_run(selected)
            )
            adapter.failed.connect(
                lambda message: self._record_global_operation_result(None, str(message), phase="verification")
            )
            adapter.cancelled.connect(
                lambda: self._record_global_operation_result(None, self.tr("Result check was cancelled."), phase="verification")
            )
            if not adapter.start(lambda: controller.verify(selected_run_id)):
                self._utility_operation_adapter = None
                adapter.deleteLater()
                self._record_global_operation_result(None, self.tr("Another operation is still running."))
        except (ImportError, OSError, RuntimeError, TypeError, ValueError) as exc:
            self._record_global_operation_result(None, str(exc), phase="verification")

    def _reload_activity_action_run(self: typing.Any, run_id: str) -> None:
        """Return to the exact verified run after its read-only result check."""
        if not self.switch_to_route("activity"):
            return
        entry = getattr(self, "_sidebar_index", {}).get("activity")
        if entry is None:
            return
        widget = self._real_widget_for_entry(entry)
        select_run = getattr(widget, "remember_run_id", None)
        if callable(select_run):
            select_run(run_id)

    def _toggle_sidebar(self: typing.Any) -> typing.Any:
        """Toggle sidebar between expanded and collapsed states."""
        self._auto_sidebar_collapsed = False
        self._set_sidebar_collapsed(not self._sidebar_collapsed)

    def _set_sidebar_toggle_state(self: typing.Any, collapsed: bool) -> None:
        """Present a panel control that cannot be mistaken for Back."""
        action = (
            self.tr("Expand navigation sidebar")
            if collapsed
            else self.tr("Collapse navigation sidebar")
        )
        tool_button_style = getattr(Qt, "ToolButtonStyle", None)
        if tool_button_style is not None:
            self._sidebar_toggle.setToolButtonStyle(tool_button_style.ToolButtonIconOnly)
        self._sidebar_toggle.setText("")
        self._sidebar_toggle.setFixedWidth(36)
        self._sidebar_toggle.setIcon(get_qicon("sidebar", size=20))
        self._sidebar_toggle.setToolTip(action)
        self._sidebar_toggle.setAccessibleName(action)

    def _set_sidebar_collapsed(self: typing.Any, collapsed: bool) -> None:
        """Apply sidebar collapsed/expanded state without changing route data."""
        if not collapsed:
            self._sidebar_container.setFixedWidth(self._sidebar_expanded_width)
            self._sidebar_layout.setContentsMargins(12, 14, 12, 10)
            self.sidebar.setVisible(True)
            self._set_sidebar_icon_only(False)
            self._global_search_button.setText(self.tr("Search  Ctrl+K"))
            self._brand_title.show()
            self._brand_icon.show()
            self._sidebar_settings.setText(self.tr("Settings"))
            self._set_sidebar_toggle_state(False)
            self._sidebar_collapsed = False
        else:
            collapsed_width = getattr(getattr(self, "_metrics", None), "sidebar_collapsed_width", int(self._line_height * 4))
            self._sidebar_container.setFixedWidth(collapsed_width)
            self._sidebar_layout.setContentsMargins(8, 14, 8, 10)
            self.sidebar.setVisible(True)
            self._set_sidebar_icon_only(True)
            self._global_search_button.setText(self.tr("Search  Ctrl+K"))
            self._brand_title.hide()
            self._brand_icon.hide()
            self._sidebar_settings.setText("")
            self._set_sidebar_toggle_state(True)
            self._sidebar_collapsed = True

    def _set_section_navigation_compact(self: typing.Any, compact: bool) -> None:
        """Move section navigation above content at the minimum layout."""
        compact = bool(compact)
        if compact == getattr(self, "_section_navigation_compact", None):
            set_compact = getattr(self.destination_host, "set_compact", None)
            if callable(set_compact):
                set_compact(compact)
            return
        self._shell_body_layout.removeWidget(self.destination_host)
        self._shell_body_layout.removeWidget(self.content_area)
        if compact:
            self._shell_body_layout.addWidget(self.destination_host, 0, 0, 1, 2)
            self._shell_body_layout.addWidget(self.content_area, 1, 0, 1, 2)
            self._shell_body_layout.setColumnStretch(0, 1)
            self._shell_body_layout.setColumnStretch(1, 0)
        else:
            self._shell_body_layout.addWidget(self.destination_host, 0, 0)
            self._shell_body_layout.addWidget(self.content_area, 0, 1)
            self._shell_body_layout.setColumnStretch(0, 0)
            self._shell_body_layout.setColumnStretch(1, 1)
        set_compact = getattr(self.destination_host, "set_compact", None)
        if callable(set_compact):
            set_compact(compact)
        self._section_navigation_compact = compact

    def _apply_responsive_shell(self: typing.Any, width: int) -> None:
        """Apply responsive breakpoints considering window width and font scaling."""
        line_height = getattr(self, "_line_height", 16) or 16
        is_large_text = line_height >= 24 or (width / line_height < 65)
        compact_sections = width < 900 or is_large_text
        self._set_section_navigation_compact(compact_sections)
        collapse_threshold = 1300 if line_height >= 24 else 1180
        if width < collapse_threshold and not self._sidebar_collapsed:
            self._auto_sidebar_collapsed = True
            self._set_sidebar_collapsed(True)
        elif width >= collapse_threshold and self._auto_sidebar_collapsed:
            self._auto_sidebar_collapsed = False
            self._set_sidebar_collapsed(False)

    def resizeEvent(self: typing.Any, event: typing.Any) -> None:
        """Apply responsive sidebar breakpoints as the window changes size."""
        try:
            width = int(self.width())
            self._apply_responsive_shell(width)
        except (TypeError, ValueError, AttributeError, RuntimeError):
            logger.debug("Responsive sidebar resize update failed", exc_info=True)
        QMainWindow.resizeEvent(self, event)

    def changeEvent(self: typing.Any, event: typing.Any) -> None:
        """Recalculate shell metrics when the user changes text scaling/theme."""
        if event is not None and event.type() == QEvent.Type.FontChange:
            try:
                metrics = LayoutMetrics.from_widget(self)
                self._metrics = metrics
                self._line_height = metrics.line_height
                self._breadcrumb_frame.setMinimumHeight(metrics.header_height)
                self._status_frame.setMinimumHeight(metrics.status_height)
                self._sidebar_toggle.setFixedHeight(max(36, int(metrics.line_height * 2.25)))
                if not getattr(self, "_sidebar_collapsed", False):
                    self._sidebar_expanded_width = metrics.sidebar_width
                    self._sidebar_container.setFixedWidth(metrics.sidebar_width)
                self._apply_responsive_shell(int(self.width()))
            except (AttributeError, TypeError, ValueError, RuntimeError):
                logger.debug("Responsive font metrics update failed", exc_info=True)
        QMainWindow.changeEvent(self, event)

    def _sidebar_display_text(self: typing.Any, item: QTreeWidgetItem) -> str:
        """Return the expanded display text for a sidebar item."""
        name = item.data(0, _ROLE_NAME)
        if name:
            badge = item.data(0, _ROLE_BADGE) or ""
            suffix = _BADGE_SUFFIXES.get(badge, "")
            return f"{name}{suffix}"
        return str(item.data(0, _ROLE_DESC) or item.text(0))

    def _set_sidebar_icon_only(self: typing.Any, collapsed: bool) -> None:
        """Toggle sidebar labels while keeping icon rows selectable."""
        if getattr(self, "_shell_uses_destinations", False) is True:
            self.sidebar.set_collapsed(collapsed)
            return
        iterator = QTreeWidgetItemIterator(self.sidebar)
        while iterator.value():
            item = iterator.value()
            if item is None:
                break
            display_text = self._sidebar_display_text(item)
            if display_text:
                item.setToolTip(0, item.toolTip(0) or display_text)
            item.setText(0, "" if collapsed else display_text)
            iterator += 1

    def _setup_keyboard_shortcuts(self: typing.Any) -> typing.Any:
        """Register destination-aware shell navigation shortcuts."""
        # Ctrl+1 through Ctrl+7 select the seven primary routes.
        for i in range(1, 8):
            shortcut = QShortcut(QKeySequence(f"Ctrl+{i}"), self)
            shortcut.activated.connect(lambda idx=i - 1: self._select_category(idx))

        # Ctrl+Tab - next tab
        next_tab = QShortcut(QKeySequence("Ctrl+Tab"), self)
        next_tab.activated.connect(self._select_next_item)

        # Ctrl+Shift+Tab - previous tab
        prev_tab = QShortcut(QKeySequence("Ctrl+Shift+Tab"), self)
        prev_tab.activated.connect(self._select_prev_item)

        back = QShortcut(QKeySequence("Alt+Left"), self)
        back.activated.connect(self.navigate_back)
        forward = QShortcut(QKeySequence("Alt+Right"), self)
        forward.activated.connect(self.navigate_forward)

        # Ctrl+Q - Quit
        quit_shortcut = QShortcut(QKeySequence("Ctrl+Q"), self)
        quit_shortcut.activated.connect(self.quit_app)

        # F1 - Show shortcut help
        help_shortcut = QShortcut(QKeySequence("F1"), self)
        help_shortcut.activated.connect(self._show_shortcut_help)

    def _select_category(self: typing.Any, index: int) -> typing.Any:
        """Compatibility name for selecting a flat destination by position."""
        if index < self.sidebar.topLevelItemCount():
            item = self.sidebar.topLevelItem(index)
            self.sidebar.setCurrentItem(item)

    def _select_next_item(self: typing.Any) -> typing.Any:
        current = self.sidebar.currentItem()
        if not current:
            return

        # Try to find next item below
        next_item = self.sidebar.itemBelow(current)
        if next_item:
            self.sidebar.setCurrentItem(next_item)
        else:
            # Wrap around to top
            if self.sidebar.topLevelItemCount() > 0:
                self.sidebar.setCurrentItem(self.sidebar.topLevelItem(0))

    def _select_prev_item(self: typing.Any) -> typing.Any:
        current = self.sidebar.currentItem()
        if not current:
            return

        # Try to find item above
        prev_item = self.sidebar.itemAbove(current)
        if prev_item:
            self.sidebar.setCurrentItem(prev_item)
        else:
            # Wrap around to the last destination.
            self.sidebar.setCurrentItem(self.sidebar.topLevelItem(self.sidebar.topLevelItemCount() - 1))

    def _show_shortcut_help(self: typing.Any) -> typing.Any:
        """Show keyboard shortcuts help dialog."""
        from PyQt6.QtWidgets import QMessageBox

        shortcuts = self.tr(
            "Ctrl+K — Search routes, settings, and actions\n"
            "Ctrl+Shift+K — Search actions\n"
            "Ctrl+1..6 — Overview, Tweaks, Apps, Updates, Health, Activity\n"
            "Ctrl+Tab — Next destination\n"
            "Ctrl+Shift+Tab — Previous destination\n"
            "Alt+Left/Right — Route history\n"
            "Ctrl+Q — Quit\n"
            "F1 — This help"
        )
        QMessageBox.information(self, self.tr("Keyboard Shortcuts"), shortcuts)

    def _notifications_enabled(self: typing.Any) -> bool:
        try:
            from utils.settings import SettingsManager

            return bool(SettingsManager.instance().get("show_notifications", True))
        except (ImportError, OSError, RuntimeError, TypeError, ValueError):
            return True

    def show_toast(self: typing.Any, title: str, message: str, category: str = "general") -> typing.Any:
        """Show an animated toast notification at the top-right."""
        if not self._notifications_enabled():
            return
        try:
            from ui.notification_toast import NotificationToast

            if self._toast_widget is None:
                self._toast_widget = NotificationToast(self)
            self._toast_widget.show_toast(title, message, category)
        except (RuntimeError, ImportError) as e:
            logger.debug("Failed to show toast notification: %s", e)

    def _refresh_status_indicators(self: typing.Any) -> typing.Any:
        """Update sidebar status indicators from live system data."""
        try:
            # Maintenance: check for updates
            from utils.update_checker import UpdateChecker

            update_info = UpdateChecker.check_for_updates(timeout=5, use_cache=True)
            if update_info and update_info.is_newer:
                self._set_tab_status("maintenance", "warning", "Updates available")
            else:
                self._set_tab_status("maintenance", "ok", "Up to date")
        except (RuntimeError, OSError, ValueError) as e:
            logger.debug("Failed to check for updates: %s", e)
            self._set_tab_status("maintenance", "", "")

        try:
            # Storage: check disk space
            from services.hardware.disk import DiskManager

            usage = DiskManager.get_disk_usage("/")
            if usage and hasattr(usage, "percent_used"):
                if usage.percent_used >= 90:
                    self._set_tab_status("storage", "error", f"Disk {usage.percent_used:.0f}% full")
                elif usage.percent_used >= 75:
                    self._set_tab_status("storage", "warning", f"Disk {usage.percent_used:.0f}% used")
                else:
                    self._set_tab_status("storage", "ok", "Healthy")
        except (RuntimeError, OSError, ValueError) as e:
            logger.debug("Failed to check disk space: %s", e)
            self._set_tab_status("storage", "", "")

    def _set_tab_status(self: typing.Any, tab_id: str, status: str, tooltip: str = "") -> typing.Any:
        """Set a colored status indicator on a sidebar tab by plugin ID. O(1) lookup."""
        entry = self._sidebar_index.get(tab_id)
        if not entry:
            logger.debug("_set_tab_status: unknown tab_id %s", tab_id)
            return

        entry.status = status
        if entry.tree_item is None:
            return
        entry.tree_item.setData(0, _ROLE_STATUS, status)

        if tooltip:
            desc = entry.metadata.description or ""
            entry.tree_item.setToolTip(0, f"{desc}\n[{tooltip}]" if desc else tooltip)

    def apply_navigation_mode(self: typing.Any, mode: typing.Any = None) -> typing.Any:
        """Apply the canonical focused navigation mode."""
        try:
            from utils.navigation_mode import NavigationModeManager

            if mode is None:
                mode = NavigationModeManager.get_mode()
            if getattr(self, "_active_navigation_mode", None) == mode:
                return
            self._rebuild_sidebar_for_navigation_mode(mode)
        except (ImportError, AttributeError, ValueError, RuntimeError) as e:
            logger.debug("Navigation mode refresh unavailable: %s", e)

    def _check_first_run(self: typing.Any) -> typing.Any:
        """Apply the saved navigation mode without a separate onboarding flow."""
        self.apply_navigation_mode()

    def setup_tray(self: typing.Any) -> bool:
        from PyQt6.QtGui import QAction, QIcon
        from PyQt6.QtWidgets import QMenu, QSystemTrayIcon

        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray_icon = QSystemTrayIcon(self)
            icon_path = os.path.join(os.path.dirname(__file__), "..", "assets", "loofi-fedora-tweaks.png")
            if os.path.exists(icon_path):
                self.tray_icon.setIcon(QIcon(icon_path))
            else:
                self.tray_icon.setIcon(self.style().standardIcon(self.style().StandardPixmap.SP_ComputerIcon))

            tray_menu = QMenu()
            show_action = QAction(self.tr("Show"), self)
            show_action.triggered.connect(self.show)

            # Focus Mode toggle
            self.focus_action = QAction(self.tr("Focus Mode"), self)
            self.focus_action.setCheckable(True)
            self.focus_action.setChecked(FocusMode.is_active())
            self.focus_action.triggered.connect(self._toggle_focus_mode)

            quit_action = QAction(self.tr("Quit"), self)
            quit_action.triggered.connect(self.quit_app)

            tray_menu.addAction(show_action)
            tray_menu.addSeparator()
            tray_menu.addAction(self.focus_action)
            tray_menu.addSeparator()
            tray_menu.addAction(quit_action)
            self.tray_icon.setContextMenu(tray_menu)
            self.tray_icon.show()
            return bool(self.tray_icon.isVisible())
        else:
            self.tray_icon = None
            return False

    def startup_after_show(self: typing.Any) -> None:
        """Apply opted-in launch preferences only after the first GUI frame."""
        if getattr(self, "_start_minimized_requested", False):
            if self.tray_icon is not None and self.tray_icon.isVisible():
                self.hide()
            else:
                from PyQt6.QtWidgets import QMessageBox

                QMessageBox.information(
                    self,
                    self.tr("Start minimized unavailable"),
                    self.tr("No system tray is available, so Loofi will stay visible. You can change this preference in Settings."),
                )
        self._start_startup_update_check()

    def _start_startup_update_check(self: typing.Any) -> None:
        """Check only the Loofi release version in a bounded background worker."""
        if getattr(self, "_startup_update_check_started", False):
            return
        self._startup_update_check_started = True
        try:
            from utils.settings import SettingsManager

            enabled = bool(SettingsManager.instance().get("check_updates_on_start", False))
        except (ImportError, OSError, RuntimeError, TypeError, ValueError):
            enabled = False
        if not enabled or getattr(self, "_startup_update_worker", None) is not None:
            return
        from PyQt6.QtCore import QThread, pyqtSignal

        class StartupUpdateWorker(QThread):
            resultReady = pyqtSignal(object, str)

            def run(worker_self):
                try:
                    from utils.update_checker import UpdateChecker

                    result = UpdateChecker.check_for_updates(timeout=4, use_cache=True)
                    worker_self.resultReady.emit(result, "")
                except (OSError, ValueError, KeyError) as exc:  # network and decoder failures stay in the UI status
                    worker_self.resultReady.emit(None, type(exc).__name__)

        worker = StartupUpdateWorker(self)
        self._startup_update_worker = worker
        worker.resultReady.connect(self._show_startup_update_result)
        worker.finished.connect(lambda: self._release_startup_update_worker(worker))
        worker.start()

    def _release_startup_update_worker(self: typing.Any, worker: typing.Any) -> None:
        if getattr(self, "_startup_update_worker", None) is worker:
            self._startup_update_worker = None
        worker.deleteLater()

    def _show_startup_update_result(self: typing.Any, info: typing.Any, error: str) -> None:
        if getattr(self, "_runtime_cleaned", False):
            return
        if info is None:
            text = self.tr("Could not check Loofi updates.")
            state = "warning"
        elif bool(getattr(info, "offline", False)):
            text = self.tr("Offline; showing cached Loofi version %1.").replace("%1", str(info.latest_version))
            state = "warning"
        elif bool(getattr(info, "is_newer", False)):
            text = self.tr("Loofi %1 is available; current version %2.").replace("%1", str(info.latest_version)).replace("%2", str(info.current_version))
            state = "warning"
        else:
            text = self.tr("Loofi is up to date (%1).").replace("%1", str(info.current_version))
            state = "ok"
        if error:
            text = self.tr("Could not check Loofi updates (%1). ").replace("%1", error) + text
        self._set_tab_status("utility_update", state, text)
        status_label = getattr(self, "_status_label", None)
        status_frame = getattr(self, "_status_frame", None)
        if status_label is not None:
            status_label.setText(text)
        if status_frame is not None:
            status_frame.show()
        if self._notifications_enabled():
            self.show_toast(self.tr("Loofi version check"), text, "system")

    def _toggle_focus_mode(self: typing.Any) -> typing.Any:
        """Toggle Focus Mode from tray."""
        result = FocusMode.toggle()
        self.focus_action.setChecked(FocusMode.is_active())

        if self.tray_icon and self._notifications_enabled():
            message = result.get("message", "Focus Mode toggled")
            self.tray_icon.showMessage(
                self.tr("Focus Mode"),
                message,
                self.tray_icon.MessageIcon.Information,
                2000,
            )

    def quit_app(self: typing.Any) -> typing.Any:
        close_decision = getattr(self, "_profile_editor_close_decision", lambda: "allow")()
        if close_decision != "allow":
            if close_decision == "saving":
                self._quit_after_profile_save = True
            return
        if self._request_runtime_shutdown(action="quit"):
            from PyQt6.QtWidgets import QApplication

            QApplication.quit()

    def _runtime_samplers(self: typing.Any) -> tuple[typing.Any, ...]:
        """Return owned asynchronous resources without loading unvisited pages."""
        attributes = getattr(self, "__dict__", {})
        resources = []
        dashboard = attributes.get("_dashboard_controller")
        if dashboard is not None:
            resources.append(dashboard)
        for entry in attributes.get("_sidebar_index", {}).values():
            page = getattr(entry, "page_widget", None)
            resolve = getattr(page, "get_real_widget", None)
            if callable(resolve):
                page = resolve()
            if (page is not None and callable(getattr(page, "request_stop", None))
                    and not any(page is resource for resource in resources)):
                resources.append(page)
        for adapter in self._runtime_operation_adapters():
            if not any(adapter is resource for resource in resources):
                resources.append(adapter)
        return tuple(resources)

    def _runtime_operation_adapters(self: typing.Any) -> tuple[typing.Any, ...]:
        """Find active Qt operation adapters owned by this window's pages."""
        try:
            from ui.operation_worker import OperationControllerQtAdapter
        except ImportError:
            return ()
        find_children = getattr(self, "findChildren", None)
        adapters = list(find_children(OperationControllerQtAdapter)) if callable(find_children) else []
        utility_adapter = getattr(self, "_utility_operation_adapter", None)
        if utility_adapter is not None and not any(utility_adapter is item for item in adapters):
            adapters.append(utility_adapter)
        return tuple(
            adapter
            for adapter in adapters
            if callable(getattr(adapter, "request_stop", None))
            and callable(getattr(adapter, "wait_for_stop", None))
        )

    def _runtime_sampling_busy(self: typing.Any) -> bool:
        return any(getattr(resource, "busy", False) is True or
                   getattr(resource, "sampling_busy", False) is True for resource in self._runtime_samplers())

    def _request_sampler_stop(self: typing.Any) -> None:
        connected = self.__dict__.setdefault("_runtime_sampler_connections", set())
        for resource in self._runtime_samplers():
            if id(resource) not in connected:
                stopped = getattr(resource, "stopped", None)
                connect = getattr(stopped, "connect", None)
                if callable(connect):
                    connect(self._resume_deferred_runtime_shutdown)
                    connected.add(id(resource))
            resource.request_stop()

    def _request_runtime_shutdown(self: typing.Any, *, action: str = "close") -> bool:
        """Defer teardown until a durable operation has reached its terminal state."""
        adapter = getattr(self, "_utility_operation_adapter", None)
        adapter_busy = adapter is not None and (
            getattr(adapter, "busy", False) is True
            or getattr(adapter, "running", False) is True
        )
        sampling_busy = self._runtime_sampling_busy()
        if adapter_busy or sampling_busy:
            _PENDING_SHUTDOWN_WINDOWS.add(self)
            current = getattr(self, "_pending_runtime_shutdown", None)
            if current != "quit":
                self._pending_runtime_shutdown = "quit" if action == "quit" else "close"
            self._request_sampler_stop()
            cancel = getattr(adapter, "cancel", None)
            if adapter_busy and callable(cancel):
                cancel()
            status_frame = getattr(self, "_status_frame", None)
            status_label = getattr(self, "_status_label", None)
            if status_frame is not None and status_label is not None:
                status_label.setText(
                    self.tr("Finishing active operations and readers before closing.")
                )
                status_frame.show()
            return False

        runtime = getattr(self, "__dict__", {}).get("_runtime")
        shutdown = getattr(runtime, "shutdown", None)
        if callable(shutdown):
            # QObject-owned timers and widgets must be stopped on the GUI
            # thread before ApplicationRuntime invokes its bounded hooks.
            self._request_runtime_stop()
            shutdown()
            _PENDING_SHUTDOWN_WINDOWS.discard(self)
            return True
        self._cleanup_runtime(5.0)
        _PENDING_SHUTDOWN_WINDOWS.discard(self)
        return True

    def _resume_deferred_runtime_shutdown(self: typing.Any) -> None:
        """Finish only after every durable operation and reader is idle."""
        adapter = getattr(self, "_utility_operation_adapter", None)
        if adapter is not None and (getattr(adapter, "busy", False) is True or getattr(adapter, "running", False) is True):
            return
        if self._runtime_sampling_busy():
            return
        action = getattr(self, "_pending_runtime_shutdown", None)
        if action not in {"close", "quit"}:
            return
        self._pending_runtime_shutdown = None
        if action == "quit":
            self.quit_app()
        else:
            self.close()

    def cleanup(self: typing.Any, timeout: float = 0.5) -> None:
        """Backward-compatible direct cleanup for tests and controlled shutdown."""
        self._cleanup_runtime(timeout)

    def _cleanup_runtime(self: typing.Any, timeout: float) -> None:
        """Backward-compatible direct cleanup for tests without a runtime."""
        self._request_runtime_stop()
        self._wait_for_runtime_stop(timeout)

    def _request_runtime_stop(self: typing.Any) -> None:
        """Request window-owned timers, workers, plugins, and Pulse to stop."""
        attributes = getattr(self, "__dict__", {})
        if attributes.get("_runtime_cleaned", False):
            return
        self._runtime_cleaned = True
        self._request_sampler_stop()
        utility_update = getattr(self, "_sidebar_index", {}).get("utility_update")
        update_page = getattr(utility_update, "page_widget", None)
        get_real_widget = getattr(update_page, "get_real_widget", None)
        if callable(get_real_widget):
            update_page = get_real_widget()
        cleanup_update = getattr(update_page, "cleanup", None)
        if callable(cleanup_update):
            try:
                cleanup_update()
            except (RuntimeError, TypeError, ValueError):
                logger.debug("Failed to stop the Update source check during shutdown", exc_info=True)
        self._set_active_plugin("")

        status_timer = getattr(self, "_status_timer", None)
        if status_timer is not None:
            status_timer.stop()
            self._status_timer = None

        # Window-owned pages take precedence over the global registry: it may
        # retain wrappers from a previously closed window.
        plugins = [entry.page_widget for entry in getattr(self, "_sidebar_index", {}).values()]
        if not plugins:
            registry = PluginRegistry.instance()
            list_all: typing.Callable[[], typing.Iterable[typing.Any]] = getattr(registry, "list_all", lambda: [])
            plugins = list(list_all())
        samplers = self._runtime_samplers()
        for plugin in plugins:
            try:
                if isinstance(plugin, LazyWidget):
                    plugin = plugin.get_real_widget()
                if plugin is None:
                    continue
                if any(plugin is sampler for sampler in samplers):
                    plugin.request_stop()
                    continue
                cleanup = getattr(plugin, "cleanup", None)
                if callable(cleanup):
                    cleanup()
            except (RuntimeError, OSError, TypeError, ValueError) as exc:
                logger.debug("Failed to cleanup page on close: %s", exc)

        pulse_thread = getattr(self, "pulse_thread", None)
        if pulse_thread:
            try:
                pulse_thread.stop(timeout_ms=0)
            except TypeError:
                pulse_thread.stop()

        tray_icon = getattr(self, "tray_icon", None)
        if tray_icon:
            tray_icon.hide()

    def _wait_for_runtime_stop(self: typing.Any, timeout: float) -> bool:
        """Share one bounded budget across window-owned readers and Pulse."""
        deadline = monotonic() + max(0.0, min(5.0, timeout))
        stopped = True
        for resource in self._runtime_samplers():
            wait = getattr(resource, "wait_for_stop", None)
            if callable(wait):
                stopped = wait(max(0, int((deadline - monotonic()) * 1000))) is not False and stopped
        pulse_thread = getattr(self, "pulse_thread", None)
        wait_for_thread = getattr(pulse_thread, "wait", None)
        if callable(wait_for_thread):
            stopped = wait_for_thread(max(0, int((deadline - monotonic()) * 1000))) is not False and stopped
        update_worker = getattr(self, "_startup_update_worker", None)
        wait_for_update = getattr(update_worker, "wait", None)
        if callable(wait_for_update):
            stopped = wait_for_update(max(0, int((deadline - monotonic()) * 1000))) is not False and stopped
        return stopped

    def closeEvent(self: typing.Any, event: typing.Any) -> typing.Any:
        tray_icon = getattr(self, "tray_icon", None)
        if tray_icon and tray_icon.isVisible():
            self.hide()
            if self._notifications_enabled():
                tray_icon.showMessage(
                self.tr("Loofi Fedora Tweaks"),
                self.tr("Minimized to tray."),
                tray_icon.MessageIcon.Information,
                2000,
                )
            event.ignore()
        else:
            close_decision = getattr(self, "_profile_editor_close_decision", lambda: "allow")()
            if close_decision != "allow":
                event.ignore()
                return
            if self._request_runtime_shutdown(action="close"):
                event.accept()
            else:
                event.ignore()

    def check_dependencies(self: typing.Any) -> typing.Any:
        from services.system.system import cached_which

        critical = ["dnf", "pkexec"]
        missing = [tool for tool in critical if not cached_which(tool)]
        if missing:
            self.show_doctor()

    def show_doctor(self: typing.Any) -> typing.Any:
        from ui.doctor import DependencyDoctor

        doctor = DependencyDoctor(self)
        doctor.actionCenterRequested.connect(self._open_action_center_request)
        doctor.exec()

    # ==================== Theme Management ====================

    def load_theme(self: typing.Any, name: str = "system") -> None:
        """
        Apply invariant component structure with the requested semantic palette.

        System mode selects Loofi colours from the desktop colour scheme while retaining the same
        card, state, navigation, control, and focus geometry as explicit themes.
        """
        from PyQt6.QtWidgets import QApplication

        app = QApplication.instance()
        if not isinstance(app, QApplication):
            return
        from ui.design import ThemeManager

        if ThemeManager().apply(app, name):
            from ui.design import semantic_color
            header = getattr(self, "_breadcrumb_frame", None)
            for attribute, icon in (("activity_button", "history"), ("settings_button", "settings")):
                button = getattr(header, attribute, None)
                if isinstance(button, QToolButton):
                    button.setIcon(get_qicon(icon, size=20, tint=semantic_color("text")))
            sidebar = getattr(self, "sidebar", None)
            refresh_destination_icons = getattr(sidebar, "refresh_icon_tints", None)
            if callable(refresh_destination_icons):
                refresh_destination_icons()
            if sidebar is not None and not callable(refresh_destination_icons):
                self._refresh_sidebar_icon_tints()
            refresh_section_icons = getattr(
                getattr(self, "destination_host", None),
                "refresh_icon_tints",
                None,
            )
            if callable(refresh_section_icons):
                refresh_section_icons()
            for attribute, icon in (("_global_search_button", "search"), ("_sidebar_settings", "settings"), ("_sidebar_toggle", "sidebar")):
                button = getattr(self, attribute, None)
                if button is not None:
                    button.setIcon(get_qicon(icon, size=20, tint=semantic_color("text_muted")))
            for page in self.findChildren(QWidget, "overviewPage"):
                refresh_icons = getattr(page, "refresh_icon_tints", None)
                if callable(refresh_icons):
                    refresh_icons()
            self._refresh_semantic_item_colors()
            self.update()

    def _refresh_semantic_item_colors(self: typing.Any) -> None:
        """Re-resolve stored status roles against the active semantic palette."""
        from PyQt6.QtWidgets import QListWidget, QTableWidget, QTreeWidget

        role = Qt.ItemDataRole.UserRole + 90
        for table in self.findChildren(QTableWidget):
            for row in range(table.rowCount()):
                for column in range(table.columnCount()):
                    item = table.item(row, column)
                    if item is not None:
                        semantic = item.data(role)
                        if semantic:
                            item.setForeground(semantic_qcolor(str(semantic)))
        for listing in self.findChildren(QListWidget):
            for index in range(listing.count()):
                item = listing.item(index)
                semantic = item.data(role) if item is not None else None
                if item is not None and semantic:
                    item.setForeground(semantic_qcolor(str(semantic)))
        for tree in self.findChildren(QTreeWidget):
            iterator = QTreeWidgetItemIterator(tree)
            while True:
                item = iterator.value()
                if item is None:
                    break
                for column in range(tree.columnCount()):
                    semantic = item.data(column, role)
                    if semantic:
                        item.setForeground(column, semantic_qcolor(str(semantic)))
                iterator += 1

    @staticmethod
    def detect_system_theme() -> str:
        """
        Detect the system colour-scheme preference via
        ``gsettings`` (GNOME / GTK) and return ``"dark"`` or ``"light"``.

        Returns ``"dark"`` when detection fails.
        """
        from services.desktop import DesktopUtils

        return DesktopUtils.detect_color_scheme()
