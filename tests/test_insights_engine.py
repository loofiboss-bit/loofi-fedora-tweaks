"""Unit and CLI contract tests for the local deterministic System Insights engine."""

from __future__ import annotations

import json
import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "loofi-fedora-tweaks"))

from cli.commands.insights_commands import handle_insights
from cli.parser import build_parser
from core.context import SystemContextService
from core.insights import InsightsEngine
from core.tasks.next_steps import next_steps


class TestInsightsEngine(unittest.TestCase):
    """InsightsEngine emits explainable, prioritized insights without fabricated warnings."""

    def test_every_insight_includes_why_evidence_freshness_benefit_and_route(self) -> None:
        metric = SimpleNamespace(id="storage:/", status="ready", value=96.0, sampled_at=9950.0)
        ctx = SystemContextService().build(
            maintenance={
                "activity": {
                    "status": "ok",
                    "runs": [
                        {"status": "awaiting_reboot", "action_id": "offline-system-update", "run_id": "run-1", "sampled_at": 9900.0},
                        {"status": "failed", "action_id": "dnf-clean-all", "run_id": "run-2", "sampled_at": 9920.0},
                    ],
                },
                "health": {"status": "completed", "sampled_at": 9900.0, "findings": []},
                "updates": {
                    "status": "ok",
                    "sampled_at": 9900.0,
                    "sources": [{"source": "system", "status": "available", "count": 4, "stale": False, "sampled_at": 9900.0}],
                },
            },
            metrics=(metric,),
            trend_summary={
                "latest_snapshot_id": "9950.0",
                "recurring": [{"id": "failed-service:1", "title": "Failed unit: bluetooth.service"}],
                "worsening": ["failed-services"],
                "summary": "1 recurring issue(s) need review.",
            },
            blueprint_drift={
                "reference_id": "ref-1",
                "reference_name": "Workstation Base",
                "drifted_count": 2,
                "missing_count": 1,
                "conflict_count": 0,
                "sampled_at": 9950.0,
            },
            now=10000.0,
        )
        insights = InsightsEngine().evaluate(ctx)

        ids = [item.id for item in insights]
        self.assertEqual(ids[:5], ["pending", "failed", "health", "health-trend", "updates"])
        self.assertIn("blueprint-drift", ids)
        for item in insights:
            self.assertTrue(item.why)
            self.assertTrue(item.evidence)
            self.assertTrue(item.benefit)
            self.assertTrue(item.route)
            self.assertTrue(item.dismiss_key)

    def test_dismiss_key_suppresses_matching_evidence_and_resurfaces_on_change(self) -> None:
        ctx_one = SystemContextService().build(
            blueprint_drift={"reference_id": "r1", "reference_name": "Base", "drifted_count": 1, "sampled_at": 9990.0},
            maintenance={"health": {"status": "completed", "sampled_at": 9990.0}, "updates": {"status": "ok", "sources": [{"source": "system", "status": "up_to_date", "stale": False, "sampled_at": 9990.0}]}},
            now=10000.0,
        )
        first = InsightsEngine().evaluate(ctx_one)
        drift_item = next(item for item in first if item.id == "blueprint-drift")

        suppressed = InsightsEngine().evaluate(ctx_one, dismissed_keys={drift_item.dismiss_key})
        self.assertNotIn("blueprint-drift", [item.id for item in suppressed])

        ctx_two = SystemContextService().build(
            blueprint_drift={"reference_id": "r1", "reference_name": "Base", "drifted_count": 3, "sampled_at": 9995.0},
            maintenance=ctx_one.maintenance,
            now=10000.0,
        )
        resurfaced = InsightsEngine().evaluate(ctx_two, dismissed_keys={drift_item.dismiss_key})
        self.assertIn("blueprint-drift", [item.id for item in resurfaced])

    def test_unsupported_and_empty_sources_never_fabricate_critical_or_attention_warnings(self) -> None:
        ctx = SystemContextService().build(
            maintenance={"health": {"status": "unsupported"}, "updates": {"status": "unchecked", "sources": []}},
            restart_advice={"state": "unsupported", "reboot_required": True, "sampled_at": 9990.0},
            trend_summary={"status": "failed"},
            now=10000.0,
        )
        insights = InsightsEngine().evaluate(ctx)
        self.assertTrue(all(item.severity == "info" for item in insights))
        self.assertNotIn("restart-advised", [item.id for item in insights])

    def test_next_steps_projects_from_insights_engine(self) -> None:
        steps = next_steps(
            {
                "activity": {"status": "ok", "runs": [{"status": "failed", "action_id": "dnf-clean-all", "run_id": "r9", "sampled_at": 9900.0}]},
                "health": {"status": "completed", "sampled_at": 9900.0, "findings": []},
                "updates": {"status": "ok", "sampled_at": 9900.0, "sources": [{"source": "system", "status": "up_to_date", "stale": False, "sampled_at": 9900.0}]},
            },
            now=10000.0,
        )
        self.assertEqual(steps[0].id, "failed")
        self.assertEqual(steps[0].context.run_id if steps[0].context else "", "r9")
        self.assertTrue(steps[0].benefit)


