"""Tests for release readiness and support bundle compatibility."""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "loofi-fedora-tweaks"))

import cli.main as cli_mod
from core.diagnostics.fedora44_readiness import (
    Fedora44Readiness,
    Fedora44ReadinessReport,
    ReadinessCheck,
    ReadinessRecommendation,
    ReleaseReadiness,
    TARGETS,
)
from core.diagnostics.readiness_actions import ReadinessActionService
from core.fedora_release_policy import FEDORA_RELEASE_POLICY
from core.executor.action_result import ActionResult
from core.export.support_bundle_v3 import SupportBundleV3
from core.export.support_bundle_v5 import SupportBundleV5
from core.platform.profile import (
    DeploymentBackend,
    DesktopEnvironment,
    PlatformProfile,
    SessionType,
)
from services.system import SystemManager
from services.desktop.kde44 import KDE44DesktopInfo, KDE44DesktopService
from services.package.dnf5_health import DNF5HealthReport, DNF5HealthService, RepoRisk


def _passing_desktop():
    return KDE44DesktopInfo(
        plasma_version="6.4.0",
        qt_version="6.9.0",
        session_type="wayland",
        desktop="KDE",
        display_manager="SDDM",
        display_manager_active=True,
        display_manager_detail="sddm active",
    )


def _passing_package():
    return DNF5HealthReport(
        package_manager="dnf5",
        dnf5_available=True,
        dnf_available=True,
        packagekit_active=True,
        packagekit_detail="active",
        dnf_locked=False,
        lock_detail="No locks",
        repo_probe_ok=True,
        repo_probe_detail="fedora updates",
        repo_risks=[],
    )


def _passing_profile():
    """Return a deterministic Fedora KDE profile for host-independent tests."""
    return PlatformProfile(
        os_id="fedora",
        fedora_version=44,
        variant_id="workstation",
        variant_name="Fedora Workstation",
        architecture="x86_64",
        desktop=DesktopEnvironment.KDE,
        session_type=SessionType.WAYLAND,
        deployment_backend=DeploymentBackend.DNF5,
        is_atomic=False,
        reboot_pending=False,
        package_manager_command="dnf5",
    )


