"""Local, deterministic, explainable System Insights engine."""

from core.insights.engine import InsightsEngine
from core.insights.models import (
    InsightCategory,
    InsightEvidence,
    InsightSeverity,
    SystemInsight,
)

__all__ = [
    "InsightCategory",
    "InsightEvidence",
    "InsightSeverity",
    "InsightsEngine",
    "SystemInsight",
]
