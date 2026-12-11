"""Immutable models for explainable local System Insights."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any, Literal

from core.context.models import FreshnessInfo

InsightCategory = Literal[
    "reboot_verification",
    "failed_operation",
    "maintenance",
    "health_trend",
    "storage",
    "config_drift",
    "updates_repos",
    "platform_hardware",
    "workflow",
]

InsightSeverity = Literal["critical", "attention", "info"]


@dataclass(frozen=True)
class InsightEvidence:
    """One verified or bounded evidence item supporting a SystemInsight."""

    source: str
    label: str
    value: str
    claim_type: Literal["verified_observation", "possible_correlation", "hypothesis"] = "verified_observation"

    def to_dict(self) -> dict[str, str]:
        return {
            "source": self.source,
            "label": self.label,
            "value": self.value,
            "claim_type": self.claim_type,
        }


@dataclass(frozen=True)
class SystemInsight:
    """An explainable, navigation-only system recommendation."""

    id: str
    category: InsightCategory
    priority: int
    severity: InsightSeverity
    title: str
    why: str
    evidence: tuple[InsightEvidence, ...]
    freshness: FreshnessInfo
    benefit: str
    route: str
    button: str
    context: dict[str, str]
    dismiss_key: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "category": self.category,
            "priority": self.priority,
            "severity": self.severity,
            "title": self.title,
            "why": self.why,
            "evidence": [item.to_dict() for item in self.evidence],
            "freshness": self.freshness.to_dict(),
            "benefit": self.benefit,
            "route": self.route,
            "button": self.button,
            "context": dict(self.context),
            "dismiss_key": self.dismiss_key,
        }


def build_dismiss_key(insight_id: str, evidence: tuple[InsightEvidence, ...]) -> str:
    """Create an evidence-bound dismiss token so worsening state re-surfaces the insight."""
    payload = "|".join(f"{e.source}:{e.label}:{e.value}" for e in evidence)
    digest = hashlib.sha256(f"{insight_id}|{payload}".encode("utf-8")).hexdigest()[:12]
    return f"{insight_id}:{digest}"
