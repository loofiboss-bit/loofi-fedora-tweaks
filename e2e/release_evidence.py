"""Verify the retained Fedora 45 guest evidence, including both reboot phases."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Any
from xml.etree.ElementTree import ParseError

from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException

# Keep the release contract independent of test discovery. Removing a test
# from the suite must not quietly remove it from the release requirements.
BEFORE = {
    "test_00_everyday_ux": (
        "test_guide_progress_survives_restart_and_resumes_without_mutation",
        "test_catalog_miss_opens_real_discover_and_returns_to_installed_apps",
        "test_interrupted_profile_requires_fresh_review_after_app_restart",
    ),
    "test_00_setup_blueprint": ("test_setup_export_import_preview_and_interrupted_review",),
    "test_01_flatpak_updates": (
        "test_same_ref_scoped_update_verifies_app_and_dependency_without_touching_other_installations",
        "test_review_is_rejected_when_installed_commit_changes",
    ),
    "test_02_flatpak_installs": ("test_first_install_uses_exact_scopes_and_rejects_changed_source",),
    "test_fedora_kde_workflows": (
        "test_navigation_user_setting_verification_and_restore",
        "test_cancelled_system_confirmation_does_not_change_dnf",
        "test_polkit_denial_and_authorized_change_restore",
        "test_device_troubleshooting_profiles_are_reachable_from_health_and_search",
    ),
    "test_guest_reboot": ("test_prepare_real_guest_reboot_checkpoint",),
    "test_local_package_fixture": ("test_offline_local_fixture_install_and_remove_preserves_unrelated_packages",),
}
AFTER = {
    "test_guest_reboot": (
        "test_saved_setting_and_guide_survive_actual_guest_reboot",
        "test_signed_offline_update_was_verified_after_real_reboot",
        "test_interrupted_profile_requires_new_approval_after_guest_reboot",
    ),
}


def _json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_bytes())
    if not isinstance(value, dict):
        raise ValueError(f"{path.name}: expected a JSON object")
    return value


def check_junit(path: Path, required: dict[str, tuple[str, ...]]) -> None:
    """Require one explicit pass per mandatory scenario in the correct phase."""
    try:
        root = ElementTree.parse(path, forbid_dtd=True).getroot()
    except (ParseError, DefusedXmlException) as exc:
        raise ValueError(f"{path.name}: invalid JUnit XML") from exc
    cases = {}
    for case in root.iter("testcase"):
        module = case.get("classname", "").rsplit(".", 1)[-1]
        name = case.get("name", "")
        if case.find("failure") is not None or case.find("error") is not None:
            raise ValueError(f"{path.name}: failed {module}.{name}")
        if name not in required.get(module, ()):
            continue
        if case.find("skipped") is not None:
            raise ValueError(f"{path.name}: skipped {module}.{name}")
        if (module, name) in cases:
            raise ValueError(f"{path.name}: duplicate {module}.{name}")
        cases[module, name] = True
    for module, names in required.items():
        for name in names:
            if (module, name) not in cases:
                raise ValueError(f"{path.name}: missing {module}.{name}")


def verify_reports(directory: Path, rpm: dict, reboot: dict, desktop: str) -> None:
    """Match the two guest runs to the retained RPM, real boots and update."""
    if not isinstance(rpm, dict) or not isinstance(reboot, dict) or desktop not in {"x11", "wayland"}:
        raise ValueError("Missing candidate, reboot or desktop identity")
    artifact = Path(str(rpm.get("artifact_path", ""))).resolve()
    if (artifact.parent.parent != directory.resolve() or not artifact.parent.name.startswith("candidate-")
            or artifact.name != rpm.get("filename") or artifact.suffix != ".rpm" or not artifact.is_file()):
        raise ValueError("Missing retained candidate RPM")
    with artifact.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != rpm.get("sha256"):
        raise ValueError("Retained RPM SHA-256 mismatch")
    if reboot.get("before_boot_id") == reboot.get("after_boot_id"):
        raise ValueError("Guest boot ID did not change")
    for suffix, phase, required, key in (
        ("", "before-reboot", BEFORE, "before_boot_id"),
        ("-after-reboot", "after-reboot", AFTER, "after_boot_id"),
    ):
        check_junit(directory / f"junit{suffix}.xml", required)
        result = _json(directory / f"guest-result{suffix}.json")
        if (not re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", str(reboot.get(key)))
                or result.get("boot_id") != reboot[key] or result.get("phase") != phase
                or result.get("desktop") != desktop or result.get("fedora_release") != "45"
                or result.get("rpm_sha256") != digest or result.get("status") != "passed"
                or result.get("exit_code") != 0 or result.get("pytest_exit_code") != 0
                or (phase == "before-reboot" and result.get("setup_fixture_exit_code") != 0)):
            raise ValueError(f"{phase}: guest result or candidate identity mismatch")

    update = _json(directory / "offline-update-evidence-after-reboot.json")
    if (update.get("before_boot_id") != reboot["before_boot_id"] or update.get("after_boot_id") != reboot["after_boot_id"]
            or update.get("activation_requested") is not True
            or not isinstance(update.get("verification"), dict) or update["verification"].get("status") != "succeeded"):
        raise ValueError("Offline update verification does not match the reboot")
    for key, version in (("before_packages", "1.0"), ("after_packages", "2.0")):
        packages = update.get(key)
        prefix = "loofi-e2e-offline-update|"
        if not isinstance(packages, list) or [item for item in packages if str(item).startswith(prefix)] != [f"{prefix}{version}-1|noarch"]:
            raise ValueError(f"Offline update fixture mismatch in {key}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", type=Path)
    args = parser.parse_args()
    try:
        summary = _json(args.reports / "summary.json")
        if summary.get("fedora_release") != "45" or summary.get("status") != "passed" or summary.get("exit_code") != 0:
            raise ValueError("No successful Fedora 45 guest summary")
        verify_reports(args.reports, summary.get("rpm"), summary.get("reboot"), summary.get("desktop"))
    except (OSError, ValueError) as exc:
        print(f"Fedora 45 reboot verification failed: {exc}", file=sys.stderr)
        return 1
    print(f"Fedora 45 reboot verified for RPM SHA-256 {summary['rpm']['sha256']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