class TestInsightsCLI(unittest.TestCase):
    """CLI `insights` parses cleanly and emits structured JSON."""

    def test_parser_accepts_insights_command(self) -> None:
        args = build_parser().parse_args(["insights", "--json", "--category", "storage"])
        self.assertEqual(args.command, "insights")
        self.assertTrue(args.json)
        self.assertEqual(args.category, "storage")

    @patch("cli.commands.insights_commands.SystemManager.get_platform_profile")
    def test_handle_insights_json_output(self, mock_profile: MagicMock) -> None:
        mock_profile.return_value = SimpleNamespace(
            fedora_version="45",
            desktop=SimpleNamespace(value="kde"),
            session_type=SimpleNamespace(value="wayland"),
            deployment_backend=SimpleNamespace(value="dnf5"),
        )
        dashboard = MagicMock()
        dashboard._maintenance.return_value = {"health": {"status": "unchecked"}, "updates": {"status": "unchecked", "sources": []}}
        timeline = MagicMock()
        timeline.load.return_value = []
        captured: list[dict] = []

        rc = handle_insights(
            SimpleNamespace(category=None),
            json_output=True,
            output_json=captured.append,
            print_fn=lambda _line: None,
            dashboard_service=dashboard,
            timeline_store=timeline,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(captured[0]["schema"], "loofi.insights/v1")
        self.assertTrue(json.dumps(captured[0]))

    @patch("cli.commands.insights_commands.SystemManager.get_platform_profile")
    def test_handle_insights_text_output_and_category_filter(self, mock_profile: MagicMock) -> None:
        mock_profile.return_value = SimpleNamespace(
            fedora_version="45",
            desktop=SimpleNamespace(value="kde"),
            session_type=SimpleNamespace(value="wayland"),
            deployment_backend=SimpleNamespace(value="dnf5"),
        )
        dashboard = MagicMock()
        dashboard._maintenance.return_value = {
            "activity": {"status": "ok", "runs": [{"status": "failed", "action_id": "dnf-clean-all", "run_id": "r1", "sampled_at": 9900.0}]},
            "health": {"status": "completed", "sampled_at": 9900.0, "findings": []},
            "updates": {"status": "ok", "sampled_at": 9900.0, "sources": []},
        }
        timeline = MagicMock()
        timeline.load.return_value = []
        lines: list[str] = []

        rc = handle_insights(
            SimpleNamespace(category=None),
            json_output=False,
            output_json=lambda _p: None,
            print_fn=lines.append,
            dashboard_service=dashboard,
            timeline_store=timeline,
        )
        self.assertEqual(rc, 0)
        self.assertTrue(any("FAILED" in line.upper() or "failed" in line.lower() for line in lines))
        self.assertTrue(any("Benefit:" in line for line in lines))

        empty_lines: list[str] = []
        rc_empty = handle_insights(
            SimpleNamespace(category="nonexistent_category"),
            json_output=False,
            output_json=lambda _p: None,
            print_fn=empty_lines.append,
            dashboard_service=dashboard,
            timeline_store=timeline,
        )
        self.assertEqual(rc_empty, 0)
        self.assertEqual(empty_lines, ["No actionable system insights based on current local observations."])


if __name__ == "__main__":
    unittest.main()
