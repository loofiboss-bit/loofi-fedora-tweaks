"""Read-only CLI handler for local explainable System Insights."""

from __future__ import annotations

import time
from typing import Any, Callable, cast

from core.context.service import SystemContextService
from core.insights.engine import InsightsEngine
from core.insights.models import InsightCategory
from core.observability.timeline import HealthTimelineStore
from services.system.dashboard import DashboardService
from services.system.system import SystemManager


def handle_insights(
    args: Any,
    *,
    json_output: bool,
    output_json: Callable[[dict[str, Any]], None],
    print_fn: Callable[[str], None],
    dashboard_service: DashboardService | None = None,
    timeline_store: HealthTimelineStore | None = None,
) -> int:
    """Evaluate and print explainable local insights from saved observations."""
    service = dashboard_service or DashboardService()
    maintenance = service._maintenance()
    profile = SystemManager.get_platform_profile()
    drift = {}
    identifier = maintenance.get("blueprint_reference", {}).get("id")
    if isinstance(identifier, str) and identifier:
        from core.tasks.setup_intelligence import inspect_active_reference
        try:
            report = inspect_active_reference(identifier, lambda: False)
            if report is not None:
                drift = report.to_context_summary()
        except (OSError, RuntimeError, ValueError):
            # One unreadable reference must not hide independent system insights.
            drift = {"reference_id": identifier, "sampled_at": 0}
    context = SystemContextService(timeline_store=timeline_store or HealthTimelineStore()).build(
        maintenance=maintenance,
        blueprint_drift=drift,
        trend_summary=None if timeline_store is not None else maintenance.get("trend_summary", {}),
        platform_profile=profile,
        now=time.time(),
    )
    raw_category = getattr(args, "category", None)
    category = cast(InsightCategory, raw_category) if raw_category else None
    insights = InsightsEngine().evaluate(context, category=category)

    if json_output:
        output_json(
            {
                "schema": "loofi.insights/v1",
                "collected_at": context.collected_at,
                "source_states": dict(context.source_states),
                "insights": [item.to_dict() for item in insights],
            }
        )
        return 0

    if not insights:
        print_fn("No actionable system insights based on current local observations.")
        return 0

    for idx, item in enumerate(insights, start=1):
        print_fn(f"{idx}. [{item.severity.upper()}] {item.title}")
        print_fn(f"   Why: {item.why}")
        if item.evidence:
            evidence_text = "; ".join(f"{e.label}={e.value}" for e in item.evidence)
            print_fn(f"   Evidence: {evidence_text} (freshness: {item.freshness.state})")
        print_fn(f"   Benefit: {item.benefit}")
        print_fn(f"   Next: {item.button} -> {item.route}")
    return 0
