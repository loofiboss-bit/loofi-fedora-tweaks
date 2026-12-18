"""Run invariant safety tests and focused regressions from the working diff."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SAFETY = {
    "commands", "action_center_assurance", "tweaks_v30_2", "v38_profile_progress",
    "action_center", "rpm_transactions", "update_recovery", "setup_transaction_fixture", "verify_changes",
}
# Keep the mapping small. Unknown product paths widen the selection.
AREAS = {
    "interface": (("ui/components/", "ui/design/", "main_window", "assets/", "icon_pack"),
                  "harmony_overview main_window v33_overview component_boundaries everyday_keyboard_workflows v38_control_center dashboard_ui"),
    "navigation": (("search", "catalog_records", "navigation", "care_navigation"),
                   "global_search_model global_search_ui product_catalog_records navigation_policy v38_insights"),
    "settings": (("tweak", "profile"), "v33_tweaks_ui tweak_profiles tweak_preset_and_inspection v38_control_center"),
    "blueprint": (("setup", "blueprint"), "blueprint_v2 blueprint_harmony setup_sources setup_configurations setup_orchestration setup_ui setup_cli"),
    "health": (("health", "insight", "hardware", "troubleshooting", "diagnostic", "dashboard", "overview_page", "adaptive", "fix_workflow"),
               "adaptive_observations insights_engine system_context v38_insights dashboard_ui dashboard_service dashboard_shutdown health_timeline hardware_diagnostic_probes"),
    "software": (("app", "install", "software", "update", "flatpak", "rpm", "activity", "journal"),
                 "app_comparison v33_apps_ui wayfinder_apps_updates v34_flatpak_updates_ui flatpak_updates update_overview update_overview_ui activity_recovery_tab activity_presentation"),
    "distribution": (("packag", "version", "workflow", "Justfile", "scripts/", ".spec", ".xml", "pyproject"),
                     "package_smoke packaging_scripts workflow_fedora_review_contract e2e_vm_contract ux_baseline"),
}


def changed_paths(base: str) -> list[str]:
    def git(*args: str) -> list[str]:
        result = subprocess.run(["git", *args], cwd=ROOT, timeout=15, check=True, capture_output=True)
        return [os.fsdecode(p) for p in result.stdout.split(b"\0") if p]

    revision, = git("rev-parse", "--verify", "--end-of-options", base + "^{commit}")
    return git("diff", "--no-renames", "--name-only", "-z", revision.strip(), "--") + git(
        "ls-files", "-z", "--others", "--exclude-standard"
    )


def select(paths: list[str], *, release: bool = False) -> tuple[list[str], list[str]]:
    selected = set(SAFETY)
    areas = set(AREAS) if release else set()
    for path in paths:
        name = path.removeprefix("loofi-fedora-tweaks/")
        if name.endswith((".md", ".rst")):
            continue
        if name.startswith("tests/test_") and name.endswith(".py"):
            if (ROOT / name).is_file():
                selected.add(name[len("tests/test_"):-3])
            continue
        matched = {key for key, (terms, _) in AREAS.items() if any(term in name for term in terms)}
        if name.startswith(("core/actions/", "core/state/", "utils/commands")) or not matched:
            areas.update(AREAS)
        else:
            areas.update(matched)
        if name.endswith(".py") and (ROOT / "tests" / f"test_{Path(name).stem}.py").is_file():
            selected.add(Path(name).stem)
    for area in areas:
        selected.update(AREAS[area][1].split())
    return sorted(areas), [f"tests/test_{name}.py" for name in sorted(selected)]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default=os.environ.get("TEST_BASE") or "HEAD")
    parser.add_argument("--release", action="store_true")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--junitxml")
    args = parser.parse_args()
    try:
        paths = changed_paths(args.base)
    except (OSError, ValueError, subprocess.SubprocessError):
        print("No reliable diff. Checking all maintained areas.")
        paths = []
        args.release = True
    areas, files = select(paths, release=args.release)
    print("Safety + " + (", ".join(areas) or "changed tests only"), flush=True)
    if args.list:
        print(*files, sep="\n")
        return 0
    pytest_args = ["-q", "--tb=short", "--timeout=60", *files]
    if args.junitxml:
        pytest_args.append("--junitxml=" + args.junitxml)
    env = dict(os.environ, PYTHONPATH=str(ROOT / "loofi-fedora-tweaks"), QT_QPA_PLATFORM="offscreen")
    return subprocess.run([sys.executable, "-m", "pytest", *pytest_args], cwd=ROOT, env=env, timeout=1200).returncode


if __name__ == "__main__":
    raise SystemExit(main())