class TestFedoraVersionReadiness(unittest.TestCase):
    """Fedora version parsing is host-independent."""

    def test_fedora44_passes(self):
        check = Fedora44Readiness._fedora_version_check(
            {"ID": "fedora", "VERSION_ID": "44", "PRETTY_NAME": "Fedora Linux 44 (KDE Plasma)"}
        )
        self.assertEqual(check.status, "pass")
        self.assertIn("supported", check.summary)

    def test_fedora43_is_best_effort_warning(self):
        check = Fedora44Readiness._fedora_version_check(
            {"ID": "fedora", "VERSION_ID": "43", "PRETTY_NAME": "Fedora Linux 43 (KDE Plasma)"}
        )
        self.assertEqual(check.status, "warning")
        self.assertIn("best-effort", check.summary)

    def test_unknown_release_errors(self):
        check = Fedora44Readiness._fedora_version_check({})
        self.assertEqual(check.status, "error")

    def test_release_targets_include_preview_profile(self):
        target = TARGETS[FEDORA_RELEASE_POLICY.preview_target]
        self.assertFalse(target.supported)
        self.assertTrue(target.preview)
        self.assertEqual(target.status_label, "Preview planning profile")
        self.assertTrue(target.important_changes)
        self.assertTrue(target.known_risks)

    def test_fedora45_is_default_supported_target(self):
        self.assertEqual(ReleaseReadiness.TARGET_KEY, FEDORA_RELEASE_POLICY.stable_target)
        self.assertEqual(ReadinessActionService.DEFAULT_TARGET, FEDORA_RELEASE_POLICY.stable_target)
        default_target = ReleaseReadiness.get_target(ReleaseReadiness.TARGET_KEY)
        self.assertEqual(default_target.key, "45")
        self.assertTrue(default_target.supported)
        self.assertFalse(default_target.preview)

    def test_preview_target_accepts_previous_stable_context(self):
        check = ReleaseReadiness._fedora_version_check(
            {"ID": "fedora", "VERSION_ID": "45", "PRETTY_NAME": "Fedora Linux 45 (KDE Plasma)"},
            TARGETS[FEDORA_RELEASE_POLICY.preview_target],
        )
        self.assertEqual(check.status, "info")
        self.assertIn("preview", check.beginner_guidance.lower())

    @patch("core.diagnostics.release_readiness.SystemManager.is_atomic", return_value=False)
    @patch("core.diagnostics.release_readiness.cached_which", return_value=None)
    @patch("core.diagnostics.release_readiness.ReleaseReadiness._run", return_value=None)
    @patch("core.diagnostics.release_readiness.glob.glob", return_value=["/etc/yum.repos.d/copr.repo"])
    def test_fedora45_upgrade_checks_include_preview_topics(self, _mock_glob, _mock_run, _mock_which, _mock_atomic):
        package = _passing_package()
        package.repo_risks = [
            RepoRisk(
                repo_id="copr:<host>:<user>:test",
                source="/etc/yum.repos.d/copr.repo",
                risk="warning",
                reason="COPR",
            )
        ]
        checks = ReleaseReadiness._fedora45_upgrade_checks(package)
        check_ids = {check.id for check in checks}
        self.assertIn("fedora45-repo-config-layout", check_ids)
        self.assertIn("fedora45-python315-setuptools", check_ids)
        self.assertIn("fedora45-pyqt6-qt-packaging", check_ids)
        self.assertIn("fedora45-networkmanager-ipv6-mostly", check_ids)
        self.assertIn("fedora45-plasma-wayland-session", check_ids)
        self.assertIn("fedora45-podman6", check_ids)
        self.assertIn("fedora45-atomic-flatpak-filtering", check_ids)
        self.assertIn("fedora45-rpm-openssl-compat", check_ids)
        self.assertIn("fedora45-packagekit-dnf5-consistency", check_ids)
        repo_check = next(check for check in checks if check.id == "fedora45-repo-config-layout")
        self.assertEqual(repo_check.severity, "warning")

    @patch.object(SystemManager, "get_platform_profile", return_value=_passing_profile())
    @patch.object(ReleaseReadiness, "_tls_check")
    @patch.object(ReleaseReadiness, "_flatpak_check")
    @patch.object(ReleaseReadiness, "_nvidia_check")
    @patch.object(ReleaseReadiness, "_atomic_check")
    @patch("core.diagnostics.release_readiness.DNF5HealthService.collect")
    @patch("core.diagnostics.release_readiness.KDE44DesktopService.collect")
    @patch.object(ReleaseReadiness, "_os_release")
    def test_run_without_target_uses_fedora44_not_preview(
        self,
        mock_os_release,
        mock_desktop,
        mock_package,
        mock_atomic,
        mock_nvidia,
        mock_flatpak,
        mock_tls,
        _mock_profile,
    ):
        mock_os_release.return_value = {"ID": "fedora", "VERSION_ID": "44", "PRETTY_NAME": "Fedora Linux 44"}
        mock_desktop.return_value = _passing_desktop()
        mock_package.return_value = _passing_package()
        for mock_check, cid in (
            (mock_atomic, "atomic-status"),
            (mock_nvidia, "nvidia-akmods-secureboot"),
            (mock_flatpak, "flatpak-kde-runtimes"),
            (mock_tls, "tls-cert-compat"),
        ):
            mock_check.return_value = ReadinessCheck(
                id=cid,
                title=cid,
                category="system",
                status="pass",
                severity="info",
                summary="ok",
                beginner_guidance="ok",
            )

        report = ReleaseReadiness.run()
        self.assertEqual(report.target_metadata.key, FEDORA_RELEASE_POLICY.stable_target)
        self.assertEqual(report.target, f"Fedora {FEDORA_RELEASE_POLICY.stable_release}")
        self.assertNotEqual(report.status, "preview")

    @patch.object(SystemManager, "get_platform_profile", return_value=_passing_profile())
    @patch.object(ReleaseReadiness, "_fedora45_upgrade_checks", return_value=[])
    @patch.object(ReleaseReadiness, "_tls_check")
    @patch.object(ReleaseReadiness, "_flatpak_check")
    @patch.object(ReleaseReadiness, "_nvidia_check")
    @patch.object(ReleaseReadiness, "_atomic_check")
    @patch("core.diagnostics.release_readiness.DNF5HealthService.collect")
    @patch("core.diagnostics.release_readiness.KDE44DesktopService.collect")
    @patch.object(ReleaseReadiness, "_os_release")
    def test_run_upgrade_plan_records_mode(
        self,
        mock_os_release,
        mock_desktop,
        mock_package,
        mock_atomic,
        mock_nvidia,
        mock_flatpak,
        mock_tls,
        mock_f45,
        _mock_profile,
    ):
        mock_os_release.return_value = {"ID": "fedora", "VERSION_ID": "44", "PRETTY_NAME": "Fedora Linux 44"}
        mock_desktop.return_value = _passing_desktop()
        mock_package.return_value = _passing_package()
        for mock_check, cid in (
            (mock_atomic, "atomic-status"),
            (mock_nvidia, "nvidia-akmods-secureboot"),
            (mock_flatpak, "flatpak-kde-runtimes"),
            (mock_tls, "tls-cert-compat"),
        ):
            mock_check.return_value = ReadinessCheck(
                id=cid,
                title=cid,
                category="system",
                status="pass",
                severity="info",
                summary="ok",
                beginner_guidance="ok",
            )

        report = ReleaseReadiness.run(FEDORA_RELEASE_POLICY.preview_target, mode="upgrade-plan")
        self.assertEqual(report.mode, "upgrade-plan")
        self.assertEqual(report.status, "preview")
        self.assertEqual(report.target_metadata.key, FEDORA_RELEASE_POLICY.preview_target)
        mock_f45.assert_called_once()


