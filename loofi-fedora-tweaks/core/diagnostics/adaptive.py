"""Private, bounded observations from the visible dashboard, without new probes."""

from __future__ import annotations

import hashlib
import math
import sqlite3
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path
from statistics import median
from typing import Any

from core.state.paths import StatePaths

RETENTION = 30 * 86400
# A few missed polling periods are tolerable. Never interpolate across sleep or
# inactivity, or compare the first and last readings of different sessions.
MAX_GAP = 15
MIN_PERIODS = 6
# Title, unit, duration in seconds, minimum difference from the median.
LIMITS = {
    "battery": ("Battery drain is higher than usual", "percentage points/hour", 600, 6),
    "temperature": ("CPU temperature is higher than usual", "°C", 60, 10),
    "cpu": ("CPU usage is higher than usual", "%", 60, 25),
    "memory": ("Memory usage is higher than usual", "%", 60, 15),
}


@dataclass
class _Period:
    key: str
    start: float
    last: float
    values: list[float] = field(default_factory=list)
    loads: list[float] = field(default_factory=list)
    recent_series: str = ""
    recent: list[float] = field(default_factory=list)
    finding: dict[str, Any] | None = None


class AdaptiveHistory:
    """Consume fresh readings in one slow worker. Only persist completed periods."""

    def __init__(self, path: Path | None = None):
        self.path = path or StatePaths.from_environment().data / "hardware-trends.sqlite"
        self._periods: dict[str, _Period] = {}
        self._pruned: float | None = None

    def reset(self) -> None:
        self._periods.clear()

    def _open(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        self.path.touch(mode=0o600, exist_ok=True)
        return sqlite3.connect(self.path, timeout=0.25)

    def _prune(self, now: float) -> None:
        if self._pruned is not None and 0 <= now - self._pruned < 300:
            return
        with closing(self._open()) as conn, conn:
            conn.execute("CREATE TABLE IF NOT EXISTS periods (stamp REAL, series TEXT, value REAL, PRIMARY KEY (stamp, series))")
            conn.execute("CREATE INDEX IF NOT EXISTS comparable ON periods(series, stamp)")
            conn.execute("DELETE FROM periods WHERE stamp < ? OR stamp > ?", (now - RETENTION, now))
        self._pruned = now

    def _compare(self, kind: str, period: _Period, value: float, now: float) -> None:
        # Keep the latest two windows separate from the reference distribution.
        # The time filter also applies between pruning passes.
        # Average over a window so a single burst does not reset a ten-minute
        # discharge measurement. Compare only similar CPU load conditions.
        series = period.key
        if period.loads:
            load = median(period.loads)
            series += "-idle" if load < 20 else "-moderate" if load < 60 else "-busy"
        if period.recent_series != series:
            period.recent.clear()
            period.recent_series = series
        with closing(self._open()) as conn, conn:
            rows = conn.execute(
                "SELECT value FROM periods WHERE series=? AND stamp BETWEEN ? AND ? ORDER BY stamp DESC LIMIT 120",
                (series, now - RETENTION, period.start - LIMITS[kind][2]),
            ).fetchall()
            conn.execute("INSERT OR REPLACE INTO periods VALUES(?,?,?)", (period.last, series, value))
        period.recent = [*period.recent[-1:], value]
        period.finding = None
        baseline = [float(row[0]) for row in rows if isinstance(row[0], (float, int)) and math.isfinite(row[0])]
        if len(period.recent) < 2 or len(baseline) < MIN_PERIODS:
            return
        normal = median(baseline)
        # Require both a material difference and a change beyond normal variation.
        margin = LIMITS[kind][3]
        spread = median(abs(sample - normal) for sample in baseline)
        if min(period.recent) < normal + max(margin, 3 * spread):
            return
        period.finding = dict(kind=kind, current=round(median(period.recent), 1),
                              usual=round(normal, 1), count=len(baseline), sampled_at=period.last)

    def _sample(self, kind: str, key: str, stamp: float, value: float, now: float, load: float | None) -> None:
        period = self._periods.get(kind)
        if period is None or period.key != key or not 0 <= stamp - period.last <= MAX_GAP:
            self._periods[kind] = _Period(key, stamp, stamp, [value], [] if load is None else [load])
            return
        if stamp == period.last:
            return
        if kind == "battery" and value > period.values[-1]:
            self._periods[kind] = _Period(key, stamp, stamp, [value], [] if load is None else [load])
            return
        period.last = stamp
        period.values.append(value)
        if load is not None:
            period.loads.append(load)
        seconds = stamp - period.start
        if seconds < LIMITS[kind][2]:
            return
        level = ((period.values[0] - value) * 3600 / seconds if kind == "battery" else median(period.values))
        self._compare(kind, period, level, now)
        period.start = stamp
        period.values = [value]
        period.loads = period.loads[-1:]

    def observe(self, readings: tuple[Any, ...], now: float, power_profile: str = "") -> dict[str, Any]:
        """Classify without extrapolating across missing, stale or mixed evidence."""
        try:
            self._prune(now)
            fresh = [m for m in readings if m.status == "ready" and m.value is not None and math.isfinite(m.value)
                     and m.sampled_at is not None and 0 <= now - m.sampled_at <= MAX_GAP]
            samples = {m.group: m for m in fresh if m.id in {"cpu.usage", "memory.usage"}}
            batteries = [m for m in readings if m.group == "battery" and m.id != "battery.none" and not m.id.endswith(".health")]
            power = "desktop" if not batteries else "unknown"
            if len(batteries) == 1 and batteries[0] in fresh:
                power = batteries[0].detail
                if power == "Discharging":
                    samples["battery"] = batteries[0]
            temperatures = [m for m in fresh if m.group == "temperature" and m.sensor_type == "cpu"]
            if temperatures:
                # Prefer a package sensor over the hottest individual core,
                # which can change identity on every poll.
                packages = [m for m in temperatures if m.label.lower().startswith(("package", "tctl", "tdie"))]
                samples["temperature"] = max(packages or temperatures, key=lambda x: x.value)
            if power not in {"desktop", "Discharging", "Charging", "Full", "Not charging"}:
                samples.clear()
            if "cpu" not in samples:
                samples.pop("temperature", None)
                samples.pop("battery", None)
            for kind in tuple(self._periods):
                if kind not in samples:
                    del self._periods[kind]
            for kind, m in samples.items():
                # Do not store sensor paths, device names, raw output or process data.
                key = (kind, m.source, m.label, power, power_profile)
                load = samples["cpu"].value if kind in {"battery", "temperature"} else None
                self._sample(kind, hashlib.sha256(repr(key).encode()).hexdigest(), m.sampled_at, m.value, now, load)
            return {"status": "ready", "observed_at": now, "power": power, "profile": power_profile,
                    "findings": tuple(p.finding for p in self._periods.values() if p.finding)}
        except (OSError, sqlite3.Error):
            self.reset()
            return {"status": "unavailable", "findings": ()}
