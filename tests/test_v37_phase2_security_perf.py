"""Phase 2 regression tests for security, store integrity, locale safety, and performance."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "loofi-fedora-tweaks"))

from core.actions.contracts import ActionPlan, PolicyDecision
from core.actions.stores import ActionPlanStore, MAX_ACTION_PLANS
from services.security.audit import AuditLogger
from services.security.safety import SafetyManager
from services.system.dashboard import DashboardService
from services.system.system import SystemManager
from utils.boot_analyzer import BootAnalyzer, _parse_systemd_duration
from utils.commands import PrivilegedCommand
from utils.storage import StorageManager


def _make_plan(plan_id: str) -> ActionPlan:
    return ActionPlan(
        plan_id=plan_id,
        action_id="dnf-clean-all",
        parameters={},
        target="45",
        preview=["dnf5", "clean", "all"],
        policy_decision=PolicyDecision(allowed=True, reason_code="preflight_ok", explanation="ok"),
        risk_level="low",
        privileged=True,
        confirmation_policy="explicit",
        recovery_guidance="Safe to re-run.",
        rollback_supported=False,
        digest=f"digest-{plan_id}",
        state="ready",
    )


class TestActionPlanStoreHardening(unittest.TestCase):
    """ActionPlanStore retains pinned plans and never rewrites on get()."""

    def test_pinned_plans_survive_eviction(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = ActionPlanStore(Path(tmp) / "plans.json", max_plans=3)
            pinned = _make_plan("plan-pinned")
            store.save(pinned)
            for idx in range(5):
                store.save(_make_plan(f"plan-{idx}"), pinned_plan_ids={"plan-pinned"})
            self.assertIsNotNone(store.get("plan-pinned"))
            self.assertIsNotNone(store.get("plan-4"))

    def test_default_plan_retention_covers_large_batches(self) -> None:
        self.assertGreaterEqual(MAX_ACTION_PLANS, 200)


class TestAuditLoggerSafety(unittest.TestCase):
    """AuditLogger never falls back to predictable /tmp/loofi-fedora-tweaks."""

    def test_private_temp_fallback_not_predictable_tmp_path(self) -> None:
        AuditLogger.reset()
        try:
            with patch.dict(os.environ, {"LOOFI_AUDIT_DIR": "/nonexistent-ro-dir/loofi-audit"}):
                with patch.object(Path, "mkdir", side_effect=OSError("read-only")):
                    logger = AuditLogger()
                    self.assertNotEqual(str(logger.log_path.parent), "/tmp/loofi-fedora-tweaks")
        finally:
            AuditLogger.reset()


class TestPlatformProfileCaching(unittest.TestCase):
    """SystemManager caches PlatformProfile within TTL and honors invalidation."""

    @patch("core.platform.profile.detect_platform_profile")
    def test_platform_profile_is_cached_until_invalidated(self, mock_detect: MagicMock) -> None:
        fake = MagicMock(is_atomic=False, reboot_pending=False)
        mock_detect.return_value = fake
        SystemManager.invalidate_platform_cache()

        first = SystemManager.get_platform_profile()
        second = SystemManager.get_platform_profile()
        self.assertIs(first, second)
        self.assertEqual(mock_detect.call_count, 1)

        SystemManager.invalidate_platform_cache()
        SystemManager.get_platform_profile()
        self.assertEqual(mock_detect.call_count, 2)


class TestDashboardPerformanceGuards(unittest.TestCase):
    """Dashboard skips sleeping NVIDIA GPUs and caches unchanged maintenance stores."""

    @patch("services.system.dashboard.subprocess.run")
    @patch("services.system.dashboard.shutil.which", return_value="/usr/bin/nvidia-smi")
    def test_suspended_nvidia_gpu_is_not_polled(self, _mock_which: MagicMock, mock_run: MagicMock) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            device = Path(tmp) / "0000:01:00.0"
            (device / "power").mkdir(parents=True)
            (device / "power" / "runtime_status").write_text("suspended\n", encoding="utf-8")
            service = DashboardService()
            readings = service._nvidia("gpu:card1", "NVIDIA", device)
            self.assertEqual(readings[0].status, "unavailable")
            self.assertIn("suspended", readings[0].reason.lower())
            mock_run.assert_not_called()

    def test_maintenance_cache_skips_redundant_disk_reads(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "data"
            data_dir.mkdir(parents=True)
            (data_dir / "action_runs.jsonl").write_text("", encoding="utf-8")
            with patch.dict(os.environ, {"XDG_DATA_HOME": tmp}):
                # StatePaths.data uses XDG_DATA_HOME / "loofi-fedora-tweaks"
                app_dir = Path(tmp) / "loofi-fedora-tweaks"
                app_dir.mkdir(parents=True, exist_ok=True)
                (app_dir / "action_runs.jsonl").write_text("", encoding="utf-8")
                service = DashboardService()
                with patch("services.system.dashboard.ActionRunStore.list_read_only", return_value=[]) as mock_runs:
                    service._maintenance()
                    service._maintenance()
                    self.assertEqual(mock_runs.call_count, 1)
                    service.invalidate_maintenance_cache()
                    service._maintenance()
                    self.assertEqual(mock_runs.call_count, 2)


class TestBootAnalyzerAndStorageHardening(unittest.TestCase):
    """BootAnalyzer and StorageManager handle multi-token durations, LC_ALL=C, NVMe temps, and Btrfs."""

    def test_parse_systemd_duration_multi_token(self) -> None:
        self.assertAlmostEqual(_parse_systemd_duration("1min 2.345s") or 0.0, 62.345, places=3)
        self.assertAlmostEqual(_parse_systemd_duration("452ms") or 0.0, 0.452, places=3)
        self.assertAlmostEqual(_parse_systemd_duration("1h 1min 5s") or 0.0, 3665.0, places=3)

    @patch("utils.boot_analyzer.subprocess.run")
    def test_boot_analyzer_passes_c_locale_and_parses_minutes(self, mock_run: MagicMock) -> None:
        mock_run.return_value = subprocess.CompletedProcess(
            args=["systemd-analyze"],
            returncode=0,
            stdout="Startup finished in 3.2s (firmware) + 1.1s (loader) + 2.5s (kernel) + 1min 4.2s (userspace) = 1min 11.0s\n",
            stderr="",
        )
        stats = BootAnalyzer.get_boot_stats()
        self.assertAlmostEqual(stats.userspace_time or 0.0, 64.2, places=2)
        self.assertAlmostEqual(stats.total_time or 0.0, 71.0, places=2)
        self.assertEqual(mock_run.call_args.kwargs["env"]["LC_ALL"], "C")

    @patch("utils.storage.subprocess.run")
    def test_nvme_temperature_and_btrfs_helpers(self, mock_run: MagicMock) -> None:
        mock_run.return_value = subprocess.CompletedProcess(
            args=["smartctl"],
            returncode=0,
            stdout="Model Number: WD Black SN850X\nSMART overall-health self-assessment test result: PASSED\nTemperature: 38 Celsius\n",
            stderr="",
        )
        health = StorageManager.get_smart_health("/dev/nvme0n1")
        self.assertEqual(health.temperature_c, 38)
        self.assertTrue(health.health_passed)

        mock_run.return_value = subprocess.CompletedProcess(
            args=["btrfs"],
            returncode=0,
            stdout="[/dev/nvme0n1p3].write_io_errs    0\n[/dev/nvme0n1p3].read_io_errs     2\n",
            stderr="",
        )
        stats = StorageManager.get_btrfs_device_stats("/")
        self.assertEqual(stats["status"], "ok")
        self.assertEqual(stats["total_errors"], 2)

    @patch("services.system.SystemManager.get_package_manager", return_value="dnf5")
    def test_privileged_command_dnf_uses_dnf5(self, _mock_pm: MagicMock) -> None:
        binary, args, _ = PrivilegedCommand.dnf("clean")
        self.assertEqual(binary, "pkexec")
        self.assertEqual(args[0], "dnf5")

    @patch("services.security.safety.subprocess.check_call", side_effect=subprocess.CalledProcessError(1, "pgrep"))
    @patch("os.path.exists", side_effect=lambda p: p == "/var/lib/dnf/metadata_lock.pid")
    def test_safety_manager_detects_dnf5_lock_file(self, _mock_exists: MagicMock, _mock_pgrep: MagicMock) -> None:
        self.assertTrue(SafetyManager.check_dnf_lock())


if __name__ == "__main__":
    unittest.main()
