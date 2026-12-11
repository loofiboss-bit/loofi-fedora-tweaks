"""Immutable semantic models for the unified system context."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal, Mapping

ObservationState = Literal[
    "verified_success",
    "finding",
    "partial",
    "unsupported",
    "stale",
    "failed",
    "unknown",
]

FreshnessState = Literal["fresh", "stale", "unknown"]


@dataclass(frozen=True)
class FreshnessInfo:
    """Explicit timestamp and freshness classification for an observation."""

    state: FreshnessState
    sampled_at: float | None = None
    age_seconds: float | None = None
    ttl_seconds: float = 0.0

    @classmethod
    def from_timestamp(
        cls,
        value: object,
        *,
        now: float,
        ttl_seconds: float,
    ) -> "FreshnessInfo":
        stamp = parse_timestamp(value)
        if stamp is None:
            return cls(state="unknown", sampled_at=None, age_seconds=None, ttl_seconds=ttl_seconds)
        age = now - stamp
        if age < 0:
            return cls(state="unknown", sampled_at=None, age_seconds=None, ttl_seconds=ttl_seconds)
        state: FreshnessState = "fresh" if age <= ttl_seconds else "stale"
        return cls(state=state, sampled_at=stamp, age_seconds=round(age, 2), ttl_seconds=ttl_seconds)

    def to_dict(self) -> dict[str, Any]:
        return {
            "state": self.state,
            "sampled_at": self.sampled_at,
            "age_seconds": self.age_seconds,
            "ttl_seconds": self.ttl_seconds,
        }


def parse_timestamp(value: object) -> float | None:
    """Return a positive finite UNIX timestamp or None."""
    if isinstance(value, datetime):
        value = value.timestamp()
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value > 0:
        return float(value)
    return None


@dataclass(frozen=True)
class SystemContextSnapshot:
    """Bounded, read-only aggregation of currently available system evidence."""

    collected_at: float
    fedora_version: str = ""
    desktop: str = "unknown"
    session_type: str = "unknown"
    deployment_mode: str = "unknown"
    maintenance: Mapping[str, Any] = field(default_factory=dict)
    metrics: tuple[Any, ...] = ()
    trend_summary: Mapping[str, Any] = field(default_factory=dict)
    restart_advice: Mapping[str, Any] = field(default_factory=dict)
    blueprint_drift: Mapping[str, Any] = field(default_factory=dict)
    source_states: Mapping[str, ObservationState] = field(default_factory=dict)
    source_freshness: Mapping[str, FreshnessInfo] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "collected_at": self.collected_at,
            "fedora_version": self.fedora_version,
            "desktop": self.desktop,
            "session_type": self.session_type,
            "deployment_mode": self.deployment_mode,
            "trend_summary": dict(self.trend_summary),
            "restart_advice": dict(self.restart_advice),
            "blueprint_drift": dict(self.blueprint_drift),
            "source_states": dict(self.source_states),
            "source_freshness": {k: v.to_dict() for k, v in self.source_freshness.items()},
        }
