"""Unit and CLI tests for Blueprint 2.0: v1/v2 schema, lineage, diff, drift, conflicts, and selective restore."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "loofi-fedora-tweaks"))

from core.tasks.setup_configurations import (
    SCHEMA,
    SCHEMA_V2,
    SetupApplication,
    SetupDocument,
    SetupLibrary,
    SetupProgressStore,
    parse_setup,
    serialize_setup,
)
from core.tasks.setup_intelligence import (
    build_selective_restore_plan,
    compare_setups,
    evaluate_drift,
)
from core.tasks.tweak_profiles import TweakProfile
from core.tasks.tweaks import TWEAKS, TweakState
from services.software.installed_applications import InstalledApplication, InstalledInventory


def _kde_tweak(tweak_id: str):
    return next(t for t in TWEAKS if t.id == tweak_id)


def _sample_doc(
    name: str,
    *,
    apps: tuple[SetupApplication, ...] = (),
    settings: tuple[tuple[str, str], ...] = (),
    desktop: str = "kde",
    sources: tuple[str, ...] = (),
    origin: dict[str, str] | None = None,
) -> SetupDocument:
    return SetupDocument(
        name=name,
        applications=apps,
        profile=TweakProfile(name=f"{name} settings", desktop=desktop, settings=settings),
        sources=sources,
        origin=origin,
    )


class TestBlueprintV2SchemaAndLibrary(unittest.TestCase):
    """Portable v1 remains byte-compatible; v2 activates only for sources/origin; library supports lineage."""

    def test_v1_roundtrip_stays_schema_v1(self) -> None:
        doc = _sample_doc(
            "My KDE Base",
            apps=(SetupApplication("fedora", "firefox", "firefox", "system", "", "Firefox"),),
            settings=(("kde-touchpad-natural-scroll", "true"),),
        )
        raw = serialize_setup(doc)
        parsed_json = json.loads(raw.decode("utf-8"))
        self.assertEqual(parsed_json["schema"], SCHEMA)
        self.assertNotIn("sources", parsed_json)
        self.assertEqual(parse_setup(raw), doc)

    def test_v2_roundtrip_with_sources_and_origin(self) -> None:
        doc = _sample_doc(
            "Fedora 45 KDE",
            apps=(SetupApplication("flatpak", "org.mozilla.firefox", "app/org.mozilla.firefox/x86_64/stable", "user", "flathub", "Firefox"),),
            sources=("flathub-user", "rpmfusion-free"),
            origin={"fedora_version": "45", "desktop": "kde", "snapshot_kind": "pre_upgrade"},
        )
        raw = serialize_setup(doc)
        parsed_json = json.loads(raw.decode("utf-8"))
        self.assertEqual(parsed_json["schema"], SCHEMA_V2)
        parsed = parse_setup(raw)
        self.assertEqual(parsed.sources, ("flathub-user", "rpmfusion-free"))
        self.assertEqual((parsed.origin or {}).get("fedora_version"), "45")

    def test_v2_rejects_unapproved_source_urls(self) -> None:
        bad = {
            "schema": SCHEMA_V2,
            "name": "Bad",
            "applications": [],
            "profile": {"schema": "loofi.tweak-profile/v1", "name": "Bad", "desktop": "kde", "settings": []},
            "sources": ["https://evil.example/repo"],
        }
        with self.assertRaises(ValueError):
            parse_setup(json.dumps(bad).encode("utf-8"))

    def test_library_lineage_active_reference_and_upgrade_checkpoints(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            lib = SetupLibrary(Path(tmp) / "setup_library.json")
            doc_v1 = _sample_doc("Base", settings=(("kde-touchpad-natural-scroll", "true"),))
            id_v1 = lib.add(doc_v1, fedora_version="44", snapshot_kind="pre_upgrade", created_at=100.0)

            doc_v2 = _sample_doc("Base F45", settings=(("kde-touchpad-natural-scroll", "false"),))
            id_v2 = lib.add(doc_v2, parent_id=id_v1, fedora_version="45", snapshot_kind="post_upgrade", created_at=200.0)

            chain = lib.history(id_v2)
            self.assertEqual([item[0] for item in chain], [id_v2, id_v1])

            lib.set_active_reference(id_v2)
            self.assertEqual(lib.get_active_reference(), id_v2)

            checkpoints = lib.upgrade_checkpoints()
            self.assertEqual(checkpoints["pre_upgrade"][0], id_v1)
            self.assertEqual(checkpoints["post_upgrade"][0], id_v2)

    def test_progress_store_prune_inactive_prevents_deadlock(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = SetupProgressStore(Path(tmp) / "setup_runs.json")
            digest = "a" * 64
            for _ in range(5):
                rid = store.start(digest, digest, ["setting:kde-touchpad-natural-scroll"])
                store.update(rid, "setting:kde-touchpad-natural-scroll", "failed")
            removed = store.prune_inactive(keep_recent=2)
            self.assertEqual(removed, 3)
            self.assertEqual(len(store.list()), 2)


class TestBlueprintV2Intelligence(unittest.TestCase):
    """Config diff, drift/external-change/conflict detection, and selective restore."""

    def test_compare_setups_detects_app_scope_source_and_tweak_diffs(self) -> None:
        left = _sample_doc(
            "Before",
            apps=(
                SetupApplication("fedora", "firefox", "firefox", "system", "", "Firefox"),
                SetupApplication("flatpak", "org.videolan.VLC", "app/org.videolan.VLC/x86_64/stable", "user", "flathub", "VLC"),
            ),
            settings=(("kde-touchpad-natural-scroll", "true"),),
            sources=("flathub-user",),
        )
        right = _sample_doc(
            "After",
            apps=(
                SetupApplication("flatpak", "firefox", "app/firefox/x86_64/stable", "system", "flathub", "Firefox"),
                SetupApplication("flatpak", "org.videolan.VLC", "app/org.videolan.VLC/x86_64/stable", "system", "flathub", "VLC"),
                SetupApplication("fedora", "gimp", "gimp", "system", "", "GIMP"),
            ),
            settings=(("kde-touchpad-natural-scroll", "false"),),
            sources=("flathub-user", "rpmfusion-free"),
        )
        diff = compare_setups("id-1", left, "id-2", right)
        by_id = {(item.kind, item.identity): item.change for item in diff.items}
        self.assertEqual(by_id[("application", "firefox")], "source_changed")
        self.assertEqual(by_id[("application", "org.videolan.VLC")], "scope_changed")
        self.assertEqual(by_id[("application", "gimp")], "added")
        self.assertEqual(by_id[("setting", "kde-touchpad-natural-scroll")], "changed")
        self.assertEqual(by_id[("source", "rpmfusion-free")], "added")

    def test_evaluate_drift_classifies_external_changes_conflicts_and_unknowns(self) -> None:
        tweak_id = "kde-touchpad-natural-scroll"
        tweak_obj = _kde_tweak(tweak_id)
        doc = _sample_doc(
            "Reference",
            apps=(
                SetupApplication("flatpak", "org.mozilla.firefox", "app/org.mozilla.firefox/x86_64/stable", "user", "flathub", "Firefox"),
                SetupApplication("fedora", "gimp", "gimp", "system", "", "GIMP"),
            ),
            settings=((tweak_id, "true"),),
            sources=("flathub-user",),
        )
        inventory = InstalledInventory(
            applications=(
                InstalledApplication("Firefox", "org.mozilla.firefox", "flatpak", "user", "app/org.mozilla.firefox/x86_64/stable"),
                InstalledApplication("Firefox", "firefox", "fedora", "system", "firefox"),
            ),
        )
        live_state = TweakState(tweak_obj, "ready", value="false")
        prior_run = SimpleNamespace(
            run_id="run-42",
            action_id=tweak_obj.action_id,
            affected_resources=(f"tweak:{tweak_id}",),
            state="succeeded",
            parameters={"value": "true"},
            completed_at=900.0,
            updated_at=900.0,
            execution_result={"success": True},
            verification_result={
                "success": True,
                "data": {
                    "tweak_change": {
                        "version": 1,
                        "tweak_id": tweak_id,
                        "kind": "change",
                        "before": "false",
                        "after": "true",
                    }
                },
            },
        )
        report = evaluate_drift(
            "ref-id",
            doc,
            inventory,
            (live_state,),
            desktop="kde",
            action_runs=(prior_run,),
            enabled_sources=("flathub-user",),
            rpm_counterparts={"org.mozilla.firefox": ("firefox",)},
            now=1000.0,
        )
        counts = report.counts
        self.assertEqual(counts["conflict"], 1)  # Firefox RPM + Flatpak duplicate
        self.assertEqual(counts["missing"], 1)  # GIMP missing
        self.assertEqual(counts["drifted_externally"], 1)  # tweak changed externally
        self.assertEqual(counts["matching"], 1)  # flathub-user source

        restore_plan = build_selective_restore_plan(report, (live_state,), action_runs=(prior_run,))
        self.assertEqual(len(restore_plan), 1)
        self.assertTrue(restore_plan[0].restorable)
        self.assertEqual(restore_plan[0].action_id, tweak_obj.action_id)
        self.assertEqual(restore_plan[0].target_value, "true")


class TestBlueprintCLICommands(unittest.TestCase):
    """CLI `setup` subcommands cover diff, drift, history, export, and error handling."""

    def test_cli_setup_diff_history_export_and_drift(self) -> None:
        from cli.commands.setup_commands import handle_setup
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            library = SetupLibrary(root / "setup_library.json")
            first_id = library.add(
                _sample_doc("Base", apps=(SetupApplication("fedora", "firefox", "firefox", "system", "", "Firefox"),)),
                fedora_version="44",
                snapshot_kind="pre_upgrade",
                created_at=100.0,
            )
            second_id = library.add(
                _sample_doc(
                    "Upgraded",
                    apps=(
                        SetupApplication("fedora", "firefox", "firefox", "system", "", "Firefox"),
                        SetupApplication("fedora", "gimp", "gimp", "system", "", "GIMP"),
                    ),
                ),
                parent_id=first_id,
                fedora_version="45",
                snapshot_kind="post_upgrade",
                created_at=200.0,
            )
            library.set_active_reference(second_id)

            lines: list[str] = []
            errors: list[str] = []
            json_out: list[dict] = []

            with (
                patch("core.tasks.setup_configurations.SetupLibrary", return_value=library),
                patch("core.tasks.setup_configurations.SetupProgressStore") as mock_progress,
            ):
                mock_progress.return_value.list.return_value = []

                rc_list = handle_setup(
                    SimpleNamespace(setup_action="list", json=False),
                    json_output=False,
                    output_json=json_out.append,
                    print_fn=lines.append,
                    error_fn=errors.append,
                )
                self.assertEqual(rc_list, 0)
                self.assertTrue(any("[reference]" in line for line in lines))

                lines.clear()
                rc_diff = handle_setup(
                    SimpleNamespace(setup_action="diff", left_id=first_id, right_id=second_id, json=False),
                    json_output=False,
                    output_json=json_out.append,
                    print_fn=lines.append,
                    error_fn=errors.append,
                )
                self.assertEqual(rc_diff, 0)
                self.assertTrue(any("[added]" in line for line in lines))

                rc_missing_diff = handle_setup(
                    SimpleNamespace(setup_action="diff", left_id="missing", right_id=second_id, json=False),
                    json_output=False,
                    output_json=json_out.append,
                    print_fn=lines.append,
                    error_fn=errors.append,
                )
                self.assertEqual(rc_missing_diff, 2)

                lines.clear()
                rc_hist = handle_setup(
                    SimpleNamespace(setup_action="history", setup_id=second_id, json=False),
                    json_output=False,
                    output_json=json_out.append,
                    print_fn=lines.append,
                    error_fn=errors.append,
                )
                self.assertEqual(rc_hist, 0)
                self.assertEqual(len(lines), 2)

                export_path = root / "exported.json"
                lines.clear()
                rc_export = handle_setup(
                    SimpleNamespace(setup_action="export", setup_id=second_id, output=str(export_path), json=False),
                    json_output=False,
                    output_json=json_out.append,
                    print_fn=lines.append,
                    error_fn=errors.append,
                )
                self.assertEqual(rc_export, 0)
                self.assertTrue(export_path.is_file())

                fake_drift = {
                    "reference_name": "Upgraded",
                    "counts": {"missing": 1},
                    "entries": [{"category": "missing", "kind": "application", "title": "GIMP", "message": "Not installed."}],
                }
                lines.clear()
                with patch("cli.commands.setup_commands._drift", return_value=fake_drift):
                    rc_drift = handle_setup(
                        SimpleNamespace(setup_action="drift", setup_id=None, json=False),
                        json_output=False,
                        output_json=json_out.append,
                        print_fn=lines.append,
                        error_fn=errors.append,
                    )
                self.assertEqual(rc_drift, 0)
                self.assertTrue(any("[missing]" in line for line in lines))

                rc_bad_action = handle_setup(
                    SimpleNamespace(setup_action="unknown", setup_id=second_id, json=False),
                    json_output=False,
                    output_json=json_out.append,
                    print_fn=lines.append,
                    error_fn=errors.append,
                )
                self.assertEqual(rc_bad_action, 2)


if __name__ == "__main__":
    unittest.main()
