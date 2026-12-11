"""Tests for v12 maintenance trend detection."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "loofi-fedora-tweaks"))

from core.observability import HealthSnapshot, MaintenanceTrendAnalyzer, ProblemFingerprint


def _fp(identifier):
    return ProblemFingerprint(id=identifier, kind="failed-service", title=identifier, summary=identifier, source_id="failed-services")


def _snapshot(timestamp, fingerprints, state="warning"):
    return HealthSnapshot(
        timestamp=timestamp,
        app_version="12.0.0",
        app_codename="Lighthouse",
        fedora_target="44",
        atomic=False,
        daily_maintenance={"cards": [{"id": "failed-services", "state": state}]},
        action_center_summary={},
        problem_fingerprints=fingerprints,
    )


class TestMaintenanceTrendAnalyzer(unittest.TestCase):
    """Trend analyzer detects recurring and resolved issues."""

    def test_recurring_and_resolved_fingerprints(self):
        one = _fp("failed-service:one")
        two = _fp("failed-service:two")
        summary = MaintenanceTrendAnalyzer([
            _snapshot(1.0, [one, two]),
            _snapshot(2.0, [one]),
        ]).analyze()

        self.assertEqual([item.id for item in summary.recurring], ["failed-service:one"])
        self.assertEqual([item.id for item in summary.resolved], ["failed-service:two"])

    def test_worsening_card_state(self):
        summary = MaintenanceTrendAnalyzer([
            _snapshot(1.0, [], state="success"),
            _snapshot(2.0, [], state="blocked"),
        ]).analyze()

        self.assertEqual(summary.worsening, ["failed-services"])

    def test_system_check_snapshot_never_resolves_daily_maintenance_issues(self):
        one = _fp("failed-service:one")
        sc_snapshot = HealthSnapshot(
            timestamp=2.0,
            app_version="37.1.0",
            app_codename="Nexus",
            fedora_target="45",
            atomic=False,
            daily_maintenance={"cards": [], "system_check": {"state": "completed", "findings": []}},
            action_center_summary={},
            problem_fingerprints=[],
            producer="system_check",
            snapshot_status="complete",
        )
        summary = MaintenanceTrendAnalyzer([_snapshot(1.0, [one]), sc_snapshot]).analyze()

        self.assertEqual(summary.skipped_snapshot_count, 1)
        self.assertEqual(summary.resolved, [])
        self.assertEqual([item.id for item in summary.new], ["failed-service:one"])

    def test_error_or_unsupported_card_marks_missing_fingerprint_unverified_not_resolved(self):
        one = _fp("failed-service:one")
        for bad_state in ("error", "unsupported", "blocked", "partial", "unknown"):
            summary = MaintenanceTrendAnalyzer([
                _snapshot(1.0, [one], state="warning"),
                _snapshot(2.0, [], state=bad_state),
            ]).analyze()
            self.assertEqual(summary.resolved, [], f"state={bad_state} must not mark resolved")
            self.assertEqual([item.id for item in summary.unverified], ["failed-service:one"])

    def test_collection_errors_prevent_false_resolution(self):
        one = _fp("failed-service:one")
        broken_latest = HealthSnapshot(
            timestamp=2.0,
            app_version="37.1.0",
            app_codename="Nexus",
            fedora_target="45",
            atomic=False,
            daily_maintenance={"cards": [{"id": "failed-services", "state": "success"}]},
            action_center_summary={},
            problem_fingerprints=[],
            collection_errors=["probe timed out"],
            snapshot_status="partial",
        )
        summary = MaintenanceTrendAnalyzer([_snapshot(1.0, [one]), broken_latest]).analyze()

        self.assertEqual(summary.resolved, [])
        self.assertEqual([item.id for item in summary.unverified], ["failed-service:one"])

    def test_missing_card_in_latest_snapshot_marks_unverified(self):
        one = _fp("failed-service:one")
        incomplete_latest = HealthSnapshot(
            timestamp=2.0,
            app_version="37.1.0",
            app_codename="Nexus",
            fedora_target="45",
            atomic=False,
            daily_maintenance={"cards": [{"id": "disk-usage", "state": "success"}]},
            action_center_summary={},
            problem_fingerprints=[],
        )
        summary = MaintenanceTrendAnalyzer([_snapshot(1.0, [one]), incomplete_latest]).analyze()

        self.assertEqual(summary.resolved, [])
        self.assertEqual([item.id for item in summary.unverified], ["failed-service:one"])

    def test_success_to_unsupported_is_not_worsening(self):
        summary = MaintenanceTrendAnalyzer([
            _snapshot(1.0, [], state="success"),
            _snapshot(2.0, [], state="unsupported"),
        ]).analyze()

        self.assertEqual(summary.worsening, [])

    def test_error_reason_code_blocks_resolution(self):
        one = _fp("failed-service:one")
        errored = HealthSnapshot(
            timestamp=2.0,
            app_version="37.1.0",
            app_codename="Nexus",
            fedora_target="45",
            atomic=False,
            daily_maintenance={"cards": [{"id": "failed-services", "state": "success", "error_reason_code": "probe-timeout"}]},
            action_center_summary={},
            problem_fingerprints=[],
        )
        summary = MaintenanceTrendAnalyzer([_snapshot(1.0, [one]), errored]).analyze()
        self.assertEqual(summary.resolved, [])
        self.assertEqual([item.id for item in summary.unverified], ["failed-service:one"])


if __name__ == "__main__":
    unittest.main()

