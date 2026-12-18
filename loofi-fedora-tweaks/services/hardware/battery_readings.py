"""Common kernel power-supply ratios used by the dashboard and Health."""
from typing import Callable


def battery_percentages(read: Callable[[str], str | None]) -> tuple[float | None, float | None, str | None]:
    def number(field: str) -> int | None:
        try:
            raw = (read(field) or "").strip()
        except (OSError, KeyError):
            return None
        return int(raw) if raw.isascii() and raw.isdigit() and len(raw) <= 16 else None

    level: float | None = number("capacity")
    if level is not None and level > 100:
        level = None
    health = None
    basis = None
    for family in ("energy", "charge"):
        full = number(f"{family}_full")
        if not full:
            continue
        if level is None:
            current = number(f"{family}_now")
            if current is not None and current <= full:
                level = round(100 * current / full, 1)
        if health is None:
            design = number(f"{family}_full_design")
            if design and full <= design * 1.5:
                health = min(100, round(100 * full / design, 1))
                basis = family
        if level is not None and health is not None:
            break
    return level, health, basis
