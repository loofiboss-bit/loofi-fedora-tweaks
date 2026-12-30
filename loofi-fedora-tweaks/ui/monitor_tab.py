"""
Monitor Tab - Consolidated tab merging Performance and Processes.
Part of v11.0 "Aurora Update".

Uses a route-owned stack to preserve all features from the original
PerformanceTab and ProcessesTab without duplicating shell navigation.

Does NOT inherit BaseTab because both sub-tabs have their own
refresh timers and custom rendering logic rather than CommandRunner
based execution.
"""

import typing

import getpass
import os
from collections import deque
from time import monotonic

from core.plugins.interface import PluginInterface
from core.plugins.metadata import PluginMetadata
from core.product_catalog import plugin_metadata_for_module
from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (
    QComboBox,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)
from services.system import ProcessManager
from utils.log import get_logger
from utils.performance import PerformanceCollector

from ui.monitor_sampling import PerformanceSamplingMixin, ProcessSamplingMixin
from ui.components.layout import PageScaffold
from ui.shared_states import ResultBanner
from ui.design import semantic_qcolor

logger = get_logger(__name__)

if not hasattr(os, "getuid"):

    def _getuid_unavailable() -> int:
        raise OSError("getuid not available")

    os.getuid = _getuid_unavailable  # type: ignore[attr-defined]


# ---------------------------------------------------------------------------
# Performance graph widgets
# ---------------------------------------------------------------------------


class MiniGraph(QWidget):
    """Compact area-chart widget that draws a filled line graph.

    Stores the last 60 values and renders them as a smooth area chart
    using QPainter.  Designed for embedding inside performance cards.
    """

    MAX_POINTS = 60

    def __init__(self: typing.Any, color_role: str, parent: typing.Any = None) -> None:
        super().__init__(parent)
        self._color_role = color_role
        self._values: deque = deque(maxlen=self.MAX_POINTS)
        self._max_value: float = 100.0
        self.setFixedHeight(80)
        self.setMinimumWidth(200)

    def set_max_value(self: typing.Any, max_val: float) -> typing.Any:
        """Set the maximum expected value for Y-axis scaling."""
        self._max_value = max(max_val, 1.0)

    def add_value(self: typing.Any, value: float) -> typing.Any:
        """Append a new data point and trigger a repaint."""
        self._values.append(value)
        self.update()

    def paintEvent(self: typing.Any, event: typing.Any) -> typing.Any:
        """Draw the area chart with gradient fill."""
        if not self._values:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width()
        h = self.height()

        # Background
        painter.fillRect(0, 0, w, h, semantic_qcolor("surface"))

        # Subtle horizontal grid lines
        grid_pen = QPen(semantic_qcolor("border"))
        grid_pen.setWidth(1)
        painter.setPen(grid_pen)
        for i in range(1, 4):
            y = int(h * i / 4)
            painter.drawLine(0, y, w, y)

        values = list(self._values)
        count = len(values)
        color = semantic_qcolor(self._color_role)
        if count < 2:
            # Single point: draw a horizontal line at that value
            y_pos = h - (values[0] / self._max_value) * h
            y_pos = max(0, min(h, y_pos))
            line_pen = QPen(color)
            line_pen.setWidth(2)
            painter.setPen(line_pen)
            painter.drawLine(0, int(y_pos), w, int(y_pos))
            painter.end()
            return

        # Build the path for the line
        step = w / (self.MAX_POINTS - 1)
        x_offset = (self.MAX_POINTS - count) * step

        path = QPainterPath()
        fill_path = QPainterPath()

        for i, val in enumerate(values):
            clamped = max(0.0, min(val, self._max_value))
            x = x_offset + i * step
            y = h - (clamped / self._max_value) * (h - 4)  # 4px top padding
            y = max(2, min(h - 2, y))
            if i == 0:
                path.moveTo(x, y)
                fill_path.moveTo(x, h)
                fill_path.lineTo(x, y)
            else:
                path.lineTo(x, y)
                fill_path.lineTo(x, y)

        # Close fill path along the bottom
        last_x = x_offset + (count - 1) * step
        fill_path.lineTo(last_x, h)
        fill_path.closeSubpath()

        # Gradient fill under the line
        gradient = QLinearGradient(0, 0, 0, h)
        fill_color = QColor(color)
        fill_color.setAlpha(80)
        gradient.setColorAt(0.0, fill_color)
        fill_color_bottom = QColor(color)
        fill_color_bottom.setAlpha(10)
        gradient.setColorAt(1.0, fill_color_bottom)
        painter.setBrush(gradient)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawPath(fill_path)

        # Draw the line itself
        line_pen = QPen(color)
        line_pen.setWidth(2)
        painter.setPen(line_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)

        painter.end()


