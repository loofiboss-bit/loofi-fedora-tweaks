"""
Network Tab - Comprehensive network management with shell-owned sections.
Part of v17.0 "Atlas" — overhauled from v4.7 thin DNS/MAC tab.

Sub-tabs:
  - Connections: Active interfaces, WiFi networks, VPN profiles
  - DNS: Provider switching (Cloudflare/Google/Quad9/AdGuard/OpenDNS)
  - Privacy: MAC randomization, hostname privacy
  - Monitoring: Real-time traffic, active connections
"""

import typing

import logging
import os

from core.catalog_models import NativeHandoffId
from core.plugins.metadata import PluginMetadata
from core.product_catalog import plugin_metadata_for_module
from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QComboBox,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)
from services.network import NetworkMonitor, NetworkUtils
from utils.history import HistoryManager

from ui.base_tab import BaseTab
from ui.components import (
    FeedbackBanner,
    PageScaffold,
    PrimaryButton,
    RetryButton,
    SecondaryButton,
)
from ui.native_handoff_card import NativeHandoffCard
from ui.tooltips import DIAG_NETWORK

logger = logging.getLogger(__name__)


class NetworkTab(BaseTab):
    actionCenterRequested = pyqtSignal(str, object)
    _METADATA = plugin_metadata_for_module(__name__)

    def metadata(self: typing.Any) -> PluginMetadata:
        return typing.cast(PluginMetadata, self._METADATA)

    def create_widget(self) -> QWidget:
        return self

    """Network management with Connections, DNS, Privacy, and Monitoring routes."""

    def __init__(self: typing.Any) -> None:
        super().__init__()
        self.history = HistoryManager()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.network_feedback = FeedbackBanner(
            self.tr("Network tools are ready"),
            self.tr("Read-only checks run here; persistent changes require Action Center review."),
            kind="info",
        )
        self.network_feedback.setObjectName("networkFeedback")
        self.network_feedback.hide()
        layout.addWidget(self.network_feedback)

        self.tabs = QStackedWidget()
        self.tabs.setObjectName("networkRouteStack")
        self.tabs.addWidget(self._build_connections_tab())
        self.tabs.addWidget(self._build_dns_tab())
        self.tabs.addWidget(self._build_privacy_tab())
        self.tabs.addWidget(self._build_monitoring_tab())
        layout.addWidget(self.tabs)

        self.add_output_disclosure(layout, self.tr("Show network command output"))

        # Auto-refresh timer for monitoring
        self._monitor_timer = QTimer(self)
        self._monitor_timer.timeout.connect(self._refresh_monitoring)
        self.tabs.currentChanged.connect(self._on_tab_changed)
        self._network_loaded = False
        self._route_active = False

    def on_activate(self: typing.Any) -> None:
        self._route_active = True
        if not self._network_loaded:
            self._network_loaded = True
            QTimer.singleShot(0, self._initial_load)
        self._on_tab_changed(self.tabs.currentIndex())

    def on_deactivate(self: typing.Any) -> None:
        self._route_active = False
        self._monitor_timer.stop()

    def activate_route(self: typing.Any, route: typing.Any) -> bool:
        """Select a Network page from a stable route ID."""
        route_to_index = {
            "network": 0,
            "network:connections": 0,
            "network:dns": 1,
            "network:privacy": 2,
            "network:monitoring": 3,
        }
        index = route_to_index.get(str(getattr(route, "id", route)))
        if index is None:
            return False
        self.tabs.setCurrentIndex(index)
        self._on_tab_changed(index)
        return True

    # ------------------------------------------------------------------ #
    #  Sub-tab builders
    # ------------------------------------------------------------------ #

    def _build_connections_tab(self: typing.Any) -> typing.Any:
        """Interfaces + WiFi + VPN overview."""
        container = QVBoxLayout()

        self.connections_handoff = NativeHandoffCard(
            NativeHandoffId.NETWORK_SETTINGS,
            title=self.tr("Edit saved connections in Plasma"),
            description=self.tr(
                "Use the native Plasma editor for connection profiles. "
                "Loofi continues to show the current network state below."
            ),
            button_text=self.tr("Open Network Connections"),
        )
        container.addWidget(self.connections_handoff)

        # Active Interfaces
        iface_group = QGroupBox(self.tr("Active Interfaces"))
        iface_layout = QVBoxLayout(iface_group)

        self.iface_table = QTableWidget(0, 5)
        self.iface_table.setHorizontalHeaderLabels(
            [
                self.tr("Interface"),
                self.tr("Type"),
                self.tr("Status"),
                self.tr("IP Address"),
                self.tr("MAC"),
            ]
        )
        self.iface_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.iface_table.horizontalHeader().setStretchLastSection(True)
        self.iface_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        BaseTab.configure_table(self.iface_table)
        self._set_table_visible_rows(self.iface_table, visible_rows=3)
        self.set_table_empty_state(self.iface_table, self.tr("Loading interfaces..."))
        iface_layout.addWidget(self.iface_table)

        btn_row = QHBoxLayout()
        btn_refresh_iface = RetryButton(self.tr("Refresh"))
        btn_refresh_iface.setAccessibleName(self.tr("Refresh interfaces"))
        btn_refresh_iface.clicked.connect(self._load_interfaces)
        btn_row.addWidget(btn_refresh_iface)
        btn_row.addStretch()
        iface_layout.addLayout(btn_row)
        container.addWidget(iface_group)

        # WiFi Networks
        wifi_group = QGroupBox(self.tr("Wi-Fi Networks"))
        wifi_layout = QVBoxLayout(wifi_group)

        self.wifi_table = QTableWidget(0, 4)
        self.wifi_table.setHorizontalHeaderLabels(
            [
                self.tr("SSID"),
                self.tr("Signal"),
                self.tr("Security"),
                self.tr("Status"),
            ]
        )
        self.wifi_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.wifi_table.horizontalHeader().setStretchLastSection(True)
        self.wifi_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        BaseTab.configure_table(self.wifi_table)
        self._set_table_visible_rows(self.wifi_table, visible_rows=3)
        self.set_table_empty_state(self.wifi_table, self.tr("Click 'Scan Wi-Fi' to list networks"))
        wifi_layout.addWidget(self.wifi_table)

        wifi_btn_row = QHBoxLayout()
        btn_scan_wifi = RetryButton(self.tr("Scan Wi-Fi"))
        btn_scan_wifi.setAccessibleName(self.tr("Scan Wi-Fi"))
        btn_scan_wifi.clicked.connect(self._scan_wifi)
        wifi_btn_row.addWidget(btn_scan_wifi)

        btn_connect_wifi = SecondaryButton(self.tr("Review connection"))
        btn_connect_wifi.setAccessibleName(self.tr("Review Wi-Fi connection"))
        btn_connect_wifi.clicked.connect(self._connect_wifi)
        wifi_btn_row.addWidget(btn_connect_wifi)

        btn_disconnect_wifi = SecondaryButton(self.tr("Review disconnect"))
        btn_disconnect_wifi.setAccessibleName(self.tr("Review Wi-Fi disconnect"))
        btn_disconnect_wifi.clicked.connect(self._disconnect_wifi)
        wifi_btn_row.addWidget(btn_disconnect_wifi)
        wifi_btn_row.addStretch()
        wifi_layout.addLayout(wifi_btn_row)
        container.addWidget(wifi_group)

        # VPN Connections
        vpn_group = QGroupBox(self.tr("VPN Connections"))
        vpn_layout = QVBoxLayout(vpn_group)

        self.vpn_table = QTableWidget(0, 3)
        self.vpn_table.setHorizontalHeaderLabels(
            [
                self.tr("Name"),
                self.tr("Type"),
                self.tr("Status"),
            ]
        )
        self.vpn_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.vpn_table.horizontalHeader().setStretchLastSection(True)
        self.vpn_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        BaseTab.configure_table(self.vpn_table)
        self._set_table_visible_rows(self.vpn_table, visible_rows=3)
        self.set_table_empty_state(self.vpn_table, self.tr("Loading VPN connections..."))
        vpn_layout.addWidget(self.vpn_table)

        vpn_btn_row = QHBoxLayout()
        btn_refresh_vpn = RetryButton(self.tr("Refresh VPN"))
        btn_refresh_vpn.setAccessibleName(self.tr("Refresh VPN"))
        btn_refresh_vpn.clicked.connect(self._load_vpn)
        vpn_btn_row.addWidget(btn_refresh_vpn)
        vpn_btn_row.addStretch()
        vpn_layout.addLayout(vpn_btn_row)
        container.addWidget(vpn_group)

        container.addStretch()
        return self._make_container(
            container,
            self.tr("Connections"),
            self.tr("Review current interfaces, Wi-Fi networks, and VPN connections."),
        )

    def _build_dns_tab(self: typing.Any) -> typing.Any:
        """DNS provider switching."""
        container = QVBoxLayout()

        dns_group = QGroupBox(self.tr("DNS Switcher"))
        dns_layout = QVBoxLayout(dns_group)

        dns_desc = QLabel(self.tr("Change DNS for the current active connection. Review each change before applying it through NetworkManager."))
        dns_desc.setWordWrap(True)
        dns_layout.addWidget(dns_desc)

        # Current DNS display
        self.lbl_current_dns = QLabel(self.tr("Current DNS: detecting..."))
        self.lbl_current_dns.setObjectName("netCurrentDns")
        dns_layout.addWidget(self.lbl_current_dns)

        self.dns_combo = QComboBox()
        self.dns_combo.setAccessibleName(self.tr("DNS provider"))
        self.dns_combo.addItem(self.tr("Cloudflare (1.1.1.1)"), "1.1.1.1 1.0.0.1")
        self.dns_combo.addItem(self.tr("Google (8.8.8.8)"), "8.8.8.8 8.8.4.4")
        self.dns_combo.addItem(self.tr("Quad9 (9.9.9.9)"), "9.9.9.9 149.112.112.112")
        self.dns_combo.addItem(self.tr("AdGuard (94.140.14.14)"), "94.140.14.14 94.140.15.15")
        self.dns_combo.addItem(self.tr("OpenDNS (208.67.222.222)"), "208.67.222.222 208.67.220.220")
        self.dns_combo.addItem(self.tr("System Default (DHCP)"), "auto")
        dns_layout.addWidget(self.dns_combo)

        btn_apply_dns = PrimaryButton(self.tr("Review DNS Change"))
        btn_apply_dns.setAccessibleName(self.tr("Apply DNS"))
        btn_apply_dns.clicked.connect(self.apply_dns)
        dns_layout.addWidget(btn_apply_dns)

        container.addWidget(dns_group)

        # DNS test group
        test_group = QGroupBox(self.tr("DNS Test"))
        test_layout = QVBoxLayout(test_group)
        self.lbl_dns_test = QLabel(self.tr("Test DNS resolution speed after applying."))
        test_layout.addWidget(self.lbl_dns_test)

        btn_test_dns = SecondaryButton(self.tr("Test DNS Resolution"))
        btn_test_dns.setAccessibleName(self.tr("Test DNS"))
        btn_test_dns.setToolTip(DIAG_NETWORK)
        btn_test_dns.clicked.connect(self._test_dns)
        test_layout.addWidget(btn_test_dns)
        container.addWidget(test_group)

        container.addStretch()
        return self._make_container(
            container,
            self.tr("DNS"),
            self.tr("Review the current resolver before applying a provider to the active connection."),
        )

    def _build_privacy_tab(self: typing.Any) -> typing.Any:
        """MAC randomization and hostname privacy."""
        container = QVBoxLayout()

        # MAC Randomization
        mac_group = QGroupBox(self.tr("MAC Randomization"))
        mac_layout = QVBoxLayout(mac_group)

        mac_desc = QLabel(
            self.tr("Randomize your MAC address on WiFi and Ethernet connections to prevent network tracking. Requires NetworkManager restart.")
        )
        mac_desc.setWordWrap(True)
        mac_layout.addWidget(mac_desc)

        self.lbl_mac_status = QLabel(self.tr("MAC Randomization: detecting..."))
        self.lbl_mac_status.setObjectName("netMacStatus")
        mac_layout.addWidget(self.lbl_mac_status)

        mac_btn_row = QHBoxLayout()
        btn_enable_mac = QPushButton(self.tr("Enable"))
        btn_enable_mac.setAccessibleName(self.tr("Enable MAC randomization"))
        btn_enable_mac.clicked.connect(lambda: self.toggle_mac_randomization(True))
        mac_btn_row.addWidget(btn_enable_mac)

        btn_disable_mac = QPushButton(self.tr("Disable"))
        btn_disable_mac.setAccessibleName(self.tr("Disable MAC randomization"))
        btn_disable_mac.clicked.connect(lambda: self.toggle_mac_randomization(False))
        mac_btn_row.addWidget(btn_disable_mac)
        mac_btn_row.addStretch()
        mac_layout.addLayout(mac_btn_row)
        container.addWidget(mac_group)

        # Hostname Privacy
        hostname_group = QGroupBox(self.tr("Hostname Privacy"))
        hostname_layout = QVBoxLayout(hostname_group)

        hostname_desc = QLabel(
            self.tr("Prevent your hostname from being broadcast on the network via DHCP. Sets send-hostname=false for active connections.")
        )
        hostname_desc.setWordWrap(True)
        hostname_layout.addWidget(hostname_desc)

        self.lbl_hostname_status = QLabel(self.tr("Hostname broadcast: detecting..."))
        self.lbl_hostname_status.setObjectName("netHostnameStatus")
        hostname_layout.addWidget(self.lbl_hostname_status)

        hostname_btn_row = QHBoxLayout()
        btn_hide_hostname = QPushButton(self.tr("Hide Hostname"))
        btn_hide_hostname.setAccessibleName(self.tr("Hide hostname"))
        btn_hide_hostname.clicked.connect(lambda: self._toggle_hostname_privacy(True))
        hostname_btn_row.addWidget(btn_hide_hostname)

        btn_show_hostname = QPushButton(self.tr("Show Hostname"))
        btn_show_hostname.setAccessibleName(self.tr("Show hostname"))
        btn_show_hostname.clicked.connect(lambda: self._toggle_hostname_privacy(False))
        hostname_btn_row.addWidget(btn_show_hostname)
        hostname_btn_row.addStretch()
        hostname_layout.addLayout(hostname_btn_row)
        container.addWidget(hostname_group)

        # Undo
        undo_group = QGroupBox(self.tr("History"))
        undo_layout = QVBoxLayout(undo_group)
        btn_undo = QPushButton(self.tr("Undo Last Action"))
        btn_undo.setAccessibleName(self.tr("Undo last action"))
        btn_undo.clicked.connect(self.undo_last)
        undo_layout.addWidget(btn_undo)
        container.addWidget(undo_group)

        container.addStretch()
        return self._make_container(
            container,
            self.tr("Network Privacy"),
            self.tr("Review current identity exposure before changing MAC or hostname behavior."),
        )

    def _build_monitoring_tab(self: typing.Any) -> typing.Any:
        """Real-time traffic and active connections."""
        container = QVBoxLayout()

        # Bandwidth summary
        bw_group = QGroupBox(self.tr("Bandwidth Summary"))
        bw_layout = QVBoxLayout(bw_group)

        self.lbl_total_sent = QLabel(self.tr("Total Sent: —"))
        self.lbl_total_recv = QLabel(self.tr("Total Received: —"))
        self.lbl_send_rate = QLabel(self.tr("Upload Rate: —"))
        self.lbl_recv_rate = QLabel(self.tr("Download Rate: —"))
        for lbl in (
            self.lbl_total_sent,
            self.lbl_total_recv,
            self.lbl_send_rate,
            self.lbl_recv_rate,
        ):
            lbl.setObjectName("netBwLabel")
            bw_layout.addWidget(lbl)
        container.addWidget(bw_group)

        # Per-interface traffic
        traffic_group = QGroupBox(self.tr("Interface Traffic"))
        traffic_layout = QVBoxLayout(traffic_group)

        self.traffic_table = QTableWidget(0, 6)
        self.traffic_table.setHorizontalHeaderLabels(
            [
                self.tr("Interface"),
                self.tr("Type"),
                self.tr("Sent"),
                self.tr("Received"),
                self.tr("Upload Rate"),
                self.tr("Download Rate"),
            ]
        )
        self.traffic_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.traffic_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        BaseTab.configure_table(self.traffic_table)
        self._set_table_visible_rows(self.traffic_table, visible_rows=4)
        self.set_table_empty_state(self.traffic_table, self.tr("Switch to Monitoring to load traffic"))
        traffic_layout.addWidget(self.traffic_table)
        container.addWidget(traffic_group)

        # Active connections
        conn_group = QGroupBox(self.tr("Active Connections"))
        conn_layout = QVBoxLayout(conn_group)

        self.conn_table = QTableWidget(0, 6)
        self.conn_table.setHorizontalHeaderLabels(
            [
                self.tr("Protocol"),
                self.tr("Local"),
                self.tr("Remote"),
                self.tr("State"),
                self.tr("PID"),
                self.tr("Process"),
            ]
        )
        self.conn_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.conn_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        BaseTab.configure_table(self.conn_table)
        self._set_table_visible_rows(self.conn_table, visible_rows=4)
        self.set_table_empty_state(self.conn_table, self.tr("Switch to Monitoring to load connections"))
        conn_layout.addWidget(self.conn_table)

        conn_btn_row = QHBoxLayout()
        btn_refresh_conn = RetryButton(self.tr("Refresh"))
        btn_refresh_conn.setAccessibleName(self.tr("Refresh connections"))
        btn_refresh_conn.clicked.connect(self._refresh_monitoring)
        conn_btn_row.addWidget(btn_refresh_conn)
        conn_btn_row.addStretch()
        conn_layout.addLayout(conn_btn_row)
        container.addWidget(conn_group)

        container.addStretch()
        return self._make_container(
            container,
            self.tr("Network Monitoring"),
            self.tr("Inspect current traffic and active connections without changing the host."),
        )

    # ------------------------------------------------------------------ #
    #  Helpers
    # ------------------------------------------------------------------ #

    @staticmethod
    def _set_table_visible_rows(table: QTableWidget, visible_rows: int = 3) -> None:
        """Cap table height to a DPI-aware number of visible rows."""
        if visible_rows < 1:
            visible_rows = 1

        table.setProperty("maxVisibleRows", visible_rows)

        header = table.horizontalHeader()
        vertical_header = table.verticalHeader()

        row_height = vertical_header.defaultSectionSize() if vertical_header is not None else max(36, table.fontMetrics().height() + 14)
        header_height = header.height() if header is not None else 0
        frame = table.frameWidth() * 2
        h_scroll = table.horizontalScrollBar()
        scroll_h = h_scroll.sizeHint().height() if h_scroll is not None else 0

        min_height = header_height + row_height + frame + 4
        max_height = header_height + (row_height * visible_rows) + frame + scroll_h + 8

        table.setMinimumHeight(min_height)
        table.setMaximumHeight(max_height)

    @staticmethod
    def _make_container(
        layout: typing.Any,
        accessible_name: str = "Page content",
        description: str = "",
    ) -> typing.Any:
        """Wrap route content in the shared page scaffold and one scroll owner."""
        from PyQt6.QtCore import Qt
        from PyQt6.QtWidgets import (
            QAbstractScrollArea,
            QScrollArea,
        )

        page = PageScaffold(accessible_name, description, fluid=True)
        page.add_layout(layout)
        scroll = QScrollArea()
        scroll.setWidget(page)
        scroll.setWidgetResizable(True)
        scroll.setSizeAdjustPolicy(QAbstractScrollArea.SizeAdjustPolicy.AdjustIgnored)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        return scroll

    def _initial_load(self: typing.Any) -> typing.Any:
        """Load initial data for all sub-tabs."""
        self._load_interfaces()
        self._load_vpn()
        self._detect_current_dns()
        self.check_mac_status()
        self._check_hostname_privacy()

    @staticmethod
    def _make_table_item(text: str) -> QTableWidgetItem:
        """Create an item that follows the active Qt palette."""
        item = QTableWidgetItem(str(text))
        item.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        return item

    def _set_empty_table_state(self: typing.Any, table: QTableWidget, message: str) -> typing.Any:
        """Render a visible one-row empty state message for table bodies."""
        table.clearSpans()
        table.setRowCount(1)
        table.setItem(0, 0, self._make_table_item(message))
        if table.columnCount() > 1:
            table.setSpan(0, 0, 1, table.columnCount())
        normalize = getattr(BaseTab, "ensure_table_row_heights", None)
        if callable(normalize):
            normalize(table)

    def _on_tab_changed(self: typing.Any, index: typing.Any) -> typing.Any:
        """Start/stop monitoring timer based on active sub-tab."""
        if self._route_active and index == 0:
            self.connections_handoff.refresh_availability()
        if index == 3 and self._route_active:  # Monitoring tab
            self._refresh_monitoring()
            self._monitor_timer.start(3000)
        else:
            self._monitor_timer.stop()

    # ------------------------------------------------------------------ #
    #  Connections sub-tab
    # ------------------------------------------------------------------ #

    def _load_interfaces(self: typing.Any) -> typing.Any:
        """Load network interfaces from NetworkMonitor."""
        try:
            interfaces = NetworkMonitor.get_all_interfaces()
            self.iface_table.clearSpans()
            if not interfaces:
                self._set_empty_table_state(self.iface_table, self.tr("No active interfaces detected"))
                return

            self.iface_table.setRowCount(len(interfaces))
            for i, iface in enumerate(interfaces):
                self.iface_table.setItem(i, 0, self._make_table_item(iface.name))
                self.iface_table.setItem(i, 1, self._make_table_item(iface.type.capitalize()))
                status = "Up" if iface.is_up else "Down"
                self.iface_table.setItem(i, 2, self._make_table_item(status))
                self.iface_table.setItem(i, 3, self._make_table_item(iface.ip_address or "—"))
                mac = self._get_mac_address(iface.name)
                self.iface_table.setItem(i, 4, self._make_table_item(mac))
            normalize = getattr(BaseTab, "ensure_table_row_heights", None)
            if callable(normalize):
                normalize(self.iface_table)
        except (RuntimeError, OSError, ValueError) as e:
            logger.error("Failed to load interfaces: %s", e)
            self._set_empty_table_state(self.iface_table, self.tr("Failed to load interfaces"))

    @staticmethod
    def _get_mac_address(iface_name: typing.Any) -> typing.Any:
        """Read MAC address from /sys/class/net/<iface>/address."""
        try:
            with open(f"/sys/class/net/{iface_name}/address", "r") as f:
                return f.read().strip()
        except (OSError, IOError) as e:
            logger.debug("Failed to read MAC address for %s: %s", iface_name, e)
            return "—"

    def _scan_wifi(self: typing.Any) -> typing.Any:
        """Scan for available WiFi networks via nmcli."""
        rows = NetworkUtils.scan_wifi()
        self.wifi_table.clearSpans()
        if not rows:
            self._set_empty_table_state(self.wifi_table, self.tr("No Wi-Fi networks found"))
        else:
            self.wifi_table.setRowCount(len(rows))
            for i, row in enumerate(rows):
                self.wifi_table.setItem(i, 0, self._make_table_item(row[0]))
                self.wifi_table.setItem(i, 1, self._make_table_item(row[1]))
                self.wifi_table.setItem(i, 2, self._make_table_item(row[2]))
                self.wifi_table.setItem(i, 3, self._make_table_item(row[3]))
            normalize = getattr(BaseTab, "ensure_table_row_heights", None)
            if callable(normalize):
                normalize(self.wifi_table)
        self.append_output(self.tr("WiFi scan complete. {} networks found.\n").format(len(rows)))

    def _connect_wifi(self: typing.Any) -> typing.Any:
        """Open a review plan instead of mutating NetworkManager directly."""
        row = self.wifi_table.currentRow()
        if row < 0:
            QMessageBox.warning(self, self.tr("Error"), self.tr("Select a WiFi network first."))
            return
        ssid = self.wifi_table.item(row, 0).text()
        if ssid == "(Hidden)":
            QMessageBox.warning(
                self,
                self.tr("Error"),
                self.tr("Cannot connect to a hidden network from here."),
            )
            return
        self.actionCenterRequested.emit(
            "legacy-ui-manual-review",
            {},
        )
        self.append_output(
            self.tr("Connection review opened for {}. No network change was made.\n").format(ssid)
        )

    def _disconnect_wifi(self: typing.Any) -> typing.Any:
        """Open a review plan instead of mutating NetworkManager directly."""
        self.actionCenterRequested.emit(
            "legacy-ui-manual-review",
            {},
        )
        self.append_output(
            self.tr("Disconnect review opened. No network change was made.\n")
        )

    def _load_vpn(self: typing.Any) -> typing.Any:
        """Load VPN connections from NetworkManager."""
        vpn_rows = NetworkUtils.load_vpn_connections()
        self.vpn_table.clearSpans()
        self.vpn_table.setRowCount(len(vpn_rows))
        for i, (name, conn_type, status) in enumerate(vpn_rows):
            self.vpn_table.setItem(i, 0, self._make_table_item(name))
            self.vpn_table.setItem(i, 1, self._make_table_item(conn_type))
            self.vpn_table.setItem(i, 2, self._make_table_item(status))
        normalize = getattr(BaseTab, "ensure_table_row_heights", None)
        if callable(normalize):
            normalize(self.vpn_table)
        if not vpn_rows:
            self._set_empty_table_state(self.vpn_table, self.tr("No VPN connections configured"))

    # ------------------------------------------------------------------ #
    #  DNS sub-tab
    # ------------------------------------------------------------------ #

    def _detect_current_dns(self: typing.Any) -> typing.Any:
        """Detect and display the current DNS servers."""
        dns_str = NetworkUtils.detect_current_dns()
        if dns_str:
            self.lbl_current_dns.setText(self.tr("Current DNS: {}").format(dns_str))
        else:
            self.lbl_current_dns.setText(self.tr("Current DNS: (DHCP default)"))

    def get_active_connection(self: typing.Any) -> typing.Any:
        """Return the connection name of the active WiFi or Ethernet connection."""
        return NetworkUtils.get_active_connection()

    def apply_dns(self: typing.Any) -> typing.Any:
        """Apply selected DNS provider to active connection."""
        dns_servers = self.dns_combo.currentData()
        conn_name = self.get_active_connection()

        if not conn_name:
            self.network_feedback.set_result(
                "error",
                self.tr("DNS change unavailable"),
                self.tr("Connect to Wi-Fi or Ethernet, then try again."),
            )
            self.network_feedback.show()
            QMessageBox.warning(
                self,
                self.tr("Error"),
                self.tr("No active Wi-Fi or Ethernet connection found."),
            )
            return

        message = self.tr("Resetting DNS to DHCP default...") if dns_servers == "auto" else self.tr("Applying DNS: {}").format(dns_servers)
        self.append_output(message)
        self.actionCenterRequested.emit(
            "configure-network-dns",
            {"connection": str(conn_name), "dns": str(dns_servers)},
        )
        self.network_feedback.set_result(
            "info",
            self.tr("DNS plan ready for review"),
            self.tr("Action Center will show the connection, resolver values, validation, and recovery guidance."),
        )
        self.network_feedback.show()
        self.append_output(self.tr("Review the connection-specific DNS guidance in Action Center.\n"))
        QMessageBox.information(
            self,
            self.tr("Review required"),
            self.tr("DNS changes for '{}' require Action Center review.").format(conn_name),
        )

    def _test_dns(self: typing.Any) -> typing.Any:
        """Test DNS resolution speed."""
        self.network_feedback.set_result(
            "info",
            self.tr("Testing DNS resolution"),
            self.tr("This read-only check does not change resolver settings."),
        )
        self.network_feedback.show()
        self.run_command(
            "bash",
            [
                "-c",
                "echo 'Testing DNS resolution...' && "
                "for domain in google.com github.com fedoraproject.org; do "
                "    start=$(date +%s%N); "
                "    nslookup $domain >/dev/null 2>&1; "
                "    end=$(date +%s%N); "
                "    ms=$(( (end - start) / 1000000 )); "
                '    echo "  $domain: ${ms}ms"; '
                "done",
            ],
            self.tr("Testing DNS resolution speed..."),
        )

    # ------------------------------------------------------------------ #
    #  Privacy sub-tab
    # ------------------------------------------------------------------ #

    def check_mac_status(self: typing.Any) -> typing.Any:
        """Check whether MAC randomization is enabled."""
        config_file = "/etc/NetworkManager/conf.d/00-mac-randomization.conf"
        if os.path.exists(config_file):
            self.lbl_mac_status.setText(self.tr("MAC Randomization: Enabled"))
        else:
            self.lbl_mac_status.setText(self.tr("MAC Randomization: Disabled"))

    def toggle_mac_randomization(self: typing.Any, enable: typing.Any) -> typing.Any:
        """Enable or disable MAC randomization via NetworkManager config."""
        action_id = "enable-mac-randomization" if enable else "disable-mac-randomization"
        self.actionCenterRequested.emit(action_id, {})
        self.network_feedback.set_result(
            "info",
            self.tr("MAC privacy plan ready for review"),
            self.tr("The NetworkManager restart requirement will be shown before Run Plan."),
        )
        self.network_feedback.show()
        QMessageBox.information(
            self,
            self.tr("Review required"),
            self.tr("Persistent MAC randomization changes require Action Center review."),
        )

    def _check_hostname_privacy(self: typing.Any) -> typing.Any:
        """Check if hostname is hidden from DHCP broadcasts."""
        conn = self.get_active_connection()
        if not conn:
            self.lbl_hostname_status.setText(self.tr("Hostname broadcast: no active connection"))
            return
        result = NetworkUtils.check_hostname_privacy(conn)
        if result is True:
            self.lbl_hostname_status.setText(self.tr("Hostname broadcast: Hidden"))
        elif result is False:
            self.lbl_hostname_status.setText(self.tr("Hostname broadcast: Visible"))
        else:
            self.lbl_hostname_status.setText(self.tr("Hostname broadcast: unknown"))

    def _toggle_hostname_privacy(self: typing.Any, hide: typing.Any) -> typing.Any:
        """Hide or show hostname in DHCP requests."""
        conn = self.get_active_connection()
        if not conn:
            self.network_feedback.set_result(
                "error",
                self.tr("Hostname privacy unavailable"),
                self.tr("Connect to a network, then try again."),
            )
            self.network_feedback.show()
            QMessageBox.warning(self, self.tr("Error"), self.tr("No active connection found."))
            return

        self.actionCenterRequested.emit(
            "configure-hostname-privacy",
            {"connection": str(conn), "hidden": bool(hide)},
        )
        self.append_output(self.tr("Review the persistent DHCP hostname policy in Action Center.\n"))
        self.network_feedback.set_result(
            "info",
            self.tr("Hostname privacy plan ready for review"),
            self.tr("No setting has changed yet. Review and run the plan in Action Center."),
        )
        self.network_feedback.show()
        QMessageBox.information(
            self,
            self.tr("Review required"),
            self.tr("Hostname privacy changes require Action Center review."),
        )

    def undo_last(self: typing.Any) -> typing.Any:
        """Show safe recovery guidance for the latest legacy activity."""
        result = self.history.undo_last_action()
        success = bool(getattr(result, "success", result[0] if isinstance(result, tuple) else False))
        message = str(getattr(result, "message", result[1] if isinstance(result, tuple) and len(result) > 1 else ""))
        if success:
            QMessageBox.information(self, self.tr("Recovery"), message)
            self.check_mac_status()
            self._check_hostname_privacy()
            return
        QMessageBox.warning(self, self.tr("Recovery"), message)

    # ------------------------------------------------------------------ #
    #  Monitoring sub-tab
    # ------------------------------------------------------------------ #

    def _refresh_monitoring(self: typing.Any) -> typing.Any:
        """Refresh bandwidth and connection data from NetworkMonitor."""
        try:
            # Bandwidth summary
            summary = NetworkMonitor.get_bandwidth_summary()
            self.lbl_total_sent.setText(self.tr("Total Sent: {}").format(NetworkMonitor.bytes_to_human(summary["total_sent"])))
            self.lbl_total_recv.setText(self.tr("Total Received: {}").format(NetworkMonitor.bytes_to_human(summary["total_recv"])))
            self.lbl_send_rate.setText(self.tr("Upload Rate: {}/s").format(NetworkMonitor.bytes_to_human(summary["total_send_rate"])))
            self.lbl_recv_rate.setText(self.tr("Download Rate: {}/s").format(NetworkMonitor.bytes_to_human(summary["total_recv_rate"])))

            # Per-interface traffic
            interfaces = NetworkMonitor.get_all_interfaces()
            non_lo = [i for i in interfaces if i.type != "loopback"]
            self.traffic_table.clearSpans()
            if not non_lo:
                self._set_empty_table_state(self.traffic_table, self.tr("No network traffic data available"))
            else:
                self.traffic_table.setRowCount(len(non_lo))
                for i, iface in enumerate(non_lo):
                    self.traffic_table.setItem(i, 0, self._make_table_item(iface.name))
                    self.traffic_table.setItem(i, 1, self._make_table_item(iface.type.capitalize()))
                    self.traffic_table.setItem(i, 2, self._make_table_item(iface.bytes_sent_human))
                    self.traffic_table.setItem(i, 3, self._make_table_item(iface.bytes_recv_human))
                    self.traffic_table.setItem(i, 4, self._make_table_item(iface.send_rate_human))
                    self.traffic_table.setItem(i, 5, self._make_table_item(iface.recv_rate_human))
                normalize = getattr(BaseTab, "ensure_table_row_heights", None)
                if callable(normalize):
                    normalize(self.traffic_table)

            # Active connections
            connections = NetworkMonitor.get_active_connections()
            # Show only ESTABLISHED and LISTEN, limit to 100
            filtered = [c for c in connections if c.state in ("ESTABLISHED", "LISTEN")][:100]
            self.conn_table.clearSpans()
            if not filtered:
                self._set_empty_table_state(self.conn_table, self.tr("No active connections"))
            else:
                self.conn_table.setRowCount(len(filtered))
                for i, conn in enumerate(filtered):
                    self.conn_table.setItem(i, 0, self._make_table_item(conn.protocol))
                    self.conn_table.setItem(
                        i,
                        1,
                        self._make_table_item(f"{conn.local_addr}:{conn.local_port}"),
                    )
                    self.conn_table.setItem(
                        i,
                        2,
                        self._make_table_item(f"{conn.remote_addr}:{conn.remote_port}"),
                    )
                    self.conn_table.setItem(i, 3, self._make_table_item(conn.state))
                    self.conn_table.setItem(i, 4, self._make_table_item(str(conn.pid) if conn.pid else "—"))
                    self.conn_table.setItem(i, 5, self._make_table_item(conn.process_name or "—"))
                normalize = getattr(BaseTab, "ensure_table_row_heights", None)
                if callable(normalize):
                    normalize(self.conn_table)
        except (RuntimeError, OSError, ValueError) as e:
            logger.error("Monitoring refresh failed: %s", e)
