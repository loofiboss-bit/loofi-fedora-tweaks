"""Unit tests for the unified read-only SystemContext domain."""

from __future__ import annotations

import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "loofi-fedora-tweaks"))

from core.context import FreshnessInfo, SystemContextService


class TestFreshnessInfo(unittest.TestCase):
    """Freshness classification separates fresh, stale, and unknown timestamps."""

    def test_fresh_stale_and_unknown_timestamps(self) -> None:
        fresh = FreshnessInfo.from_timestamp(1000.0, now=1100.0, ttl_seconds=600.0)
        stale = FreshnessInfo.from_timestamp(1000.0, now=2000.0, ttl_seconds=600.0)
        future = FreshnessInfo.from_timestamp(2500.0, now=2000.0, ttl_seconds=600.0)
        missing = FreshnessInfo.from_timestamp(None, now=2000.0, ttl_seconds=600.0)

        self.assertEqual(fresh.state, "fresh")
        self.assertEqual(stale.state, "stale")
        self.assertEqual(future.state, "unknown")
        self.assertEqual(missing.state, "unknown")


class TestSystemContextService(unittest.TestCase):
    """SystemContextService preserves semantic distinctions without running probes."""

    @patch("subprocess.run")
    def test_build_distinguishes_all_semantic_states_without_subprocesses(self, mock_run: MagicMock) -> None:
        profile = SimpleNamespace(
            fedora_version="45",
            desktop=SimpleNamespace(value="kde"),
            session_type=SimpleNamespace(value="wayland"),
            deployment_backend=SimpleNamespace(value="dnf5"),
        )
        service = SystemContextService(stale_seconds=3600.0)
        ctx = service.build(
            platform_profile=profile,
            maintenance={
                "activity": {"status": "ok", "runs": [{"status": "awaiting_reboot", "sampled_at": 9900.0}]},
                "health": {"status": "partial", "sampled_at": 9900.0, "findings": []},
                "updates": {
                    "status": "ok",
                    "sampled_at": 9900.0,
                    "sources": [{"status": "up_to_date", "stale": False}],
                },
            },
            restart_advice={"state": "unsupported", "sampled_at": 9900.0},
            blueprint_drift={"reference_id": "abc", "drifted_count": 2, "sampled_at": 9900.0},
            now=10000.0,
        )

        self.assertEqual(ctx.fedora_version, "45")
        self.assertEqual(ctx.desktop, "kde")
        self.assertEqual(ctx.source_states["activity"], "finding")
        self.assertEqual(ctx.source_states["health"], "partial")
        self.assertEqual(ctx.source_states["updates"], "verified_success")
        self.assertEqual(ctx.source_states["restart_advice"], "unsupported")
        self.assertEqual(ctx.source_states["blueprint"], "finding")
        mock_run.assert_not_called()

    def test_stale_and_failed_sources_never_become_verified_success(self) -> None:
        service = SystemContextService(stale_seconds=60.0)
        ctx = service.build(
            maintenance={
                "activity": {"status": "error", "detail": "corrupt"},
                "health": {"status": "completed", "sampled_at": 100.0, "findings": []},
                "updates": {"status": "ok", "sampled_at": 100.0, "sources": [{"status": "up_to_date", "stale": True}]},
            },
            now=1000.0,
        )

        self.assertEqual(ctx.source_states["activity"], "failed")
        self.assertEqual(ctx.source_states["health"], "stale")
        self.assertEqual(ctx.source_states["updates"], "stale")
        self.assertEqual(ctx.to_dict()["source_states"]["health"], "stale")


if __name__ == "__main__":
    unittest.main()