class TestFedora44ReadinessAggregation(unittest.TestCase):
    """Readiness aggregation uses mocked service state only."""

    @patch.object(KDE44DesktopService, "_run", return_value="6.7.3")
    def test_plasma_version_uses_display_independent_package_metadata(self, mock_run):
        self.assertEqual(KDE44DesktopService.get_plasma_version(), "6.7.3")
        mock_run.assert_called_once_with(
            ["rpm", "-q", "--qf", "%{VERSION}\\n", "plasma-workspace"]
        )

    def test_qmake_output_prefers_qt_version_line(self):
        output = "QMake version 3.1\nUsing Qt version 6.10.1 in /usr/lib64"
        self.assertEqual(KDE44DesktopService._extract_qt_version(output), "6.10.1")

    @patch.object(SystemManager, "get_platform_profile", return_value=_passing_profile())
    @patch.object(Fedora44Readiness, "_tls_check")
    @patch.object(Fedora44Readiness, "_flatpak_check")
    @patch.object(Fedora44Readiness, "_nvidia_check")
    @patch.object(Fedora44Readiness, "_atomic_check")
    @patch("core.diagnostics.fedora44_readiness.DNF5HealthService.collect")
    @patch("core.diagnostics.fedora44_readiness.KDE44DesktopService.collect")
    @patch.object(Fedora44Readiness, "_os_release")
    def test_full_fedora44_report_ready(
        self,
        mock_os_release,
        mock_desktop,
        mock_package,
        mock_atomic,
        mock_nvidia,
        mock_flatpak,
        mock_tls,
        _mock_profile,
    ):
        mock_os_release.return_value = {"ID": "fedora", "VERSION_ID": "44", "PRETTY_NAME": "Fedora Linux 44"}
        mock_desktop.return_value = _passing_desktop()
        mock_package.return_value = _passing_package()
        for mock_check, cid in (
            (mock_atomic, "atomic-status"),
            (mock_nvidia, "nvidia-akmods-secureboot"),
            (mock_flatpak, "flatpak-kde-runtimes"),
            (mock_tls, "tls-cert-compat"),
        ):
            mock_check.return_value = ReadinessCheck(
                id=cid,
                title=cid,
                category="system",
                status="pass",
                severity="info",
                summary="ok",
                beginner_guidance="ok",
            )

        report = Fedora44Readiness.run()
        self.assertEqual(report.status, "ready")
        self.assertGreaterEqual(report.score, 90)
        self.assertTrue(any(check.id == "dnf5-health" for check in report.checks))

    def test_x11_session_is_warning(self):
        desktop = _passing_desktop()
        desktop.session_type = "x11"
        checks = Fedora44Readiness._desktop_checks(desktop)
        session = next(check for check in checks if check.id == "session-type")
        self.assertEqual(session.status, "warning")

    def test_gnome_active_gdm_passes_display_manager_check(self):
        desktop = _passing_desktop()
        desktop.desktop = "GNOME"
        desktop.display_manager = "GDM"
        desktop.display_manager_active = True
        checks = ReleaseReadiness._desktop_checks(desktop)
        dm_check = next(check for check in checks if check.id == "display-manager")
        self.assertEqual(dm_check.status, "pass")

    def test_package_risks_warn_for_copr(self):
        package = _passing_package()
        package.repo_risks = [
            RepoRisk(repo_id="copr:<host>:<user>:test", source="/etc/yum.repos.d/copr.repo", risk="warning", reason="COPR")
        ]
        checks = Fedora44Readiness._package_checks(package)
        repos = next(check for check in checks if check.id == "third-party-repos")
        self.assertEqual(repos.status, "warning")
        self.assertIsNotNone(repos.recommendation)

    @patch("core.diagnostics.release_readiness.os.path.exists")
    def test_tls_check_accepts_fedora_ca_bundle_without_legacy_path(self, mock_exists):
        mock_exists.side_effect = lambda path: path == "/etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem"
        check = ReleaseReadiness._tls_check()
        self.assertEqual(check.status, "info")
        self.assertEqual(check.severity, "info")
        self.assertIn("Fedora CA trust bundle", check.summary)


