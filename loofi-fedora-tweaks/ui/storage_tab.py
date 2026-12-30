"""
Storage Tab — disk information, SMART health, and filesystem management.
Part of v17.0 "Atlas".

Uses StorageManager from utils/storage.py for lsblk, smartctl, df, and fsck.
"""

from core.plugins.metadata import PluginMetadata
from core.product_catalog import plugin_metadata_for_module
from PyQt6.QtCore import QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)
from utils.storage import StorageManager

from ui.base_tab import BaseTab
from ui.components import DetailsDisclosure, PageScaffold
from ui.components.layout import AdaptiveGrid
from ui.design import semantic_color
from ui.operation_worker import OperationControllerQtAdapter


class StorageTab(BaseTab):
    """Storage and disk management tab."""

    actionCenterRequested = pyqtSignal(str, object)

    _METADATA = plugin_metadata_for_module(__name__)

    def metadata(self) -> PluginMetadata:
        return self._METADATA

    def create_widget(self) -> QWidget:
        return self

    def __init__(self):
        super().__init__()
        self._refresh_adapter = OperationControllerQtAdapter(parent=self)
        self._refresh_adapter.finished.connect(self._apply_async_snapshot)
        self._refresh_adapter.failed.connect(self._on_async_refresh_failed)
        self.init_ui()
        QTimer.singleShot(200, self._request_async_refresh)

    def init_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        self.scaffold = PageScaffold(
            self.tr("Storage"),
            self.tr("Disk use, mount points, storage health, and filesystem actions."),
            fluid=True,
        )
        root.addWidget(self.scaffold)
        layout = self.scaffold.content_layout

        # ==================== Disks ====================
        disk_group = QGroupBox(self.tr("Physical Disks"))
        dl_layout = QVBoxLayout()
        disk_group.setLayout(dl_layout)

        self.disk_table = QTableWidget()
        self.disk_table.setColumnCount(5)
        self.disk_table.setHorizontalHeaderLabels(
            [
                self.tr("Device"),
                self.tr("Model"),
                self.tr("Size"),
                self.tr("Type"),
                self.tr("Removable"),
            ]
        )
        self.disk_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        self.disk_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.disk_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.disk_table.setProperty("maxVisibleRows", 3)
        BaseTab.configure_table(self.disk_table)
        self.set_table_empty_state(self.disk_table, self.tr("Loading disks..."))
        self._fit_table_height(self.disk_table, max_visible_rows=3)
        dl_layout.addWidget(self.disk_table)

        disk_btn_layout = QHBoxLayout()
        disk_btn_layout.setSpacing(8)
        btn_smart = QPushButton(self.tr("SMART Health"))
        btn_smart.setAccessibleName(self.tr("Check SMART health"))
        btn_smart.clicked.connect(self._check_smart)
        disk_btn_layout.addWidget(btn_smart)

        self.btn_refresh_disks = QPushButton(self.tr("Refresh"))
        self.btn_refresh_disks.setAccessibleName(self.tr("Refresh disks"))
        self.btn_refresh_disks.clicked.connect(self._request_async_refresh)
        disk_btn_layout.addWidget(self.btn_refresh_disks)
        disk_btn_layout.addStretch(1)
        dl_layout.addLayout(disk_btn_layout)

        layout.addWidget(disk_group)

        # ==================== Partitions & Mount Points ====================
        mount_group = QGroupBox(self.tr("Mount Points"))
        ml_layout = QVBoxLayout()
        mount_group.setLayout(ml_layout)

        self.mount_table = QTableWidget()
        self.mount_table.setColumnCount(6)
        self.mount_table.setHorizontalHeaderLabels(
            [
                self.tr("Device"),
                self.tr("Mount Point"),
                self.tr("Filesystem"),
                self.tr("Size"),
                self.tr("Used"),
                self.tr("Usage"),
            ]
        )
        self.mount_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.Stretch
        )
        self.mount_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.mount_table.setProperty("maxVisibleRows", 3)
        BaseTab.configure_table(self.mount_table)
        self.set_table_empty_state(self.mount_table, self.tr("Loading mount points..."))
        self._fit_table_height(self.mount_table, max_visible_rows=3)
        ml_layout.addWidget(self.mount_table)

        layout.addWidget(mount_group)

        # ==================== Actions & SMART Details ====================
        lower_grid = AdaptiveGrid(min_column_width=340, column_breakpoints=((0, 1), (780, 2)))
        action_group = QGroupBox(self.tr("Actions"))
        al_layout = QHBoxLayout()
        al_layout.setSpacing(8)
        action_group.setLayout(al_layout)

        btn_trim = QPushButton(self.tr("Review SSD Trim"))
        btn_trim.setAccessibleName(self.tr("Review SSD Trim in Action Center"))
        btn_trim.clicked.connect(self._trim_ssd)
        al_layout.addWidget(btn_trim)

        btn_fsck = QPushButton(self.tr("Check Filesystem"))
        btn_fsck.setAccessibleName(self.tr("Check filesystem"))
        btn_fsck.clicked.connect(self._check_filesystem)
        al_layout.addWidget(btn_fsck)
        al_layout.addStretch(1)

        lower_grid.add_card(action_group)

        # ==================== SMART Details ====================
        smart_group = QGroupBox(self.tr("SMART Health Details"))
        sl_layout = QGridLayout()
        smart_group.setLayout(sl_layout)

        self.lbl_smart_model = QLabel("—")
        sl_layout.addWidget(QLabel(self.tr("Model:")), 0, 0)
        sl_layout.addWidget(self.lbl_smart_model, 0, 1)

        self.lbl_smart_serial = QLabel("—")
        sl_layout.addWidget(QLabel(self.tr("Serial:")), 0, 2)
        sl_layout.addWidget(self.lbl_smart_serial, 0, 3)

        self.lbl_smart_health = QLabel("—")
        self.lbl_smart_health.setObjectName("storageSmartHealth")
        sl_layout.addWidget(QLabel(self.tr("Health:")), 1, 0)
        sl_layout.addWidget(self.lbl_smart_health, 1, 1)

        self.lbl_smart_temp = QLabel("—")
        sl_layout.addWidget(QLabel(self.tr("Temperature:")), 1, 2)
        sl_layout.addWidget(self.lbl_smart_temp, 1, 3)

        self.lbl_smart_hours = QLabel("—")
        sl_layout.addWidget(QLabel(self.tr("Power-On Hours:")), 2, 0)
        sl_layout.addWidget(self.lbl_smart_hours, 2, 1)

        self.lbl_smart_realloc = QLabel("—")
        self.lbl_smart_realloc.setObjectName("storageSmartRealloc")
        sl_layout.addWidget(QLabel(self.tr("Reallocated Sectors:")), 2, 2)
        sl_layout.addWidget(self.lbl_smart_realloc, 2, 3)

        lower_grid.add_card(smart_group)
        layout.addWidget(lower_grid)

        # Output area from BaseTab inside collapsible disclosure
        self.output_disclosure = DetailsDisclosure(summary=self.tr("Show command output"))
        self.output_disclosure.add_widget(self.output_area)
        layout.addWidget(self.output_disclosure)
        layout.addStretch()

    # ============================================================
    # Actions
    # ============================================================

    @staticmethod
    def _fit_table_height(table: QTableWidget, max_visible_rows: int = 3) -> None:
        """Fit table height to current rows, capped to a visible row limit."""
        if max_visible_rows < 1:
            max_visible_rows = 1

        header = table.horizontalHeader()
        vertical_header = table.verticalHeader()

        row_height = (
            vertical_header.defaultSectionSize()
            if vertical_header is not None
            else max(36, table.fontMetrics().height() + 14)
        )
        header_height = header.height() if header is not None else 0
        frame = table.frameWidth() * 2
        h_scroll = table.horizontalScrollBar()
        scroll_h = h_scroll.sizeHint().height() if h_scroll is not None else 0

        rows = max(1, table.rowCount())
        visible_rows = min(rows, max_visible_rows)
        table_height = (
            header_height + (row_height * visible_rows) + frame + scroll_h + 8
        )

        table.setFixedHeight(table_height)

    def _request_async_refresh(self) -> None:
        """Refresh disk and mount observations off the Qt main thread."""
        if self._refresh_adapter.busy:
            return
        self.btn_refresh_disks.setEnabled(False)
        self._refresh_adapter.start(
            lambda: (StorageManager.list_disks(), StorageManager.list_mounts())
        )

    def _apply_async_snapshot(self, payload: object) -> None:
        self.btn_refresh_disks.setEnabled(True)
        if not isinstance(payload, tuple) or len(payload) != 2:
            return
        disks, mounts = payload
        self._render_disks(disks)
        self._render_mounts(mounts)

    def _on_async_refresh_failed(self, message: str) -> None:
        self.btn_refresh_disks.setEnabled(True)
        self.append_output(f"Error refreshing storage: {message}\n")

    def request_stop(self) -> None:
        """Cancel any active storage inspection worker."""
        self._refresh_adapter.cancel()

    def cleanup(self, timeout_ms: int = 1000) -> bool:
        """Wait briefly for storage workers on shutdown."""
        return bool(self._refresh_adapter.close(timeout_ms))

    def _refresh_all(self):
        """Refresh disk and mount tables."""
        self._refresh_disks()
        self._refresh_mounts()

    def _render_disks(self, disks: list) -> None:
        self.disk_table.clearSpans()
        self.disk_table.setRowCount(0)

        if not disks:
            self.set_table_empty_state(
                self.disk_table, self.tr("No disks detected")
            )
            self._fit_table_height(self.disk_table, max_visible_rows=3)
            return

        for disk in disks:
            row = self.disk_table.rowCount()
            self.disk_table.insertRow(row)
            self.disk_table.setItem(row, 0, self.make_table_item(disk.path))
            self.disk_table.setItem(row, 1, self.make_table_item(disk.model or "—"))
            self.disk_table.setItem(row, 2, self.make_table_item(disk.size))
            self.disk_table.setItem(
                row,
                3,
                self.make_table_item("NVMe" if "nvme" in disk.name else "SATA/USB"),
            )
            self.disk_table.setItem(
                row, 4, self.make_table_item("Yes" if disk.rm else "No")
            )
        normalize = getattr(BaseTab, "ensure_table_row_heights", None)
        if callable(normalize):
            normalize(self.disk_table)
        self._fit_table_height(self.disk_table, max_visible_rows=3)

    def _refresh_disks(self):
        """Refresh physical disk table."""
        try:
            disks = StorageManager.list_disks()
            self._render_disks(disks)
        except (RuntimeError, OSError, ValueError) as exc:
            self.set_table_empty_state(
                self.disk_table,
                self.tr("Failed to load disks"),
                color=semantic_color("error"),
            )
            self._fit_table_height(self.disk_table, max_visible_rows=3)
            self.append_output(f"Error listing disks: {exc}\n")

    def _render_mounts(self, mounts: list) -> None:
        self.mount_table.clearSpans()
        self.mount_table.setRowCount(0)

        if not mounts:
            self.set_table_empty_state(
                self.mount_table, self.tr("No mount points found")
            )
            self._fit_table_height(self.mount_table, max_visible_rows=3)
            return

        for mount in mounts:
            row = self.mount_table.rowCount()
            self.mount_table.insertRow(row)
            self.mount_table.setItem(row, 0, self.make_table_item(mount.source))
            self.mount_table.setItem(row, 1, self.make_table_item(mount.target))
            self.mount_table.setItem(row, 2, self.make_table_item(mount.fstype))
            self.mount_table.setItem(row, 3, self.make_table_item(mount.size))
            self.mount_table.setItem(row, 4, self.make_table_item(mount.used))
            self.mount_table.setItem(
                row, 5, self.make_table_item(mount.use_percent)
            )
        normalize = getattr(BaseTab, "ensure_table_row_heights", None)
        if callable(normalize):
            normalize(self.mount_table)
        self._fit_table_height(self.mount_table, max_visible_rows=3)

    def _refresh_mounts(self):
        """Refresh mount point table."""
        try:
            mounts = StorageManager.list_mounts()
            self._render_mounts(mounts)
        except (RuntimeError, OSError, ValueError) as exc:
            self.set_table_empty_state(
                self.mount_table,
                self.tr("Failed to load mount points"),
                color=semantic_color("error"),
            )
            self._fit_table_height(self.mount_table, max_visible_rows=3)
            self.append_output(f"Error listing mounts: {exc}\n")

    def _check_smart(self):
        """Check SMART health for selected disk."""
        row = self.disk_table.currentRow()
        if row < 0:
            QMessageBox.warning(
                self,
                self.tr("No Selection"),
                self.tr("Select a disk to check SMART health."),
            )
            return

        device = self.disk_table.item(row, 0).text()
        self.append_output(f"Checking SMART for {device}...\n")

        try:
            health = StorageManager.get_smart_health(device)
            self.lbl_smart_model.setText(health.model or "—")
            self.lbl_smart_serial.setText(health.serial or "—")

            if health.health_passed:
                self.lbl_smart_health.setText(self.tr("Passed"))
                self.lbl_smart_health.setProperty("smartState", "passed")
            else:
                self.lbl_smart_health.setText(self.tr("Failed"))
                self.lbl_smart_health.setProperty("smartState", "failed")
            if self.lbl_smart_health.style() is not None:
                self.lbl_smart_health.style().unpolish(self.lbl_smart_health)
                self.lbl_smart_health.style().polish(self.lbl_smart_health)

            self.lbl_smart_temp.setText(
                f"{health.temperature_c}°C" if health.temperature_c else "—"
            )
            self.lbl_smart_hours.setText(
                f"{health.power_on_hours:,}" if health.power_on_hours else "—"
            )

            realloc = health.reallocated_sectors
            self.lbl_smart_realloc.setText(str(realloc))
            if realloc > 0:
                self.lbl_smart_realloc.setProperty("reallocState", "warning")
            else:
                self.lbl_smart_realloc.setProperty("reallocState", "ok")
            if self.lbl_smart_realloc.style() is not None:
                self.lbl_smart_realloc.style().unpolish(self.lbl_smart_realloc)
                self.lbl_smart_realloc.style().polish(self.lbl_smart_realloc)

            self.append_output(f"SMART check complete for {device}\n")
        except (RuntimeError, OSError, ValueError) as exc:
            self.append_output(f"SMART error: {exc}\n")

    def _trim_ssd(self):
        """Open the existing v14 trim plan without planning or executing it."""
        self.actionCenterRequested.emit("fstrim-all", {})

    def _check_filesystem(self):
        """Check filesystem on selected mount."""
        row = self.mount_table.currentRow()
        if row < 0:
            QMessageBox.warning(
                self, self.tr("No Selection"), self.tr("Select a mount point to check.")
            )
            return

        device = self.mount_table.item(row, 0).text()
        target = self.mount_table.item(row, 1).text()

        QMessageBox.information(
            self,
            self.tr("Filesystem Check"),
            self.tr(
                "Running read-only check on %1 (%2).\n"
                "For a full repair, unmount first."
            )
            .replace("%1", device)
            .replace("%2", target),
        )

        self.append_output(f"Checking {device}...\n")
        try:
            result = StorageManager.check_filesystem(device)
            status = self.tr("Completed") if result.success else self.tr("Warning")
            self.append_output(f"{status}: {result.message}\n")
        except (RuntimeError, OSError, ValueError) as exc:
            self.append_output(f"Check error: {exc}\n")
