"""Small presentation-only text helpers for Qt labels and mnemonic controls."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
import re


_DESKTOP_LABELS: dict[str, str] = {
    "kde": "KDE Plasma",
    "gnome": "GNOME",
    "xfce": "XFCE",
    "sway": "Sway",
    "hyprland": "Hyprland",
    "cinnamon": "Cinnamon",
    "mate": "MATE",
    "lxqt": "LXQt",
    "cosmic": "COSMIC",
}

_ACRONYMS = frozenset({"kde", "gnome", "dnf", "dnf5", "rpm", "dns", "mac", "gpu", "cpu", "usb", "hdr", "ssh", "vpn", "kwin"})
_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)+$")


def visible_label(text: object) -> str:
    """Return plain visible copy without leaking identifier separators."""
    return " ".join(str(text or "").replace("_", " ").split())


def button_label(text: object) -> str:
    """Return literal button copy with Qt mnemonic markers escaped."""
    return visible_label(text).replace("&", "&&")


def desktop_display_name(value: object) -> str:
    """Return a clean desktop environment label instead of a lowercase identifier."""
    raw = str(value or "").strip()
    if not raw:
        return ""
    return _DESKTOP_LABELS.get(raw.casefold(), raw)


def action_display_name(action_id: object) -> str:
    """Resolve an action identifier to its human-readable catalog title when available."""
    raw = str(action_id or "").strip()
    if not raw:
        return ""
    try:
        from core.actions.catalog import ActionCatalog

        definition = ActionCatalog().get(raw)
        title = getattr(definition, "title", None) if definition is not None else None
        if title:
            return str(title)
    except (ImportError, KeyError, AttributeError, RuntimeError, TypeError, ValueError):
        pass
    if not _SLUG_RE.match(raw):
        return raw
    words = raw.split("-")
    formatted: list[str] = []
    for index, word in enumerate(words):
        if word in _ACRONYMS:
            formatted.append(word.upper())
        elif index == 0:
            formatted.append(word.capitalize())
        else:
            formatted.append(word)
    return " ".join(formatted)


def format_update_sources_summary(
    sources: Sequence[Mapping[str, object]],
    translate: Callable[[str], str] | None = None,
) -> str:
    """Format saved update source statuses into calm, readable prose."""
    tr = translate or (lambda value: value)
    status_map = {
        "unchecked": "not checked",
        "up_to_date": "up to date",
        "available": "updates available",
        "error": "check failed",
        "missing_tool": "tool missing",
        "unsupported": "unsupported",
        "stale": "check required",
    }
    parts: list[str] = []
    for source in sources:
        name = str(source.get("source", "") or "").strip()
        if not name:
            continue
        label = tr(name[:1].upper() + name[1:])
        raw_status = str(source.get("status", "unchecked") or "unchecked")
        count = source.get("count")
        stale = bool(source.get("stale", False))
        if stale:
            status_text = tr("check required")
        elif raw_status == "available" and isinstance(count, int) and not isinstance(count, bool) and count > 0:
            status_text = tr("%1 available").replace("%1", str(count))
        else:
            status_text = tr(status_map.get(raw_status, visible_label(raw_status)))
        parts.append(f"{label}: {status_text}")
    return " · ".join(parts)
