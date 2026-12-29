"""Compact, passive hardware readings shared by Overview and its detail view."""

from __future__ import annotations

import math
from collections import deque

from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QLinearGradient, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ui.design import DesignTokens, semantic_color, semantic_qcolor
from ui.icon_pack import get_qicon


class MetricGraph(QWidget):
    """Bounded unit-aware graph; unavailable samples leave real gaps."""

    def __init__(self, label: str, unit: str, parent=None):
        super().__init__(parent)
        self.label, self.unit = label, unit
        self.tone = "accent"
        self.points: deque[float | None] = deque(maxlen=60)
        self.setMinimumHeight(44)
        self.setAccessibleName(label)
        self.setAccessibleDescription(self.tr("Recent measurements in %1").replace("%1", unit))

    def add_sample(self, value):
        value = float(value) if isinstance(value, (int, float)) and math.isfinite(value) else None
        self.points.append(value)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        baseline_y = self.height() - 6
        painter.setPen(QPen(semantic_qcolor("border", 50), 1))
        painter.drawLine(0, baseline_y, self.width(), baseline_y)

        values = [value for value in self.points if value is not None]
        if not values or len(self.points) < 2:
            return

        scale = 100.0 if self.unit == "%" else max(max(values), 1.0)
        line_path = QPainterPath()
        connected = False
        count = len(self.points)
        step = max(0, self.width() - 8) / (count - 1)
        area_path = QPainterPath()
        last_point = None

        for index, value in enumerate(self.points):
            if value is None:
                if connected:
                    area_path.lineTo(last_point.x(), baseline_y)
                    area_path.closeSubpath()
                connected = False
                last_point = None
                continue
            x = 4 + index * step
            norm_val = min(max(value, 0.0) / scale, 1.0)
            y = baseline_y - norm_val * (self.height() - 12)
            point = QPointF(x, y)
            if connected:
                line_path.lineTo(point)
            else:
                line_path.moveTo(point)
                area_path.moveTo(x, baseline_y)
            area_path.lineTo(point)
            connected = True
            last_point = point

        if last_point is not None:
            area_path.lineTo(last_point.x(), baseline_y)
            area_path.closeSubpath()

        if not area_path.isEmpty():
            grad = QLinearGradient(0, 0, 0, baseline_y)
            grad.setColorAt(0.0, semantic_qcolor(self.tone, 45))
            grad.setColorAt(1.0, semantic_qcolor(self.tone, 0))
            painter.fillPath(area_path, grad)

        painter.setPen(QPen(semantic_qcolor(self.tone), 2))
        painter.drawPath(line_path)

        if last_point is not None:
            painter.setPen(QPen(semantic_qcolor("window"), 1.5))
            painter.setBrush(semantic_qcolor(self.tone))
            painter.drawEllipse(last_point, 3.0, 3.0)


