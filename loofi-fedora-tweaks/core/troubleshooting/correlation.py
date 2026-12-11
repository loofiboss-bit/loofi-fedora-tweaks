"""Deterministic, conservative matching of findings to source-owned changes."""

from __future__ import annotations

from collections import defaultdict
from typing import Iterable

from core.troubleshooting.adapters import SourceChange
from core.troubleshooting.models import RelatedChangeReference, TroubleshootingFinding
from core.troubleshooting.validation import MAX_RELATED_CHANGES


RELATED_WINDOW_SECONDS = 7 * 24 * 60 * 60
NON_CAUSAL_NOTICE = "Observed near this change; timing alone does not prove cause."

_SUBSYSTEM_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("subsystem:audio", ("audio", "pipewire", "wireplumber", "pulse", "alsa", "sound")),
    ("subsystem:bluetooth", ("bluetooth", "bluez", "rfkill")),
    ("subsystem:graphics", ("display", "kscreen", "nvidia", "mesa", "drm", "vulkan", "screen-sharing", "kwin", "gpu")),
    ("subsystem:plasma", ("plasma", "kwin", "dolphin", "kde", "sddm", "portal")),
    ("subsystem:network", ("network", "nmcli", "dns", "resolv", "wifi", "firewall")),
    ("subsystem:storage", ("storage", "disk", "btrfs", "nvme", "mount", "fstrim", "reclaim")),
    ("subsystem:boot", ("boot", "kernel", "systemd-boot", "grub", "initramfs", "dracut")),
)


def subsystem_tags(resources: Iterable[str]) -> frozenset[str]:
    """Derive conservative subsystem tags from typed resource identifiers."""
    tags: set[str] = set()
    for raw in resources:
        lowered = str(raw or "").lower()
        if lowered.startswith("subsystem:"):
            tags.add(lowered)
        for tag, keywords in _SUBSYSTEM_KEYWORDS:
            if any(word in lowered for word in keywords):
                tags.add(tag)
    return frozenset(tags)


def epistemic_note(reference: RelatedChangeReference) -> str:
    """Return an explicit non-causal epistemic explanation for a correlated change."""
    if "shared_resource" in reference.match_reasons:
        return "Possible correlation: shares an affected resource or subsystem (does not by itself prove cause)."
    return NON_CAUSAL_NOTICE


def correlate_changes(
    findings: Iterable[TroubleshootingFinding],
    changes: Iterable[SourceChange],
    *,
    window_seconds: float = RELATED_WINDOW_SECONDS,
    limit: int = MAX_RELATED_CHANGES,
) -> tuple[RelatedChangeReference, ...]:
    """Match only prior nearby changes and shared typed resources/subsystems."""
    if window_seconds < 0:
        raise ValueError("Correlation window cannot be negative.")
    bounded_limit = max(0, min(int(limit), MAX_RELATED_CHANGES))
    ordered_findings = tuple(
        sorted(
            findings,
            key=lambda item: (item.collected_at, item.fingerprint),
        )
    )
    if not ordered_findings or bounded_limit == 0:
        return ()

    reasons_by_change: dict[str, set[str]] = defaultdict(set)
    change_by_id: dict[str, SourceChange] = {}
    for change in sorted(
        changes,
        key=lambda item: (-item.occurred_at, item.source_kind, item.change_id),
    ):
        change_resources = set(change.affected_resources)
        change_subsystems = subsystem_tags(change.affected_resources)
        for finding in ordered_findings:
            if change.occurred_at > finding.collected_at:
                continue
            distance = finding.collected_at - change.occurred_at
            if distance <= window_seconds:
                reasons_by_change[change.change_id].add("time_proximity")
            if change_resources.intersection(finding.affected_resources) or (
                change_subsystems and change_subsystems.intersection(subsystem_tags(finding.affected_resources))
            ):
                reasons_by_change[change.change_id].add("shared_resource")
        if reasons_by_change.get(change.change_id):
            change_by_id[change.change_id] = change

    ranked = sorted(
        change_by_id.values(),
        key=lambda item: (
            -("shared_resource" in reasons_by_change[item.change_id]),
            -("time_proximity" in reasons_by_change[item.change_id]),
            -item.occurred_at,
            item.source_kind,
            item.change_id,
        ),
    )[:bounded_limit]
    return tuple(
        RelatedChangeReference(
            change_id=change.change_id,
            source_id="change-journal",
            occurred_at=change.occurred_at,
            affected_resources=change.affected_resources,
            match_reasons=frozenset(reasons_by_change[change.change_id]),  # type: ignore[arg-type]
        )
        for change in ranked
    )