class TestDNF5HealthService(unittest.TestCase):
    """DNF5 helpers mask private values."""

    def test_repo_text_masking(self):
        masked = DNF5HealthService._mask_repo_text(
            "baseurl=https://example.invalid/?token=secret /home/loofi/file copr:host:loofi:project"
        )
        self.assertIn("token=<masked>", masked)
        self.assertIn("/home/<user>", masked)
        self.assertIn("copr:<host>:<user>:project", masked)


class TestReadinessCLI(unittest.TestCase):
    """CLI command exposes text and JSON readiness output."""

    def setUp(self):
        self._orig_json = cli_mod._json_output

    def tearDown(self):
        cli_mod._json_output = self._orig_json

    @patch("core.diagnostics.release_readiness.ReleaseReadiness.run")
    @patch("cli.main._print")
    def test_cli_text_output(self, mock_print, mock_run):
        cli_mod._json_output = False
        mock_run.return_value = Fedora44ReadinessReport(
            target="Fedora KDE 44",
            generated_at=1.0,
            score=100,
            status="ready",
            summary="ready",
            checks=[
                ReadinessCheck(
                    id="fedora-version",
                    title="Fedora Version",
                    category="system",
                    status="pass",
                    severity="info",
                    summary="Fedora 44",
                    beginner_guidance="ok",
                )
            ],
        )
        result = cli_mod.cmd_fedora44_readiness(MagicMock(advanced=False))
        self.assertEqual(result, 0)
        printed = " ".join(call.args[0] for call in mock_print.call_args_list)
        self.assertIn("Fedora KDE 44 Readiness", printed)

    @patch("core.diagnostics.release_readiness.ReleaseReadiness.run")
    @patch("builtins.print")
    def test_cli_json_output(self, mock_print, mock_run):
        cli_mod._json_output = True
        mock_run.return_value = Fedora44ReadinessReport(
            target="Fedora KDE 44",
            generated_at=1.0,
            score=80,
            status="ready",
            summary="ready",
            checks=[],
        )
        result = cli_mod.cmd_fedora44_readiness(MagicMock(advanced=True))
        self.assertEqual(result, 0)
        payload = json.loads(mock_print.call_args.args[0])
        self.assertEqual(payload["target"], "Fedora KDE 44")

    @patch("core.diagnostics.release_readiness.ReleaseReadiness.run")
    @patch("builtins.print")
    def test_cli_json_default_excludes_advanced_detail(self, mock_print, mock_run):
        cli_mod._json_output = True
        mock_run.return_value = Fedora44ReadinessReport(
            target="Fedora KDE 44",
            generated_at=1.0,
            score=80,
            status="ready",
            summary="ready",
            checks=[
                ReadinessCheck(
                    id="repo-health",
                    title="Repository Metadata",
                    category="package",
                    status="warning",
                    severity="warning",
                    summary="bad",
                    beginner_guidance="review",
                    advanced_detail="raw repo detail",
                )
            ],
        )
        result = cli_mod.cmd_fedora44_readiness(MagicMock(advanced=False))
        self.assertEqual(result, 0)
        payload = json.loads(mock_print.call_args.args[0])
        self.assertNotIn("advanced_detail", payload["checks"][0])

    @patch("core.diagnostics.release_readiness.ReleaseReadiness.run")
    @patch("builtins.print")
    def test_cli_json_advanced_includes_advanced_detail(self, mock_print, mock_run):
        cli_mod._json_output = True
        mock_run.return_value = Fedora44ReadinessReport(
            target="Fedora KDE 44",
            generated_at=1.0,
            score=80,
            status="ready",
            summary="ready",
            checks=[
                ReadinessCheck(
                    id="repo-health",
                    title="Repository Metadata",
                    category="package",
                    status="warning",
                    severity="warning",
                    summary="bad",
                    beginner_guidance="review",
                    advanced_detail="raw repo detail",
                )
            ],
        )
        result = cli_mod.cmd_fedora44_readiness(MagicMock(advanced=True))
        self.assertEqual(result, 0)
        payload = json.loads(mock_print.call_args.args[0])
        self.assertEqual(payload["checks"][0]["advanced_detail"], "raw repo detail")

    @patch("core.diagnostics.release_readiness.ReleaseReadiness.run")
    @patch("builtins.print")
    def test_cli_readiness_preview_json_exits_zero(self, mock_print, mock_run):
        cli_mod._json_output = True
        preview_key = FEDORA_RELEASE_POLICY.preview_target
        mock_run.return_value = Fedora44ReadinessReport(
            target="Fedora KDE 46 Preview",
            generated_at=1.0,
            score=75,
            status="preview",
            summary="preview",
            checks=[],
            target_metadata=TARGETS[preview_key],
        )
        result = cli_mod.cmd_readiness(MagicMock(target=preview_key, advanced=True))
        self.assertEqual(result, 0)
        payload = json.loads(mock_print.call_args.args[0])
        self.assertEqual(payload["target_metadata"]["key"], preview_key)

    @patch("core.diagnostics.release_readiness.ReleaseReadiness.run")
    @patch("builtins.print")
    def test_cli_readiness_plan_json(self, mock_print, mock_run):
        cli_mod._json_output = True
        preview_key = FEDORA_RELEASE_POLICY.preview_target
        mock_run.return_value = Fedora44ReadinessReport(
            target="Fedora KDE 46 Preview",
            generated_at=1.0,
            score=75,
            status="preview",
            summary="preview",
            checks=[],
            target_metadata=TARGETS[preview_key],
            mode="upgrade-plan",
        )
        result = cli_mod.cmd_readiness(MagicMock(readiness_action="plan", target=preview_key))
        self.assertEqual(result, 0)
        payload = json.loads(mock_print.call_args.args[0])
        self.assertEqual(payload["mode"], "upgrade-plan")
        self.assertIn("target_changes", payload)

    @patch("core.diagnostics.release_readiness.ReleaseReadiness.explain_check")
    @patch("builtins.print")
    def test_cli_readiness_explain_json(self, mock_print, mock_explain):
        cli_mod._json_output = True
        preview_key = FEDORA_RELEASE_POLICY.preview_target
        mock_explain.return_value = {
            "target": "Fedora KDE 46 Preview",
            "check": {"id": "fedora45-podman6", "title": "Podman 6"},
            "target_metadata": TARGETS[preview_key].to_dict(),
        }
        result = cli_mod.cmd_readiness(
            MagicMock(readiness_action="explain", action_id="fedora45-podman6", target=preview_key)
        )
        self.assertEqual(result, 0)
        payload = json.loads(mock_print.call_args.args[0])
        self.assertEqual(payload["check"]["id"], "fedora45-podman6")

    @patch("core.export.support_bundle_v5.SupportBundleV5.save_json")
    @patch("cli.main._print")
    def test_cli_readiness_export_text(self, mock_print, mock_save):
        cli_mod._json_output = False
        result = cli_mod.cmd_readiness(
            MagicMock(readiness_action="export", target="45-preview", path="bundle.json")
        )
        self.assertEqual(result, 0)
        mock_save.assert_called_once_with("bundle.json", target="45-preview")
        self.assertIn("Exported readiness support bundle", mock_print.call_args.args[0])


