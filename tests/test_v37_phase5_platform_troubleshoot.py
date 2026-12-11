"""Phase 5 regression tests for Fedora 45 / KDE Plasma 6 fixes and Smart Troubleshooting."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "loofi-fedora-tweaks"))

from core.change_journal.sources import _infer_subsystem_tags
from core.troubleshooting.adapters import SourceChange
from core.troubleshooting.correlation import NON_CAUSAL_NOTICE, correlate_changes, epistemic_note
from core.troubleshooting.models import NextStep, TroubleshootingFinding
from core.troubleshooting.profiles import all_profiles, require_profile
from services.desktop.desktop import DesktopUtils
from services.desktop.display import WaylandDisplayManager
from services.desktop.kde44 import KDE44DesktopService
from services.desktop.kwin import KWinManager
from services.hardware.hardware import HardwareManager
from services.package.dnf5_health import DNF5HealthService


class TestFedora45AndPlasma6Fixes(unittest.TestCase):
    """Verify Fedora 45 & KDE Plasma 6 platform fixes."""

    def test_dnf5_repo_paths_include_fedora45_usr_locations(self) -> None:
        self.assertIn("/usr/share/dnf5/repos.d/*.repo", DNF5HealthService.REPO_PATHS)
        self.assertIn("/usr/share/yum.repos.d/*.repo", DNF5HealthService.REPO_PATHS)

    @patch.object(KDE44DesktopService, "_run", return_value="active")
    @patch("os.path.exists", return_value=True)
    @patch("os.path.realpath", return_value="/usr/lib/systemd/system/plasma-login-manager.service")
    def test_kde_display_manager_recognizes_plasma_login_manager(
        self, _mock_real: MagicMock, _mock_exists: MagicMock, _mock_run: MagicMock
    ) -> None:
        dm, active, _detail = KDE44DesktopService.get_display_manager()
        self.assertEqual(dm, "plasma-login-manager")
        self.assertTrue(active)

    def test_kwin_tiling_script_uses_plasma6_kpackage_and_window_api(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with patch("pathlib.Path.home", return_value=Path(tmp)):
                result = KWinManager.install_tiling_script()
            self.assertTrue(result.success)
            root = Path(tmp) / ".local" / "share" / "kwin" / "scripts" / "LoofiTiling"
            main_js = (root / "contents" / "code" / "main.js").read_text(encoding="utf-8")
            metadata = json.loads((root / "metadata.json").read_text(encoding="utf-8"))
            self.assertIn("workspace.activeWindow", main_js)
            self.assertIn("win.frameGeometry", main_js)
            self.assertNotIn("workspace.activeClient", main_js)
            self.assertEqual(metadata["KPackageStructure"], "KWin/Script")
            self.assertEqual(metadata["X-Plasma-MainScript"], "code/main.js")

    def test_wayland_display_parses_kscreen_json(self) -> None:
        payload = json.dumps({
            "outputs": [
                {"name": "DP-1", "enabled": True, "priority": 1, "scale": 1.5, "pos": {"x": 0, "y": 0}, "size": {"width": 2560, "height": 1440}},
            ]
        })
        displays = WaylandDisplayManager._parse_kscreen_outputs(payload)
        self.assertEqual(len(displays), 1)
        self.assertEqual(displays[0].name, "DP-1")
        self.assertEqual(displays[0].resolution, "2560x1440")
        self.assertEqual(displays[0].scale, 1.5)
        self.assertTrue(displays[0].primary)

    def test_desktop_color_scheme_reads_kdeglobals_on_plasma(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "kdeglobals").write_text("[General]\nColorScheme=BreezeLight\n", encoding="utf-8")
            with patch.dict(os.environ, {"XDG_CURRENT_DESKTOP": "KDE", "XDG_CONFIG_HOME": tmp}):
                self.assertEqual(DesktopUtils.detect_color_scheme(), "light")

    def test_is_hybrid_gpu_reads_sysfs_vendor_ids(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            vendor_file = Path(tmp) / "vendor"
            vendor_file.write_text("0x8086\n", encoding="utf-8")
            with patch("services.hardware.hardware.cached_which", return_value="/usr/bin/nvidia-smi"):
                with patch("services.hardware.hardware.glob.glob", return_value=[str(vendor_file)]):
                    self.assertTrue(HardwareManager.is_hybrid_gpu())


class TestSmartTroubleshootingAndCorrelation(unittest.TestCase):
    """Verify subsystem correlation, non-causality notice, and new closed profiles."""

    def test_new_nexus_profiles_are_registered(self) -> None:
        ids = {profile.id for profile in all_profiles()}
        self.assertIn("graphics_plasma_problem", ids)
        self.assertIn("post_change_regression", ids)
        self.assertEqual(require_profile("graphics_plasma_problem").id, "graphics_plasma_problem")

    def test_subsystem_correlation_ranks_above_time_only_and_preserves_non_causality(self) -> None:
        finding = TroubleshootingFinding.build(
            source_id="audio-state",
            finding_type="audio-unavailable",
            category="audio",
            severity="attention",
            title="PipeWire sink unavailable",
            summary="Default sink could not be read.",
            evidence={"sink": "none"},
            evidence_quality="confirmed",
            evidence_explanation="Read directly from wpctl inspect.",
            freshness="fresh",
            collected_at=1000.0,
            applicable_variants=frozenset({"traditional", "atomic"}),
            affected_resources=("hardware:audio",),
            next_step=NextStep.manual("Check PipeWire status.", reason_code="review-audio"),
        )
        unrelated = SourceChange("chg-1", "dnf5", 990.0, ("package-manager", "rpmdb"))
        audio_change = SourceChange("chg-2", "dnf5", 900.0, ("package-manager", "rpmdb", "subsystem:audio"))

        refs = correlate_changes([finding], [unrelated, audio_change])
        self.assertEqual(refs[0].change_id, "chg-2")
        self.assertIn("shared_resource", refs[0].match_reasons)
        self.assertIn("does not by itself prove cause", epistemic_note(refs[0]))
        self.assertEqual(epistemic_note(refs[1]), NON_CAUSAL_NOTICE)

    def test_infer_subsystem_tags_maps_known_packages(self) -> None:
        self.assertIn("subsystem:audio", _infer_subsystem_tags("dnf5 upgrade pipewire wireplumber"))
        self.assertIn("subsystem:graphics", _infer_subsystem_tags("mesa-dri-drivers kwin"))
        self.assertEqual(_infer_subsystem_tags("vim nano"), ())


if __name__ == "__main__":
    unittest.main()
