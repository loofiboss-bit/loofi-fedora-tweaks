"""Read-only system context aggregator reusing persisted Loofi observations."""

from __future__ import annotations

import time
from typing import Any, Iterable, Mapping

from core.context.models import FreshnessInfo, ObservationState, SystemContextSnapshot, parse_timestamp
from core.observability.timeline import HealthTimelineStore
from core.observability.trends import MaintenanceTrendAnalyzer
from core.tasks.update_flow import STALE_SECONDS


class SystemContextService:
    """Assemble a single read-only context snapshot without running host probes."""

    def __init__(
        self,
        *,
        timeline_store: HealthTimelineStore | None = None,
        stale_seconds: float = float(STALE_SECONDS),
    ) -> None:
        self._timeline_store = timeline_store
        self._stale_seconds = stale_seconds

    def build(
        self,
        *,
        maintenance: Mapping[str, Any] | None = None,
        metrics: Iterable[Any] = (),
        platform_profile: Any | None = None,
        restart_advice: Mapping[str, Any] | None = None,
        blueprint_drift: Mapping[str, Any] | None = None,
        trend_summary: Mapping[str, Any] | None = None,
        now: float | None = None,
    ) -> SystemContextSnapshot:
        """Project already-collected observations into one semantic snapshot."""
        current_now = float(now if now is not None else time.time())
        maint = dict(maintenance or {})
        metric_tuple = tuple(metrics)

        if trend_summary is not None:
            trends: dict[str, Any] = dict(trend_summary)
        else:
            trends = self._load_trends()

        source_states: dict[str, ObservationState] = {}
        source_freshness: dict[str, FreshnessInfo] = {}

        raw_activity = maint.get("activity")
        activity: Mapping[str, Any] = raw_activity if isinstance(raw_activity, Mapping) else {}
        source_states["activity"], source_freshness["activity"] = self._classify_activity(activity, current_now)

        raw_health = maint.get("health")
        health: Mapping[str, Any] = raw_health if isinstance(raw_health, Mapping) else {}
        source_states["health"], source_freshness["health"] = self._classify_health(health, current_now)

        raw_updates = maint.get("updates")
        updates: Mapping[str, Any] = raw_updates if isinstance(raw_updates, Mapping) else {}
        source_states["updates"], source_freshness["updates"] = self._classify_updates(updates, current_now)

        advice = dict(restart_advice or {})
        if advice:
            source_states["restart_advice"], source_freshness["restart_advice"] = self._classify_restart(
                advice, current_now
            )

        drift = dict(blueprint_drift or {})
        if drift:
            source_states["blueprint"], source_freshness["blueprint"] = self._classify_blueprint(drift, current_now)

        fedora_version = str(getattr(platform_profile, "fedora_version", "") or "")
        desktop = str(getattr(getattr(platform_profile, "desktop", None), "value", "") or "unknown")
        session_type = str(getattr(getattr(platform_profile, "session_type", None), "value", "") or "unknown")
        deployment_mode = str(getattr(getattr(platform_profile, "deployment_backend", None), "value", "") or "unknown")

        return SystemContextSnapshot(
            collected_at=current_now,
            fedora_version=fedora_version,
            desktop=desktop,
            session_type=session_type,
            deployment_mode=deployment_mode,
            maintenance=maint,
            metrics=metric_tuple,
            trend_summary=trends,
            restart_advice=advice,
            blueprint_drift=drift,
            source_states=source_states,
            source_freshness=source_freshness,
        )

    def _load_trends(self) -> dict[str, Any]:
        if self._timeline_store is None:
            return {}
        try:
            snapshots = self._timeline_store.load()
        except (OSError, ValueError, TypeError):
            return {"status": "failed"}
        if not snapshots:
            return {}
        return MaintenanceTrendAnalyzer(snapshots).analyze().to_dict()

    def _classify_activity(
        self,
        activity: Mapping[str, Any],
        now: float,
    ) -> tuple[ObservationState, FreshnessInfo]:
        status = str(activity.get("status", "") or "")
        runs = activity.get("runs", ()) or ()
        latest_stamp = activity.get("sampled_at")
        if runs and isinstance(runs, (list, tuple)):
            timestamps: list[float] = []
            for item in runs:
                if isinstance(item, Mapping):
                    parsed = parse_timestamp(item.get("sampled_at"))
                    if parsed is not None:
                        timestamps.append(parsed)
            if timestamps:
                latest_stamp = max(timestamps)
        freshness = FreshnessInfo.from_timestamp(latest_stamp, now=now, ttl_seconds=self._stale_seconds)
        if status == "error":
            return "failed", freshness
        if not runs and status in {"", "empty", "unknown"}:
            return "unknown", freshness
        run_statuses = {str(r.get("status", "")) for r in runs if isinstance(r, Mapping)}
        if run_statuses & {"failed", "verification_failed", "interrupted", "awaiting_reboot", "verifying"}:
            return "finding", freshness
        if freshness.state != "fresh":
            return ("stale" if freshness.state == "stale" else "unknown"), freshness
        if status != "succeeded" or not activity.get("verified"):
            return "unknown", freshness
        return "verified_success", freshness

    def _classify_health(
        self,
        health: Mapping[str, Any],
        now: float,
    ) -> tuple[ObservationState, FreshnessInfo]:
        status = str(health.get("status", "") or "")
        freshness = FreshnessInfo.from_timestamp(health.get("sampled_at"), now=now, ttl_seconds=self._stale_seconds)
        if status == "error" or status == "failed":
            return "failed", freshness
        if status == "unsupported":
            return "unsupported", freshness
        if status == "partial":
            return "partial", freshness
        if status not in {"completed", "ok", "healthy"}:
            return "unknown", freshness
        if freshness.state != "fresh":
            return ("stale" if freshness.state == "stale" else "unknown"), freshness
        findings = health.get("findings", ()) or ()
        if any(isinstance(item, Mapping) and item.get("severity") in {"critical", "warning"} for item in findings):
            return "finding", freshness
        return "verified_success", freshness

    def _classify_updates(
        self,
        updates: Mapping[str, Any],
        now: float,
    ) -> tuple[ObservationState, FreshnessInfo]:
        status = str(updates.get("status", "") or "")
        freshness = FreshnessInfo.from_timestamp(updates.get("sampled_at"), now=now, ttl_seconds=self._stale_seconds)
        if status == "error":
            return "failed", freshness
        sources = updates.get("sources", ()) or ()
        if not sources:
            return "unknown", freshness
        if any(isinstance(s, Mapping) and s.get("status") == "error" for s in sources):
            return "partial", freshness
        if freshness.state == "stale" or any(isinstance(s, Mapping) and s.get("stale") for s in sources):
            return "stale", freshness
        if any(isinstance(s, Mapping) and s.get("status") == "available" and int(s.get("count", 0) or 0) > 0 for s in sources):
            return "finding", freshness
        if freshness.state == "fresh" and all(isinstance(s, Mapping) and s.get("status") in {"up_to_date", "current", "none"} for s in sources):
            return "verified_success", freshness
        return "unknown", freshness

    def _classify_restart(
        self,
        advice: Mapping[str, Any],
        now: float,
    ) -> tuple[ObservationState, FreshnessInfo]:
        state = str(advice.get("state", "") or "")
        freshness = FreshnessInfo.from_timestamp(advice.get("sampled_at"), now=now, ttl_seconds=self._stale_seconds)
        if state == "unsupported":
            return "unsupported", freshness
        if state == "error":
            return "failed", freshness
        if state == "unknown" or freshness.state == "stale":
            return ("stale" if freshness.state == "stale" else "unknown"), freshness
        if bool(advice.get("reboot_required")):
            return "finding", freshness
        return "verified_success", freshness

    def _classify_blueprint(
        self,
        drift: Mapping[str, Any],
        now: float,
    ) -> tuple[ObservationState, FreshnessInfo]:
        freshness = FreshnessInfo.from_timestamp(drift.get("sampled_at"), now=now, ttl_seconds=self._stale_seconds)
        if str(drift.get("status", "")) == "error":
            return "failed", freshness
        if freshness.state != "fresh":
            return ("stale" if freshness.state == "stale" else "unknown"), freshness
        if int(drift.get("unknown_count", 0) or 0) > 0 or int(drift.get("incompatible_count", 0) or 0) > 0:
            return "partial", freshness
        if (
            int(drift.get("drifted_count", 0) or 0) > 0
            or int(drift.get("missing_count", 0) or 0) > 0
            or int(drift.get("conflict_count", 0) or 0) > 0
        ):
            return "finding", freshness
        if drift.get("reference_id"):
            return "verified_success", freshness
        return "unknown", freshness