class TestSupportBundleV3(unittest.TestCase):
    """Support bundle v3 includes masked readiness diagnostics."""

    @patch.object(SupportBundleV5, "_flatpak_runtimes", return_value="org.kde.Platform 6.9 flathub")
    @patch.object(SupportBundleV5, "_recent_journal_warnings", return_value="/home/loofi/token=abc")
    @patch.object(SupportBundleV5, "_failed_services", return_value=[{"unit": "bad.service"}])
    @patch("core.export.support_bundle_v5.ReportExporter.gather_system_info", return_value={"fedora_version": "Fedora 44"})
    @patch("core.export.support_bundle_v5.ReleaseReadiness.run")
    def test_bundle_contains_v3_alias_fields(self, mock_run, _mock_system, _mock_failed, _mock_journal, _mock_flatpak):
        package = _passing_package()
        package.repo_risks = [RepoRisk(repo_id="copr:<host>:<user>:x", source="/etc/yum.repos.d/x.repo", risk="warning", reason="COPR")]
        mock_run.return_value = Fedora44ReadinessReport(
            target="Fedora KDE 44",
            generated_at=1.0,
            score=91,
            status="ready",
            summary="ready",
            checks=[],
            desktop=_passing_desktop(),
            package=package,
        )
        bundle = SupportBundleV3.generate_bundle()
        self.assertEqual(bundle["v"], SupportBundleV5.BUNDLE_SCHEMA)
        self.assertIn("release_readiness", bundle)
        self.assertIn("fedora_kde_44_readiness", bundle)
        self.assertEqual(bundle["release_readiness"], bundle["fedora_kde_44_readiness"])
        self.assertIn("action_candidates", bundle)
        self.assertIn("masked_repo_list", bundle)
        self.assertTrue(bundle["privacy"]["tokens_masked"])

    @patch.object(SupportBundleV5, "_flatpak_runtimes", return_value="")
    @patch.object(
        SupportBundleV5,
        "_recent_journal_warnings",
        return_value=(
            "user@example.com /home/loofi token=abc "
            "Authorization: Bearer journal-secret password: journal-password "
            "credential whitespace-secret"
        ),
    )
    @patch.object(SupportBundleV5, "_failed_services", return_value=[])
    @patch("core.export.support_bundle_v5.ActionExecutor.get_action_log", return_value=[{"cmd": ["/home/loofi/tool"], "token": "abc"}])
    @patch("core.export.support_bundle_v5.ReportExporter.gather_system_info", return_value={"home": "/home/loofi", "email": "user@example.com"})
    @patch("core.export.support_bundle_v5.ReleaseReadiness.run")
    def test_bundle_v5_redacts_private_values(self, mock_run, _mock_system, _mock_history, _mock_failed, _mock_journal, _mock_flatpak):
        mock_run.return_value = Fedora44ReadinessReport(
            target="Fedora KDE 44",
            generated_at=1.0,
            score=91,
            status="ready",
            summary="ready",
            checks=[],
            desktop=_passing_desktop(),
            package=_passing_package(),
        )
        bundle = SupportBundleV5.generate_bundle()
        text = json.dumps(bundle)
        self.assertEqual(bundle["schema"], SupportBundleV5.BUNDLE_SCHEMA)
        self.assertIn("release_plan", bundle)
        self.assertIn("target_changes", bundle)
        self.assertIn("update_preview", bundle)
        self.assertNotIn("/home/loofi", text)
        self.assertNotIn("user@example.com", text)
        self.assertNotIn("token=abc", text)
        self.assertNotIn("journal-secret", text)
        self.assertNotIn("journal-password", text)
        self.assertNotIn("whitespace-secret", text)
        self.assertEqual(bundle["action_history"][0]["token"], "<masked>")

    @patch.object(SupportBundleV5, "generate_bundle", return_value={"schema": SupportBundleV5.BUNDLE_SCHEMA})
    def test_bundle_v5_save_json_writes_schema(self, mock_generate):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "bundle.json"
            result = SupportBundleV5.save_json(str(path), target="44")
            payload = json.loads(path.read_text(encoding="utf-8"))

        self.assertEqual(result, str(path))
        self.assertEqual(payload["schema"], SupportBundleV5.BUNDLE_SCHEMA)
        mock_generate.assert_called_once_with(target="44")