class _Reading(QWidget):
    """Keep trends separate across hardware changes, gaps and stale samples."""

    def __init__(self, title, icon, tone, parent):
        super().__init__(parent)
        self.setObjectName("hardwareReading")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.last = None
        self.title = title
        tokens = DesignTokens()
        column = QVBoxLayout(self)
        column.setContentsMargins(tokens.space_3, tokens.space_1, tokens.space_3, tokens.space_1)
        column.setSpacing(2)
        heading = QHBoxLayout()
        heading.setSpacing(tokens.space_2)
        self.glyph = QLabel()
        self.icon = icon
        heading.addWidget(self.glyph)
        caption = QLabel(title)
        caption.setObjectName("definitionLabel")
        caption.setWordWrap(True)
        heading.addWidget(caption, 1)
        column.addLayout(heading)
        self.value = QLabel("—")
        self.value.setTextFormat(Qt.TextFormat.PlainText)
        self.value.setObjectName("dashboardMetricHeroValue")
        self.value.setWordWrap(True)
        font = self.font()
        font.setPointSizeF(max(10, font.pointSizeF()) * tokens.typography.metric_scale)
        self.value.setFont(font)
        column.addWidget(self.value)
        self.graph = MetricGraph(title, "°C" if icon == "temperature" else "%", self)
        self.graph.tone = tone
        self.graph.setFixedHeight(max(tokens.space_8, int(self.fontMetrics().height() * 2)))
        column.addWidget(self.graph)

    def update_value(self, reading, source):
        sample = (reading.id, reading.sampled_at, reading.status)
        if self.last and self.last[0] != reading.id:
            self.graph.points.clear()
        if self.last != sample:
            self.graph.add_sample(reading.value if reading.status == "ready" else None)
            self.last = sample
        text = source.value.text()
        if reading.status == "stale":
            text = self.tr("Last known: %1").replace("%1", text)
        elif reading.status in ("sampling", "loading"):
            text = self.tr("Collecting")
        elif reading.status == "error":
            text = self.tr("Read failed")
        elif reading.status == "ready" and reading.value is not None:
            text = f"{reading.value:.0f}{reading.unit}"
            if reading.critical and reading.value >= reading.critical:
                text += " · " + self.tr("Critical")
            elif reading.high and reading.value >= reading.high:
                text += " · " + self.tr("High")
        self.value.setText(text)
        self.setAccessibleName(self.title)
        self.setAccessibleDescription(source.accessibleDescription())
        self.setToolTip(reading.label + " · " + source.toolTip())


class HardwareStrip(QFrame):
    """Show up to four readings without starting any additional probes."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setProperty("componentCard", True)
        self.setAccessibleName(self.tr("Hardware"))
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(2, 8, 2, 8)
        self.grid.setSpacing(4)
        self.cells = {
            "cpu": _Reading(self.tr("CPU"), "cpu", "accent", self),
            "memory": _Reading(self.tr("Memory"), "memory", "focus", self),
            "temperature": _Reading(self.tr("CPU temp"), "temperature", "success", self),
            "battery": _Reading(self.tr("Battery"), "battery", "warning", self),
            "storage": _Reading(self.tr("Storage"), "storage", "accent", self),
            "gpu": _Reading(self.tr("GPU"), "hardware", "success", self),
        }
        self.refresh_icon_tints()
        self._positions = None
        self._keys = ("cpu", "memory")
        self._arrange()

    def refresh_icon_tints(self):
        for cell in self.cells.values():
            icon = get_qicon(cell.icon, 18, semantic_color(cell.graph.tone))
            cell.glyph.setPixmap(icon.pixmap(18, 18))

    def update_metrics(self, metrics, rows):
        selected = {}
        for reading in metrics:
            key = reading.group
            if key not in self.cells or reading.status == "unavailable":
                continue
            if key == "temperature" and getattr(reading, "sensor_type", "") != "cpu":
                continue
            if key == "battery" and (reading.id.endswith((".health", ":health")) or reading.unit != "%"):
                continue
            if key == "gpu" and reading.unit != "%":
                continue
            selected.setdefault(key, reading)
        self._keys = tuple(key for key in self.cells if key in selected)[:4]
        self.setVisible(bool(self._keys))
        self._arrange()
        for key in self._keys:
            reading = selected[key]
            self.cells[key].update_value(reading, rows[reading.id])

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._arrange()

    def _arrange(self):
        cell_width = max(136, self.fontMetrics().horizontalAdvance(self.tr("CPU temp")) + 56)
        columns = max(1, min(len(self._keys), self.width() // cell_width))
        if columns == 3 and len(self._keys) == 4:
            columns = 2
        if self._positions == (self._keys, columns):
            return
        self._positions = self._keys, columns
        while self.grid.count():
            self.grid.takeAt(0)
        for key, cell in self.cells.items():
            cell.setVisible(key in self._keys)
            if cell.isHidden():
                cell.last = None
                cell.graph.points.clear()
        for index, key in enumerate(self._keys):
            cell = self.cells[key]
            row, column = divmod(index, columns)
            cell.setProperty("divider", column > 0)
            cell.style().unpolish(cell)
            cell.style().polish(cell)
            self.grid.addWidget(cell, row, column)
        for column in range(4):
            self.grid.setColumnStretch(column, int(column < columns))