class DualMiniGraph(QWidget):
    """Area-chart widget that draws two overlapping line graphs.

    Used for network (send/recv) and disk (read/write) where two
    metrics need to be shown on the same axes.
    """

    MAX_POINTS = 60

    def __init__(self: typing.Any, color_role_a: str, color_role_b: str, parent: typing.Any = None) -> None:
        super().__init__(parent)
        self._color_role_a = color_role_a
        self._color_role_b = color_role_b
        self._values_a: deque = deque(maxlen=self.MAX_POINTS)
        self._values_b: deque = deque(maxlen=self.MAX_POINTS)
        self._max_value: float = 1024.0  # Auto-scales
        self.setFixedHeight(80)
        self.setMinimumWidth(200)

    def add_values(self: typing.Any, value_a: float, value_b: float) -> typing.Any:
        """Append data points for both series and trigger repaint."""
        self._values_a.append(value_a)
        self._values_b.append(value_b)
        # Auto-scale: use the max of recent values with a floor
        all_vals = list(self._values_a) + list(self._values_b)
        if all_vals:
            peak = max(all_vals)
            self._max_value = max(peak * 1.2, 1024.0)
        self.update()

    def _draw_series(self: typing.Any, painter: QPainter, values: list, color: QColor, w: int, h: int) -> typing.Any:
        """Draw a single series as a filled area chart."""
        count = len(values)
        if count < 2:
            return

        step = w / (self.MAX_POINTS - 1)
        x_offset = (self.MAX_POINTS - count) * step

        path = QPainterPath()
        fill_path = QPainterPath()

        for i, val in enumerate(values):
            clamped = max(0.0, min(val, self._max_value))
            x = x_offset + i * step
            y = h - (clamped / self._max_value) * (h - 4)
            y = max(2, min(h - 2, y))
            if i == 0:
                path.moveTo(x, y)
                fill_path.moveTo(x, h)
                fill_path.lineTo(x, y)
            else:
                path.lineTo(x, y)
                fill_path.lineTo(x, y)

        last_x = x_offset + (count - 1) * step
        fill_path.lineTo(last_x, h)
        fill_path.closeSubpath()

        # Gradient fill
        gradient = QLinearGradient(0, 0, 0, h)
        fill_color = QColor(color)
        fill_color.setAlpha(50)
        gradient.setColorAt(0.0, fill_color)
        fill_color_bottom = QColor(color)
        fill_color_bottom.setAlpha(5)
        gradient.setColorAt(1.0, fill_color_bottom)
        painter.setBrush(gradient)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawPath(fill_path)

        # Line
        line_pen = QPen(color)
        line_pen.setWidth(2)
        painter.setPen(line_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)

    def paintEvent(self: typing.Any, event: typing.Any) -> typing.Any:
        """Draw both series overlapping."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width()
        h = self.height()

        # Background
        painter.fillRect(0, 0, w, h, semantic_qcolor("surface"))

        # Grid lines
        grid_pen = QPen(semantic_qcolor("border"))
        grid_pen.setWidth(1)
        painter.setPen(grid_pen)
        for i in range(1, 4):
            y = int(h * i / 4)
            painter.drawLine(0, y, w, y)

        # Draw series B first (behind), then A (in front)
        self._draw_series(
            painter,
            list(self._values_b),
            semantic_qcolor(self._color_role_b),
            w,
            h,
        )
        self._draw_series(
            painter,
            list(self._values_a),
            semantic_qcolor(self._color_role_a),
            w,
            h,
        )

        painter.end()


class _CoreBar(QWidget):
    """Tiny vertical bar representing a single CPU core's usage.

    Drawn as a small coloured rectangle whose fill height reflects
    the core's current utilisation percentage.
    """

    def __init__(self: typing.Any, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._value: float = 0.0
        self.setFixedHeight(24)
        self.setMinimumWidth(6)
        self.setMaximumWidth(20)

    def set_value(self: typing.Any, percent: float) -> typing.Any:
        """Set core usage percentage (0-100) and repaint."""
        self._value = max(0.0, min(100.0, percent))
        self.update()

    def paintEvent(self: typing.Any, event: typing.Any) -> typing.Any:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width()
        h = self.height()

        # Background slot
        painter.fillRect(0, 0, w, h, semantic_qcolor("surface"))

        # Filled portion from bottom
        fill_h = int(h * self._value / 100.0)
        if fill_h > 0:
            if self._value < 60:
                color = semantic_qcolor("success")
            elif self._value < 85:
                color = semantic_qcolor("warning")
            else:
                color = semantic_qcolor("error")
            painter.fillRect(0, h - fill_h, w, fill_h, color)

        painter.end()


# ---------------------------------------------------------------------------
# Sub-tab: Performance
# ---------------------------------------------------------------------------


class _PerformanceSubTab(QWidget, PerformanceSamplingMixin):
    """Sub-tab with live performance graphs.

    Preserves every feature from the original PerformanceTab:
    - Real-time CPU usage graph with per-core bars
    - Memory usage graph with used/total labels
    - Network I/O dual-line graph (send/recv)
    - Disk I/O dual-line graph (read/write)
    - 1-second QTimer refresh cycle
    """

    workerStopped = pyqtSignal()

    def __init__(self: typing.Any) -> None:
        super().__init__()
        self._dashboard_controller = None
        self._stopping = False
        self._shared_times: dict[str, float | None] = {}
        self.collector = PerformanceCollector()
        self._slow_worker = None
        self._slow_action_link = None
        self.init_ui()

        # Collection timer - fires every 1000ms
        self.refresh_timer = QTimer()
        self.refresh_timer.timeout.connect(self._on_tick)
        self._has_baseline = False

    @staticmethod
    def _bytes_to_human(value):
        return PerformanceCollector.bytes_to_human(value)

    def set_active(self: typing.Any, active: bool) -> None:
        controller = self.__dict__.get("_dashboard_controller")
        if controller is not None:
            self.refresh_timer.stop()
            controller.set_consumer_active("monitor", active)
            return
        if active:
            if not self._has_baseline:
                self.collector.collect_all()
                self._has_baseline = True
            if not self.refresh_timer.isActive():
                self.refresh_timer.start(1000)
        elif self.refresh_timer.isActive():
            self.refresh_timer.stop()

    def init_ui(self: typing.Any) -> typing.Any:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        self.scaffold = PageScaffold(
            self.tr("Performance"),
            self.tr("Current resource use and performance diagnostics."),
            fluid=True,
        )
        root.addWidget(self.scaffold)
        layout = self.scaffold.content_layout
        layout.setSpacing(20)

        slow_group = QGroupBox(self.tr("Diagnose a Slow System"))
        slow_layout = QVBoxLayout(slow_group)
        slow_intro = QLabel(
            self.tr("Capture one bounded, read-only snapshot of CPU, memory, storage, top processes, failed services, and recurring health signals.")
        )
        slow_intro.setWordWrap(True)
        slow_layout.addWidget(slow_intro)
        self.slow_result = ResultBanner(
            self.tr("Slow-system analysis"),
            self.tr("Run an analysis while the slowdown is happening."),
        )
        self.slow_summary = self.slow_result.message_label
        self.slow_summary.setAccessibleName(self.tr("Slow system summary"))
        slow_layout.addWidget(self.slow_result)
        slow_button_row = QHBoxLayout()
        self.slow_analyze_button = QPushButton(self.tr("Analyze Slow System"))
        self.slow_analyze_button.clicked.connect(self._analyze_slow_system)
        slow_button_row.addWidget(self.slow_analyze_button)
        self.slow_action_button = QPushButton(self.tr("Review Failed Service in Action Center"))
        self.slow_action_button.clicked.connect(self._open_slow_action)
        self.slow_action_button.hide()
        slow_button_row.addWidget(self.slow_action_button)
        slow_button_row.addStretch()
        slow_layout.addLayout(slow_button_row)
        layout.addWidget(slow_group)

        # 2x2 Grid of performance cards
        grid = QGridLayout()
        grid.setSpacing(20)

        cpu_card = self._create_cpu_card()
        grid.addWidget(cpu_card, 0, 0)

        memory_card = self._create_memory_card()
        grid.addWidget(memory_card, 0, 1)

        network_card = self._create_network_card()
        grid.addWidget(network_card, 1, 0)

        disk_card = self._create_disk_card()
        grid.addWidget(disk_card, 1, 1)

        layout.addLayout(grid)
        layout.addStretch()

    def _analyze_slow_system(self: typing.Any) -> None:
        if self._slow_worker is not None or self.__dict__.get("_stopping", False):
            return
        from PyQt6.QtCore import QThread, pyqtSignal
        from core.workflows import SlowSystemService

        class _SlowSystemWorker(QThread):
            resultReady = pyqtSignal(object)
            failed = pyqtSignal(str)

            def run(worker_self: typing.Any) -> None:
                try:
                    worker_self.resultReady.emit(SlowSystemService().collect())
                except (OSError, RuntimeError, ValueError, TypeError) as exc:
                    worker_self.failed.emit(str(exc))

        self.slow_analyze_button.setEnabled(False)
        self.slow_result.set_result(
            "info",
            self.tr("Collecting system snapshot"),
            self.tr("Collecting a bounded read-only snapshot…"),
        )
        worker = _SlowSystemWorker(self)
        worker.resultReady.connect(self._show_slow_summary)
        worker.failed.connect(self._show_slow_error)
        worker.finished.connect(self._clear_slow_worker)
        self._slow_worker = worker
        worker.start()

    def _show_slow_summary(self: typing.Any, summary: typing.Any) -> None:
        snapshot = summary.snapshot
        metrics = self.tr("CPU: %s · Memory: %s · Storage: %s · I/O wait: %s") % (
            self._percent(snapshot.cpu_percent),
            self._percent(snapshot.memory_percent),
            self._percent(snapshot.storage_percent),
            self._percent(snapshot.io_wait_percent),
        )
        processes = ", ".join(f"{item.name} ({item.cpu_percent:.1f}% CPU)" for item in snapshot.top_processes[:3]) or self.tr("none available")
        steps = "\n".join(f"• {step}" for step in summary.next_steps)
        result_text = f"{summary.bottleneck}\n{summary.explanation}\n{metrics}\n{self.tr('Top processes')}: {processes}\n{steps}"
        self.slow_result.set_result(
            "warning" if summary.action_center_link is not None else "success",
            self.tr("Slow-system analysis complete"),
            result_text,
        )
        self._slow_action_link = summary.action_center_link
        self.slow_action_button.setVisible(summary.action_center_link is not None)
        if summary.action_center_link is not None:
            self.slow_action_button.setText(summary.action_center_link.label)

    def _show_slow_error(self: typing.Any, message: str) -> None:
        self.slow_result.set_result(
            "error",
            self.tr("Slow-system analysis failed"),
            str(message),
        )
        self._slow_action_link = None
        self.slow_action_button.hide()

    def _clear_slow_worker(self: typing.Any) -> None:
        worker = self._slow_worker
        self._slow_worker = None
        self.slow_analyze_button.setEnabled(not self.__dict__.get("_stopping", False))
        if worker is not None:
            worker.deleteLater()
        self.workerStopped.emit()

    def _open_slow_action(self: typing.Any) -> None:
        link = self._slow_action_link
        main_window = self.window() if hasattr(self, "window") else None
        switch = getattr(main_window, "switch_to_route", None)
        preselect = getattr(main_window, "_preselect_action_center", None)
        if link is None or not callable(switch) or not switch(link.route_id):
            return
        if callable(preselect):
            preselect(link.action_id, dict(link.parameters))

    @staticmethod
    def _percent(value: typing.Any) -> str:
        return "—" if value is None else f"{float(value):.0f}%"

    # ==================== CARD BUILDERS ====================

    def _create_card(self: typing.Any, title: str) -> QGroupBox:
        """Create a text-labelled performance card."""
        card = QGroupBox(title)
        card.setObjectName("monitorCard")
        return typing.cast(QGroupBox, card)

    def _create_cpu_card(self: typing.Any) -> QGroupBox:
        """Build the CPU usage card with graph and labels."""
        card = self._create_card(self.tr("CPU Usage"))
        card_layout = QVBoxLayout(card)

        self.cpu_graph = MiniGraph("success")
        self.cpu_graph.setAccessibleName(self.tr("CPU history in percent"))
        self.cpu_graph.set_max_value(100.0)
        card_layout.addWidget(self.cpu_graph)

        # Per-core bar container
        self.cpu_core_layout = QHBoxLayout()
        self.cpu_core_layout.setSpacing(2)
        self.cpu_core_bars: list = []
        card_layout.addLayout(self.cpu_core_layout)

        self.lbl_cpu = QLabel(self.tr("CPU: --% | Cores: --"))
        self.lbl_cpu.setObjectName("monitorCpuLabel")
        card_layout.addWidget(self.lbl_cpu)

        return typing.cast(QGroupBox, card)

    def _create_memory_card(self: typing.Any) -> QGroupBox:
        """Build the memory usage card with graph and labels."""
        card = self._create_card(self.tr("Memory Usage"))
        card_layout = QVBoxLayout(card)

        self.mem_graph = MiniGraph("accent")
        self.mem_graph.setAccessibleName(self.tr("Memory history in percent"))
        self.mem_graph.set_max_value(100.0)
        card_layout.addWidget(self.mem_graph)

        self.lbl_mem = QLabel(self.tr("Memory: --% | --/--"))
        self.lbl_mem.setObjectName("monitorMemLabel")
        card_layout.addWidget(self.lbl_mem)

        return typing.cast(QGroupBox, card)

    def _create_network_card(self: typing.Any) -> QGroupBox:
        """Build the network I/O card with dual-line graph and labels."""
        card = self._create_card(self.tr("Network I/O"))
        card_layout = QVBoxLayout(card)

        self.net_graph = DualMiniGraph("accent", "focus")
        card_layout.addWidget(self.net_graph)

        # Legend
        legend_layout = QHBoxLayout()
        recv_dot = QLabel("\u25cf")
        recv_dot.setObjectName("monitorNetRecvDot")
        legend_layout.addWidget(recv_dot)
        legend_layout.addWidget(QLabel(self.tr("Recv")))
        send_dot = QLabel("\u25cf")
        send_dot.setObjectName("monitorNetSendDot")
        legend_layout.addWidget(send_dot)
        legend_layout.addWidget(QLabel(self.tr("Send")))
        legend_layout.addStretch()
        card_layout.addLayout(legend_layout)

        self.lbl_net = QLabel(self.tr("Net: -- | --"))
        self.lbl_net.setObjectName("monitorNetLabel")
        card_layout.addWidget(self.lbl_net)

        return typing.cast(QGroupBox, card)

    def _create_disk_card(self: typing.Any) -> QGroupBox:
        """Build the disk I/O card with dual-line graph and labels."""
        card = self._create_card(self.tr("Disk I/O"))
        card_layout = QVBoxLayout(card)

        self.disk_graph = DualMiniGraph("warning", "warning_text")
        card_layout.addWidget(self.disk_graph)

        # Legend
        legend_layout = QHBoxLayout()
        read_dot = QLabel("\u25cf")
        read_dot.setObjectName("monitorDiskReadDot")
        legend_layout.addWidget(read_dot)
        legend_layout.addWidget(QLabel(self.tr("Read")))
        write_dot = QLabel("\u25cf")
        write_dot.setObjectName("monitorDiskWriteDot")
        legend_layout.addWidget(write_dot)
        legend_layout.addWidget(QLabel(self.tr("Write")))
        legend_layout.addStretch()
        card_layout.addLayout(legend_layout)

        self.lbl_disk = QLabel(self.tr("Disk: -- | --"))
        self.lbl_disk.setObjectName("monitorDiskLabel")
        card_layout.addWidget(self.lbl_disk)

        return typing.cast(QGroupBox, card)

    # ==================== PER-CORE BARS ====================

    def _ensure_core_bars(self: typing.Any, core_count: int) -> typing.Any:
        """Create per-core bar widgets if not yet initialised."""
        if len(self.cpu_core_bars) == core_count:
            return

        for bar in self.cpu_core_bars:
            bar.setParent(None)
            bar.deleteLater()
        self.cpu_core_bars.clear()

        for i in range(core_count):
            bar = _CoreBar()
            self.cpu_core_layout.addWidget(bar)
            self.cpu_core_bars.append(bar)

    # ==================== TIMER CALLBACK ====================

    def _on_tick(self: typing.Any) -> typing.Any:
        """Called every second to collect metrics and update graphs."""
        if self.__dict__.get("_dashboard_controller") is not None:
            return
        results = self.collector.collect_all()

        # --- CPU ---
        cpu_sample = results.get("cpu")
        if cpu_sample is not None:
            self.cpu_graph.add_value(cpu_sample.percent)
            core_count = len(cpu_sample.per_core)
            self._ensure_core_bars(core_count)
            for i, pct in enumerate(cpu_sample.per_core):
                if i < len(self.cpu_core_bars):
                    self.cpu_core_bars[i].set_value(pct)
            self.lbl_cpu.setText(self.tr("CPU: {pct}% | Cores: {cores}").format(pct=cpu_sample.percent, cores=core_count))

        # --- Memory ---
        mem_sample = results.get("memory")
        if mem_sample is not None:
            self.mem_graph.add_value(mem_sample.percent)
            used_h = PerformanceCollector.bytes_to_human(mem_sample.used_bytes)
            total_h = PerformanceCollector.bytes_to_human(mem_sample.total_bytes)
            self.lbl_mem.setText(self.tr("Memory: {pct}% | {used}/{total}").format(pct=mem_sample.percent, used=used_h, total=total_h))

        # --- Network ---
        net_sample = results.get("network")
        if net_sample is not None:
            self.net_graph.add_values(net_sample.recv_rate, net_sample.send_rate)
            recv_h = PerformanceCollector.bytes_to_human(int(net_sample.recv_rate))
            send_h = PerformanceCollector.bytes_to_human(int(net_sample.send_rate))
            self.lbl_net.setText(self.tr("Recv: {recv}/s | Send: {send}/s").format(recv=recv_h, send=send_h))

        # --- Disk I/O ---
        disk_sample = results.get("disk_io")
        if disk_sample is not None:
            self.disk_graph.add_values(disk_sample.read_rate, disk_sample.write_rate)
            read_h = PerformanceCollector.bytes_to_human(int(disk_sample.read_rate))
            write_h = PerformanceCollector.bytes_to_human(int(disk_sample.write_rate))
            self.lbl_disk.setText(self.tr("Read: {read}/s | Write: {write}/s").format(read=read_h, write=write_h))


# ---------------------------------------------------------------------------
# Sub-tab: Processes
# ---------------------------------------------------------------------------


class _ProcessesSubTab(QWidget, ProcessSamplingMixin):
    """Sub-tab with real-time process table and management controls.

    Preserves every feature from the original ProcessesTab:
    - Process table with PID, Name, User, CPU%, Memory%, Memory, State, Nice
    - Sort by CPU / Memory / Name / PID
    - My Processes filter toggle
    - Auto-refresh (3-second timer)
    - Right-click context menu: Kill (SIGTERM), Force Kill (SIGKILL), Renice
    - Summary bar with total / running / sleeping / zombie counts
    - Catppuccin Mocha colour coding (zombies red, high-CPU yellow)
    """

    workerStopped = pyqtSignal()

    def __init__(self: typing.Any) -> None:
        super().__init__()
        self._async_refresh = True
        self._active = False
        self._closed = False
        self._generation = 0
        self._process_worker = None
        self._process_baseline = False
        self._cached_processes = None
        self._show_all = True  # True = all processes, False = my only
        self._current_sort = "cpu"
        self._current_user = self._get_current_username()
        self.init_ui()

        # Auto-refresh timer (3 seconds)
        self.refresh_timer = QTimer(self)
        self.refresh_timer.timeout.connect(self.refresh_processes)
        self._has_loaded = False

    @staticmethod
    def _process_manager():
        return ProcessManager

    @staticmethod
    def _get_current_username() -> str:
        """Get the current user's username."""
        try:
            return os.getlogin()
        except OSError:
            try:
                import pwd

                getuid = getattr(os, "getuid", None)
                getpwuid = getattr(pwd, "getpwuid", None)
                if callable(getuid) and callable(getpwuid):
                    pw_entry = getpwuid(getuid())
                    username = getattr(pw_entry, "pw_name", None)
                    if isinstance(username, str) and username:
                        return username
            except (ImportError, OSError, KeyError):
                pass

            return getpass.getuser()

    def init_ui(self: typing.Any) -> typing.Any:
        """Initialise the UI components."""
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        self.scaffold = PageScaffold(
            self.tr("Processes"),
            self.tr("Inspect running processes and process resource use."),
            fluid=True,
        )
        root.addWidget(self.scaffold)
        layout = self.scaffold.content_layout
        layout.setSpacing(15)

        # Summary bar
        self.summary_frame = QFrame()
        self.summary_frame.setObjectName("monitorSummaryFrame")
        summary_layout = QHBoxLayout(self.summary_frame)
        summary_layout.setContentsMargins(15, 8, 15, 8)

        self.lbl_summary = QLabel(self.tr("Waiting for process measurements"))
        self.lbl_summary.setObjectName("monitorSummaryLabel")
        summary_layout.addWidget(self.lbl_summary)
        summary_layout.addStretch()
        layout.addWidget(self.summary_frame)

        # Controls bar
        controls_layout = QHBoxLayout()

        # Sort controls
        controls_layout.addWidget(QLabel(self.tr("Sort by:")))
        self.sort_combo = QComboBox()
        self.sort_combo.setAccessibleName(self.tr("Process sort order"))
        self.sort_combo.addItem(self.tr("CPU"), "cpu")
        self.sort_combo.addItem(self.tr("Memory"), "memory")
        self.sort_combo.addItem(self.tr("Name"), "name")
        self.sort_combo.addItem(self.tr("PID"), "pid")
        self.sort_combo.setCurrentIndex(0)
        self.sort_combo.currentIndexChanged.connect(self._on_sort_changed)
        self.sort_combo.setObjectName("monitorSortCombo")
        controls_layout.addWidget(self.sort_combo)

        controls_layout.addStretch()

        # Show All / My Processes toggle
        self.btn_toggle_filter = QPushButton(self.tr("My Processes"))
        self.btn_toggle_filter.setAccessibleName(self.tr("My Processes"))
        self.btn_toggle_filter.setCheckable(True)
        self.btn_toggle_filter.setChecked(False)
        self.btn_toggle_filter.setObjectName("monitorFilterToggle")
        self.btn_toggle_filter.toggled.connect(self._on_filter_toggled)
        controls_layout.addWidget(self.btn_toggle_filter)

        # Refresh button
        btn_refresh = QPushButton(self.tr("Refresh"))
        btn_refresh.setAccessibleName(self.tr("Refresh"))
        btn_refresh.setObjectName("monitorRefreshBtn")
        btn_refresh.clicked.connect(self.refresh_processes)
        controls_layout.addWidget(btn_refresh)

        layout.addLayout(controls_layout)

        # Process tree / table
        self.process_tree = QTreeWidget()
        self.process_tree.setHeaderLabels(
            [
                self.tr("PID"),
                self.tr("Name"),
                self.tr("User"),
                self.tr("CPU%"),
                self.tr("Memory%"),
                self.tr("Memory"),
                self.tr("State"),
                self.tr("Nice"),
            ]
        )
        self.process_tree.setRootIsDecorated(False)
        self.process_tree.setAlternatingRowColors(True)
        self.process_tree.setSortingEnabled(False)
        self.process_tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.process_tree.customContextMenuRequested.connect(self._show_context_menu)

        # Technical columns size from the current font and content. The table
        # owns horizontal scrolling so translated headers are never clipped.
        tree_header = self.process_tree.header()
        tree_header.setStretchLastSection(False)
        tree_header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.process_tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        header_item = self.process_tree.headerItem()
        for column, description in enumerate((
            self.tr("Process ID"), self.tr("Process name"), self.tr("User"),
            self.tr("CPU usage in percent"), self.tr("Memory usage in percent"),
            self.tr("Memory used"), self.tr("Process state"), self.tr("Scheduling priority"),
        )):
            header_item.setToolTip(column, description)

        self.process_tree.setObjectName("monitorProcessTree")

        layout.addWidget(self.process_tree)

    # -- Slot handlers -----------------------------------------------------

    def _on_sort_changed(self: typing.Any, index: int) -> typing.Any:
        """Handle sort dropdown change."""
        self._current_sort = self.sort_combo.currentData()
        cached = self.__dict__.get("_cached_processes")
        if cached is not None:
            counts, processes, baseline = cached
            self._render_processes(counts, list(processes), baseline)
        else:
            self.refresh_processes()

    def _on_filter_toggled(self: typing.Any, checked: bool) -> typing.Any:
        """Handle the Show All / My Processes toggle."""
        self._show_all = not checked
        if checked:
            self.btn_toggle_filter.setText(self.tr("My Processes"))
        else:
            self.btn_toggle_filter.setText(self.tr("My Processes"))
        cached = self.__dict__.get("_cached_processes")
        if cached is not None:
            counts, processes, baseline = cached
            self._render_processes(counts, list(processes), baseline)
        else:
            self.refresh_processes()

    # -- Data refresh ------------------------------------------------------

    def _render_processes(self, counts, processes, cpu_ready=True):
        self.lbl_summary.setText(
            self.tr("Total: {total} | Running: {running} | Sleeping: {sleeping} | Zombie: {zombie}").format(**counts)
        )
        if not cpu_ready:
            self.lbl_summary.setText(self.lbl_summary.text() + " · " + self.tr("Collecting CPU baseline"))

        # Filter if "My Processes" is toggled
        if not self._show_all:
            processes = [p for p in processes if p.user == self._current_user]

        # Sort
        if self._current_sort == "cpu":
            processes.sort(key=lambda p: p.cpu_percent, reverse=True)
        elif self._current_sort == "memory":
            processes.sort(key=lambda p: p.memory_bytes, reverse=True)
        elif self._current_sort == "name":
            processes.sort(key=lambda p: p.name.lower())
        elif self._current_sort == "pid":
            processes.sort(key=lambda p: p.pid)

        # Remember scroll position and selection
        scrollbar = self.process_tree.verticalScrollBar()
        scroll_pos = scrollbar.value() if scrollbar else 0
        selected_pid = None
        current_item = self.process_tree.currentItem()
        if current_item:
            try:
                selected_pid = int(current_item.text(0))
            except (ValueError, TypeError):
                logger.debug("Failed to parse selected process PID", exc_info=True)

        # Populate tree
        self.process_tree.clear()
        new_selected_item = None

        red_brush = QBrush(semantic_qcolor("error"))
        yellow_brush = QBrush(semantic_qcolor("warning"))

        for proc in processes:
            memory_human = ProcessManager.bytes_to_human(proc.memory_bytes)

            item = QTreeWidgetItem(
                [
                    str(proc.pid),
                    proc.name,
                    proc.user,
                    f"{proc.cpu_percent:.1f}" if cpu_ready else self.tr("Collecting"),
                    f"{proc.memory_percent:.1f}",
                    memory_human,
                    proc.state,
                    str(proc.nice),
                ]
            )

            # Right-align numeric columns
            item.setTextAlignment(0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            item.setTextAlignment(3, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            item.setTextAlignment(4, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            item.setTextAlignment(5, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            item.setTextAlignment(7, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

            # Store PID in UserRole for context menu
            item.setData(0, Qt.ItemDataRole.UserRole, proc.pid)

            # Colour-code: zombie processes in red
            if proc.state == "Z":
                for col in range(self.process_tree.columnCount()):
                    item.setForeground(col, red_brush)
                    item.setData(col, Qt.ItemDataRole.UserRole + 90, "error")
            # Colour-code: high CPU (>50%) in yellow
            elif proc.cpu_percent > 50.0:
                for col in range(self.process_tree.columnCount()):
                    item.setForeground(col, yellow_brush)
                    item.setData(col, Qt.ItemDataRole.UserRole + 90, "warning")

            self.process_tree.addTopLevelItem(item)

            if selected_pid is not None and proc.pid == selected_pid:
                new_selected_item = item

        # Restore selection and scroll position
        if new_selected_item:
            self.process_tree.setCurrentItem(new_selected_item)
        if scrollbar:
            scrollbar.setValue(scroll_pos)

    # -- Context menu ------------------------------------------------------

    def _show_context_menu(self: typing.Any, position: typing.Any) -> typing.Any:
        """Show right-click context menu for process actions."""
        item = self.process_tree.itemAt(position)
        if not item:
            return

        pid = item.data(0, Qt.ItemDataRole.UserRole)
        name = item.text(1)
        if pid is None:
            return

        menu = QMenu(self)
        menu.setObjectName("monitorContextMenu")

        # Kill (SIGTERM)
        action_term = menu.addAction(self.tr("Kill Process (SIGTERM)"))
        action_term.triggered.connect(lambda: self._kill_process(pid, name, 15))

        # Force kill (SIGKILL)
        action_kill = menu.addAction(self.tr("Force Kill (SIGKILL)"))
        action_kill.triggered.connect(lambda: self._kill_process(pid, name, 9))

        menu.addSeparator()

        # Renice
        action_renice = menu.addAction(self.tr("Renice..."))
        action_renice.triggered.connect(lambda: self._renice_process(pid, name))

        menu.exec(self.process_tree.viewport().mapToGlobal(position))

    def _kill_process(self: typing.Any, pid: int, name: str, signal: int) -> typing.Any:
        """Kill a process after confirmation."""
        signal_name = "SIGTERM" if signal == 15 else "SIGKILL"
        reply = QMessageBox.question(
            self,
            self.tr("Confirm Kill"),
            self.tr("Send {signal} to process '{name}' (PID {pid})?").format(signal=signal_name, name=name, pid=pid),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )

        if reply == QMessageBox.StandardButton.Yes:
            success, message = ProcessManager.kill_process(pid, signal)
            if success:
                QMessageBox.information(self, self.tr("Success"), message)
                self.refresh_processes()
            else:
                QMessageBox.warning(self, self.tr("Error"), message)

    def _renice_process(self: typing.Any, pid: int, name: str) -> typing.Any:
        """Renice a process after showing an input dialog."""
        reply = QMessageBox.question(
            self,
            self.tr("Confirm Renice"),
            self.tr("Change priority of process '{name}' (PID {pid})?").format(name=name, pid=pid),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )

        if reply != QMessageBox.StandardButton.Yes:
            return

        nice_value, ok = QInputDialog.getInt(
            self,
            self.tr("Renice Process"),
            self.tr("Enter new nice value (-20 to 19).\nLower = higher priority, higher = lower priority:"),
            value=0,
            min=-20,
            max=19,
        )

        if ok:
            success, message = ProcessManager.renice_process(pid, nice_value)
            if success:
                QMessageBox.information(self, self.tr("Success"), message)
                self.refresh_processes()
            else:
                QMessageBox.warning(self, self.tr("Error"), message)


# ---------------------------------------------------------------------------
# Main consolidated tab
# ---------------------------------------------------------------------------


class MonitorTab(QWidget, PluginInterface):
    """Consolidated monitor tab merging Performance and Processes.

    Uses a route-owned QStackedWidget.  Does not inherit BaseTab
    because both sub-tabs rely on their own QTimer-based refresh
    cycles rather than the CommandRunner pattern.
    """

    stopped = pyqtSignal()

    _METADATA = plugin_metadata_for_module(__name__)

    def metadata(self: typing.Any) -> PluginMetadata:
        return typing.cast(PluginMetadata, self._METADATA)

    def create_widget(self) -> QWidget:
        return self

    def __init__(self: typing.Any) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.pages = QStackedWidget()
        self.pages.setObjectName("systemMonitorRouteStack")
        self._performance_tab = _PerformanceSubTab()
        self._processes_tab = _ProcessesSubTab()
        self.pages.addWidget(self._performance_tab)
        self.pages.addWidget(self._processes_tab)
        self.pages.currentChanged.connect(self._sync_timer_lifecycle)
        self._route_active = False
        self._suspended = False
        self._dashboard_controller = None
        self._stopping = False
        self._stop_notified = False
        self._processes_tab.workerStopped.connect(self._notify_stopped)
        self._performance_tab.workerStopped.connect(self._notify_stopped)

        layout.addWidget(self.pages)

    def activate_route(self: typing.Any, route: typing.Any) -> bool:
        """Select Performance or Processes from the stable shell route."""
        subroute = str(getattr(route, "subroute", "") or "")
        if subroute not in {"", "performance", "processes"}:
            return False
        index = 1 if subroute == "processes" else 0
        self.pages.setCurrentIndex(index)
        self._sync_timer_lifecycle(index)
        return True

    def set_dashboard_controller(self, controller):
        if self._dashboard_controller is controller:
            return
        self._dashboard_controller = controller
        self._performance_tab.set_dashboard_controller(controller)
        parent = controller.parent()
        if isinstance(parent, QWidget):
            parent.installEventFilter(self)
        self._sync_timer_lifecycle(self.pages.currentIndex())

    def set_suspended(self, suspended):
        self._suspended = suspended
        self._sync_timer_lifecycle(self.pages.currentIndex())

    def eventFilter(self, watched, event):
        from PyQt6.QtCore import QEvent
        if isinstance(watched, QWidget):
            if event.type() == QEvent.Type.Hide:
                self.set_suspended(True)
            elif event.type() in (QEvent.Type.Show, QEvent.Type.WindowStateChange):
                self.set_suspended(watched.isMinimized())
        return super().eventFilter(watched, event)

    def _sync_timer_lifecycle(self: typing.Any, index: int) -> None:
        active = self._route_active and not self._suspended and not self._stopping
        self._performance_tab.set_active(active and index == 0)
        self._processes_tab.set_active(active and index == 1)

    @property
    def sampling_busy(self) -> bool:
        return self._processes_tab.sampling_busy or self._performance_tab._slow_worker is not None

    def request_stop(self) -> None:
        """Leave owners alive until every reader emits its finished callback."""
        self._stopping = True
        self._performance_tab._stopping = True
        self._performance_tab.slow_analyze_button.setEnabled(False)
        self.on_deactivate()
        self._processes_tab.request_stop()
        self._performance_tab.refresh_timer.stop()
        worker = self._performance_tab._slow_worker
        if worker is not None:
            worker.requestInterruption()
        QTimer.singleShot(0, self._notify_stopped)

    def _notify_stopped(self) -> None:
        if self._stopping and not self.sampling_busy and not self._stop_notified:
            self._stop_notified = True
            self.stopped.emit()

    def wait_for_stop(self, timeout_ms: int) -> bool:
        deadline = monotonic() + max(0, int(timeout_ms)) / 1000
        if not self._processes_tab.wait_for_stop(max(0, int((deadline - monotonic()) * 1000))):
            return False
        worker = self._performance_tab._slow_worker
        return worker is None or worker.wait(max(0, int((deadline - monotonic()) * 1000)))

    def cleanup(self, timeout_ms: int = 5000) -> bool:
        self.request_stop()
        return self.wait_for_stop(timeout_ms)

    def on_activate(self: typing.Any) -> None:
        self._route_active = True
        self._sync_timer_lifecycle(self.pages.currentIndex())

    def on_deactivate(self: typing.Any) -> None:
        self._route_active = False
        self._sync_timer_lifecycle(self.pages.currentIndex())