class TestReadinessActions(unittest.TestCase):
    """Guided readiness action bridge keeps mutation opt-in."""

    def _repo_report(self, status="warning", severity="warning"):
        return Fedora44ReadinessReport(
            target="Fedora KDE 44",
            generated_at=1.0,
            score=80,
            status="review",
            summary="review",
            checks=[
                ReadinessCheck(
                    id="repo-health",
                    title="Repository Metadata",
                    category="package",
                    status=status,
                    severity=severity,
                    summary="Repository query reported a problem.",
                    beginner_guidance="Review repositories.",
                    command_preview=["dnf", "repolist", "--enabled"],
                    recommendation=ReadinessRecommendation(
                        title="Review enabled repositories",
                        description="Refresh package metadata after reviewing repositories.",
                        command_preview=["dnf", "repolist", "--enabled"],
                        risk_level="low",
                        manual_only=True,
                    ),
                )
            ],
        )

    @patch("core.diagnostics.readiness_actions.SystemManager.get_package_manager", return_value="dnf")
    def test_action_candidate_produced_for_repo_health(self, _mock_pm):
        plan = ReadinessActionService.build_plan(report=self._repo_report())
        self.assertEqual(plan.candidates[0].id, "readiness-repo-cache-clean")
        self.assertFalse(plan.candidates[0].manual_only)
        self.assertTrue(plan.candidates[0].privileged)
        self.assertEqual(plan.candidates[0].command_preview[:2], ["pkexec", "dnf"])

    @patch("core.diagnostics.readiness_actions.SystemManager.get_package_manager", return_value="dnf")
    @patch("core.actions.ActionCenterOrchestrator")
    def test_action_preview_does_not_execute(self, orchestrator_cls, _mock_pm):
        executor = MagicMock()
        plan = MagicMock(plan_id="plan-1")
        orchestrator_cls.return_value.plan.return_value = plan
        orchestrator_cls.return_value.preview.return_value = ActionResult.previewed(
            "dnf", ["clean", "all"], action_id="dnf-clean-all"
        )
        result = ReadinessActionService.preview(
            "readiness-repo-cache-clean",
            report=self._repo_report(),
            executor=executor,
        )
        self.assertTrue(result.preview)
        orchestrator_cls.return_value.plan.assert_called_once_with(
            "dnf-clean-all", target=FEDORA_RELEASE_POLICY.stable_target
        )
        orchestrator_cls.return_value.preview.assert_called_once_with("plan-1")
        executor.preview.assert_not_called()
        executor.execute.assert_not_called()

    @patch("core.diagnostics.readiness_actions.SystemManager.get_package_manager", return_value="dnf")
    @patch("core.actions.ActionCenterOrchestrator")
    def test_action_run_without_confirm_creates_plan_only(self, orchestrator_cls, _mock_pm):
        executor = MagicMock()
        policy = MagicMock()
        policy.to_dict.return_value = {"allowed": True, "reason_code": "preflight_ok"}
        plan = MagicMock(
            plan_id="plan-1",
            action_id="dnf-clean-all",
            state="ready",
            policy_decision=policy,
        )
        plan.to_dict.return_value = {"plan_id": "plan-1", "state": "ready"}
        orchestrator_cls.return_value.plan.return_value = plan
        result = ReadinessActionService.run(
            "readiness-repo-cache-clean",
            report=self._repo_report(),
            executor=executor,
        )
        self.assertTrue(result.success)
        self.assertEqual(result.data["plan_id"], "plan-1")
        self.assertFalse(result.data["auto_apply"])
        orchestrator_cls.return_value.apply.assert_not_called()
        executor.execute.assert_not_called()

    def test_manual_only_action_cannot_execute(self):
        report = Fedora44ReadinessReport(
            target="Fedora KDE 44",
            generated_at=1.0,
            score=80,
            status="review",
            summary="review",
            checks=[
                ReadinessCheck(
                    id="third-party-repos",
                    title="Third-Party Repository Risk",
                    category="package",
                    status="warning",
                    severity="warning",
                    summary="review",
                    beginner_guidance="review",
                    recommendation=ReadinessRecommendation(
                        title="Review third-party repositories",
                        description="Manual review is required.",
                        command_preview=["dnf", "repolist", "--enabled"],
                        risk_level="low",
                    ),
                )
            ],
        )
        executor = MagicMock()
        result = ReadinessActionService.run(
            "readiness-third-party-repos",
            report=report,
            confirm=True,
            executor=executor,
        )
        self.assertFalse(result.success)
        self.assertIn("Manual-only", result.message)
        executor.execute.assert_not_called()

    @patch("core.diagnostics.readiness_actions.SystemManager.get_package_manager", return_value="dnf")
    @patch("core.actions.ActionCenterOrchestrator")
    def test_legacy_confirm_is_ignored_and_plan_is_not_applied(self, orchestrator_cls, _mock_pm):
        executor = MagicMock()
        policy = MagicMock()
        policy.to_dict.return_value = {"allowed": True, "reason_code": "preflight_ok"}
        plan = MagicMock(plan_id="plan-1", policy_decision=policy)
        plan.to_dict.return_value = {"plan_id": "plan-1"}
        orchestrator_cls.return_value.plan.return_value = plan
        result = ReadinessActionService.run(
            "readiness-repo-cache-clean",
            report=self._repo_report(),
            confirm=True,
            executor=executor,
        )
        self.assertTrue(result.success)
        orchestrator_cls.return_value.plan.assert_called_once_with(
            "dnf-clean-all", target=FEDORA_RELEASE_POLICY.stable_target
        )
        orchestrator_cls.return_value.apply.assert_not_called()
        self.assertTrue(result.data["deprecated_confirm_ignored"])
        executor.execute.assert_not_called()

    @patch("core.diagnostics.readiness_actions.SystemManager.get_package_manager", return_value="dnf")
    @patch("core.diagnostics.readiness_actions.ReleaseReadiness.run")
    @patch("core.actions.ActionRunStore")
    @patch("core.actions.ActionCenterOrchestrator")
    def test_action_verify_reruns_related_readiness_check(self, orchestrator_cls, run_store_cls, mock_run, _mock_pm):
        failing = self._repo_report()
        mock_run.return_value = failing
        awaiting = MagicMock(run_id="run-1", action_id="dnf-clean-all", state="verifying")
        run_store_cls.return_value.list.return_value = [awaiting]
        verified = MagicMock(state="succeeded", verification_result={"message": "healthy", "exit_code": 0})
        verified.to_dict.return_value = {"run_id": "run-1", "state": "succeeded"}
        orchestrator_cls.return_value.verify.return_value = verified
        result = ReadinessActionService.verify("readiness-repo-cache-clean")
        self.assertTrue(result.success)
        orchestrator_cls.return_value.verify.assert_called_once_with("run-1")
        self.assertEqual(mock_run.call_count, 1)

    @patch("core.diagnostics.readiness_actions.SystemManager.get_package_manager", return_value="dnf")
    @patch("core.diagnostics.release_readiness.ReleaseReadiness.run")
    @patch("builtins.print")
    def test_cli_actions_json_is_structured(self, mock_print, mock_run, _mock_pm):
        cli_mod._json_output = True
        mock_run.return_value = self._repo_report()
        result = cli_mod.cmd_readiness(MagicMock(readiness_action="actions", target="44"))
        self.assertEqual(result, 0)
        payload = json.loads(mock_print.call_args.args[0])
        self.assertEqual(payload["candidates"][0]["id"], "readiness-repo-cache-clean")


class TestFedora44Packaging(unittest.TestCase):
    """RPM and workflow packaging reflect Fedora 44 and optional runtime split."""

    ROOT = Path(__file__).resolve().parents[1]

    def test_current_release_metadata_is_aligned(self):
        from version import __version__

        spec = (self.ROOT / "loofi-fedora-tweaks.spec").read_text(encoding="utf-8")
        pyproject = (self.ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn(f"Version:        {__version__}", spec)
        self.assertIn(f'version = "{__version__}"', pyproject)

    def test_workflows_target_fedora44(self):
        for rel_path in (
            ".github/workflows/copr-publish.yml",
            ".github/workflows/auto-release.yml",
        ):
            text = (self.ROOT / rel_path).read_text(encoding="utf-8")
            self.assertNotIn("fedora-43-x86_64", text)
            self.assertNotIn("fedora:43", text)
        copr = (self.ROOT / ".github/workflows/copr-publish.yml").read_text(encoding="utf-8")
        self.assertIn("fedora-44-x86_64", copr)


if __name__ == "__main__":
    unittest.main()
