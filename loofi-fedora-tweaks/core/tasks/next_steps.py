"""Read-only suggestions derived from collected observations, never commands."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from core.context.models import parse_timestamp
from core.context.service import SystemContextService
from core.insights.engine import InsightsEngine
from core.insights.models import SystemInsight
from core.tasks.update_flow import STALE_SECONDS


@dataclass(frozen=True)
class NextStepContext:
    """Inert, typed identifiers for an existing destination."""
    run_id: str = ""
    update_source: str = ""
    symptom: str = ""
    session_id: str = ""
    subview: str = ""
    setup_id: str = ""
    section: str = ""
    installation: str = ""
    ref: str = ""

    def to_dict(self) -> dict[str, Any]:
        values = (
            ("run_id", self.run_id),
            ("update_source", self.update_source),
            ("symptom", self.symptom),
            ("session_id", self.session_id),
            ("subview", self.subview),
            ("setup_id", self.setup_id),
            ("section", self.section),
            ("installation", self.installation),
        )
        result: dict[str, Any] = {key: value for key, value in values if value}
        if self.ref:
            result["refs"] = [self.ref]
        return result


@dataclass(frozen=True)
class NextStep:
    id: str
    title: str
    reason: str
    route: str
    button: str
    sampled_at: float | None = None
    context: NextStepContext | None = None
    severity: str = "info"
    benefit: str = ""
    evidence: tuple[tuple[str, str], ...] = ()
    category: str = "workflow"
    sources: tuple[str, ...] = ()


def _timestamp(value: object) -> float | None:
    return parse_timestamp(value)


def _fresh(value: object, now: float) -> bool:
    stamp = _timestamp(value)
    return stamp is not None and 0 <= now - stamp <= STALE_SECONDS


def insight_to_next_step(insight: SystemInsight) -> NextStep:
    """Project one SystemInsight into a navigation-only NextStep."""
    ctx_map = insight.context
    context: NextStepContext | None = None
    if ctx_map:
        context = NextStepContext(
            run_id=ctx_map.get("run_id", ""),
            update_source=ctx_map.get("update_source", ""),
            symptom=ctx_map.get("symptom", ""),
            session_id=ctx_map.get("session_id", ""),
            subview=ctx_map.get("subview", ""),
            setup_id=ctx_map.get("setup_id", ""),
            section=ctx_map.get("section", ""),
            installation=ctx_map.get("installation", ""),
            ref=ctx_map.get("ref", ""),
        )
    return NextStep(
        id=insight.id,
        title=insight.title,
        reason=insight.why,
        route=insight.route,
        button=insight.button,
        sampled_at=insight.freshness.sampled_at,
        context=context,
        severity=insight.severity,
        benefit=insight.benefit,
        evidence=tuple((e.label, e.value) for e in insight.evidence),
        category=insight.category,
        sources=tuple(dict.fromkeys(e.source for e in insight.evidence)),
    )


def all_insights(
    maintenance: Mapping[str, Any],
    metrics: Any = (),
    *,
    now: float,
    trend_summary: Mapping[str, Any] | None = None,
    restart_advice: Mapping[str, Any] | None = None,
    blueprint_drift: Mapping[str, Any] | None = None,
) -> tuple[SystemInsight, ...]:
    """Evaluate all prioritized SystemInsights from collected observations."""
    ctx = SystemContextService().build(
        maintenance=maintenance,
        metrics=metrics,
        trend_summary=trend_summary if trend_summary is not None else maintenance.get("trend_summary", {}),
        restart_advice=restart_advice or {},
        blueprint_drift=blueprint_drift if blueprint_drift is not None else maintenance.get("blueprint_drift", {}),
        now=now,
    )
    return InsightsEngine().evaluate(ctx)


def next_steps(maintenance: Mapping, metrics=(), *, now: float, limit: int = 3) -> tuple[NextStep, ...]:
    """Return at most `limit` navigation-only suggestions in priority order."""
    insights = all_insights(maintenance, metrics, now=now)
    return tuple(insight_to_next_step(item) for item in insights[: max(1, limit)])
