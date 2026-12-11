"""Trend analysis for the v12 health timeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable

from core.observability.fingerprints import ProblemFingerprint

# Semantic ordering for comparable card states only.
# Non-comparable states ("unsupported", "unknown", "stale", "partial") are intentionally excluded.
_STATE_RANK = {"success": 0, "preview_only": 0, "warning": 2, "blocked": 3, "error": 4}
_VERIFIABLE_CARD_STATES = frozenset({"success", "preview_only", "warning"})
_KIND_TO_CARD_ID = {
    "failed-service": "failed-services",
    "journal-warning": "journal-warnings",
    "low-disk": "disk-usage",
    "dnf-lock": "package-health",
    "package-health": "package-health",
    "missing-rollback": "rollback",
}


@dataclass(frozen=True)
class TrendSummary:
    """User-facing trend summary for maintenance health."""

    schema_version: int
    snapshot_count: int
    latest_snapshot_id: str
    new: list[ProblemFingerprint] = field(default_factory=list)
    recurring: list[ProblemFingerprint] = field(default_factory=list)
    resolved: list[ProblemFingerprint] = field(default_factory=list)
    unverified: list[ProblemFingerprint] = field(default_factory=list)
    worsening: list[str] = field(default_factory=list)
    skipped_snapshot_count: int = 0
    summary: str = "No health snapshots recorded."

    def to_dict(self) -> dict[str, object]:
        return {
            "schema_version": self.schema_version,
            "snapshot_count": self.snapshot_count,
            "latest_snapshot_id": self.latest_snapshot_id,
            "new": [item.to_dict() for item in self.new],
            "recurring": [item.to_dict() for item in self.recurring],
            "resolved": [item.to_dict() for item in self.resolved],
            "unverified": [item.to_dict() for item in self.unverified],
            "worsening": list(self.worsening),
            "skipped_snapshot_count": self.skipped_snapshot_count,
            "summary": self.summary,
        }


class MaintenanceTrendAnalyzer:
    """Detect new, recurring, verified-resolved, unverified, and worsening health states."""

    def __init__(self, snapshots: Iterable[Any]):
        raw = sorted(list(snapshots), key=lambda item: item.timestamp)
        self.snapshots = [item for item in raw if _is_maintenance_snapshot(item)]
        self.skipped_snapshot_count = len(raw) - len(self.snapshots)

    def analyze(self) -> TrendSummary:
        if not self.snapshots:
            return TrendSummary(
                schema_version=1,
                snapshot_count=0,
                latest_snapshot_id="",
                skipped_snapshot_count=self.skipped_snapshot_count,
                summary="No health snapshots recorded.",
            )
        latest = self.snapshots[-1]
        previous = self.snapshots[:-1]
        latest_by_id = {item.id: item for item in latest.problem_fingerprints}
        previous_ids = {item.id for snapshot in previous for item in snapshot.problem_fingerprints}
        all_counts: dict[str, int] = {}
        all_by_id: dict[str, ProblemFingerprint] = {}
        for snapshot in self.snapshots:
            for item in snapshot.problem_fingerprints:
                all_counts[item.id] = all_counts.get(item.id, 0) + 1
                all_by_id[item.id] = item

        new = [item for item_id, item in latest_by_id.items() if item_id not in previous_ids]
        recurring = [item for item_id, item in latest_by_id.items() if all_counts.get(item_id, 0) >= 2]

        resolved: list[ProblemFingerprint] = []
        unverified: list[ProblemFingerprint] = []
        for item_id in sorted(previous_ids):
            if item_id in latest_by_id or item_id not in all_by_id:
                continue
            item = all_by_id[item_id]
            if _can_verify_resolution(latest, item):
                resolved.append(item)
            else:
                unverified.append(item)

        worsening = self._worsening_cards()
        summary = self._summary_text(new, recurring, resolved, unverified, worsening)
        return TrendSummary(
            schema_version=1,
            snapshot_count=len(self.snapshots),
            latest_snapshot_id=str(latest.timestamp),
            new=new,
            recurring=recurring,
            resolved=resolved,
            unverified=unverified,
            worsening=worsening,
            skipped_snapshot_count=self.skipped_snapshot_count,
            summary=summary,
        )

    def _worsening_cards(self) -> list[str]:
        if len(self.snapshots) < 2:
            return []
        previous_cards = _cards_by_id(self.snapshots[-2])
        latest_cards = _cards_by_id(self.snapshots[-1])
        worsening: list[str] = []
        for card_id, latest in latest_cards.items():
            previous = previous_cards.get(card_id)
            if not previous:
                continue
            latest_state = str(latest.get("state", ""))
            previous_state = str(previous.get("state", ""))
            if latest_state not in _STATE_RANK or previous_state not in _STATE_RANK:
                continue
            if _STATE_RANK[latest_state] > _STATE_RANK[previous_state]:
                worsening.append(card_id)
        return worsening

    @staticmethod
    def _summary_text(
        new: list[ProblemFingerprint],
        recurring: list[ProblemFingerprint],
        resolved: list[ProblemFingerprint],
        unverified: list[ProblemFingerprint],
        worsening: list[str],
    ) -> str:
        if recurring:
            return f"{len(recurring)} recurring issue(s) need review."
        if new:
            return f"{len(new)} new issue(s) appeared since the previous snapshot."
        if worsening:
            return f"{len(worsening)} maintenance signal(s) worsened since the previous snapshot."
        if unverified and not resolved:
            return f"{len(unverified)} prior issue(s) could not be re-verified in the latest snapshot."
        if resolved:
            return f"{len(resolved)} issue(s) appear resolved."
        return "No recurring maintenance issues detected."


def _is_maintenance_snapshot(snapshot: Any) -> bool:
    producer = str(getattr(snapshot, "producer", "") or "")
    if producer == "system_check":
        return False
    maintenance = getattr(snapshot, "daily_maintenance", {})
    if isinstance(maintenance, dict) and isinstance(maintenance.get("system_check"), dict):
        cards = maintenance.get("cards", [])
        if not cards:
            return False
    return True


def _can_verify_resolution(latest: Any, item: ProblemFingerprint) -> bool:
    if list(getattr(latest, "collection_errors", []) or []):
        return False
    snapshot_status = str(getattr(latest, "snapshot_status", "complete") or "complete")
    if snapshot_status in {"failed", "unknown"}:
        return False
    latest_cards = _cards_by_id(latest)
    if not latest_cards:
        return False
    card_id = item.source_id or _KIND_TO_CARD_ID.get(item.kind, "")
    card = latest_cards.get(card_id)
    if card is None:
        return False
    if str(card.get("error_reason_code", "") or ""):
        return False
    return str(card.get("state", "")) in _VERIFIABLE_CARD_STATES


def _cards_by_id(snapshot: Any) -> dict[str, dict[str, Any]]:
    maintenance = getattr(snapshot, "daily_maintenance", {})
    cards = maintenance.get("cards", []) if isinstance(maintenance, dict) else []
    result: dict[str, dict[str, Any]] = {}
    for card in cards:
        if isinstance(card, dict) and card.get("id"):
            result[str(card["id"])] = card
    return result
