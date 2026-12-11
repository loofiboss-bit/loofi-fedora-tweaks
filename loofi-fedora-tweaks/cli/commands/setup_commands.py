"""Read-only CLI presentation for local portable Fedora configurations."""
from __future__ import annotations

from typing import Any, Callable


def handle_setup(
    args: Any,
    *,
    json_output: bool,
    output_json: Callable[[Any], Any],
    print_fn: Callable[[str], Any],
    error_fn: Callable[[str], Any],
) -> int:
    """List, show, compare, diff, drift-check, inspect history, and export saved setup data."""
    from pathlib import Path
    from core.tasks.setup_configurations import SetupLibrary, SetupProgressStore, serialize_setup
    from core.tasks.setup_intelligence import compare_setups

    use_json = bool(json_output or getattr(args, "json", False))
    payload: dict[str, Any]
    try:
        library = SetupLibrary()
        setups = library.list()
        by_id = dict(setups)
        progress = SetupProgressStore().list()
        action = str(args.setup_action)
        if action == "list":
            active_ref = library.get_active_reference()
            rows: list[dict[str, Any]] = []
            for identifier, document in setups:
                runs = [item for item in progress if item.get("setup_id") == identifier]
                latest = max(runs, key=lambda item: float(item.get("started_at", 0))) if runs else None
                rows.append({
                    "id": identifier,
                    "name": document.name,
                    "applications": len(document.applications),
                    "settings": len(document.profile.settings),
                    "active_reference": identifier == active_ref,
                    "latest_progress": ({"status": latest.get("status"), "started_at": latest.get("started_at")}
                                        if latest is not None else None),
                })
            payload = {"schema_id": "loofi.setup-library", "schema_version": 1, "setups": rows}
        elif action == "diff":
            left_id, right_id = str(args.left_id), str(args.right_id)
            if left_id not in by_id or right_id not in by_id:
                missing = left_id if left_id not in by_id else right_id
                error_fn(f"Unknown saved setup: {missing}")
                return 2
            payload = compare_setups(left_id, by_id[left_id], right_id, by_id[right_id]).to_dict()
        elif action == "drift":
            identifier = str(getattr(args, "setup_id", "") or "") or library.get_active_reference()
            if not identifier or identifier not in by_id:
                error_fn("No active reference or matching saved setup was found.")
                return 2
            payload = _drift(identifier, by_id[identifier])
        else:
            identifier = str(args.setup_id)
            saved_document = by_id.get(identifier)
            if saved_document is None:
                error_fn(f"Unknown saved setup: {identifier}")
                return 2
            if action == "show":
                payload = {"schema_id": "loofi.setup", "schema_version": 1, "id": identifier,
                           "document": saved_document.to_dict(),
                           "progress": [item for item in progress if item.get("setup_id") == identifier]}
            elif action == "compare":
                payload = _compare(identifier, saved_document)
            elif action == "history":
                chain = library.history(identifier)
                payload = {
                    "schema": "loofi.setup-history/v1",
                    "setup_id": identifier,
                    "versions": [
                        {"id": cid, "name": doc.name, "metadata": meta.to_dict()}
                        for cid, doc, meta in chain
                    ],
                }
            elif action == "export":
                output_path = Path(str(args.output))
                data = serialize_setup(saved_document)
                output_path.write_bytes(data)
                payload = {"schema": "loofi.setup-export/v1", "id": identifier, "path": str(output_path), "bytes": len(data)}
            else:
                error_fn(f"Unknown setup command: {action}")
                return 2
    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        error_fn(str(exc))
        return 1

    if use_json:
        output_json(payload)
    elif action == "list":
        for row in payload["setups"]:
            progress_status = row["latest_progress"]["status"] if row["latest_progress"] else "not started"
            ref_tag = " [reference]" if row.get("active_reference") else ""
            print_fn(f"{row['name']} [{row['id']}]{ref_tag} — {row['applications']} apps, {row['settings']} settings — {progress_status}")
        if not payload["setups"]:
            print_fn("No local Fedora configurations are saved.")
    elif action == "show":
        document = payload["document"]
        print_fn(f"{document['name']} [{identifier}]")
        for app in document["applications"]:
            print_fn(f"- App: {app.get('name') or app['app_id']} · {app['source']} · {app['installation']} · {app['ref']}")
        for setting in document["profile"]["settings"]:
            print_fn(f"- Setting: {setting['id']} = {setting['value']}")
        print_fn(f"Saved progress records: {len(payload['progress'])}")
    elif action == "diff":
        print_fn(f"Diff: {payload['left_name']} -> {payload['right_name']}")
        for item in payload["items"]:
            if item["change"] != "unchanged":
                print_fn(f"- [{item['change']}] {item['kind']} {item['title']}: {item['left_value']} -> {item['right_value']}")
    elif action == "drift":
        counts = payload["counts"]
        print_fn(f"Drift for {payload['reference_name']}: {counts}")
        for entry in payload["entries"]:
            if entry["category"] != "matching":
                print_fn(f"- [{entry['category']}] {entry['kind']} {entry['title']}: {entry['message']}")
    elif action == "history":
        for entry in payload["versions"]:
            meta = entry["metadata"]
            print_fn(f"- {entry['name']} [{entry['id']}] ({meta['snapshot_kind']}, Fedora {meta['fedora_version'] or 'unknown'})")
    elif action == "export":
        print_fn(f"Exported {payload['id']} ({payload['bytes']} bytes) to {payload['path']}")
    else:
        print_fn(f"{payload['name']} — read at {payload['sampled_at']}")
        for entry in payload["entries"]:
            current = f" · current {entry['current']}" if entry["current"] else ""
            target = f" · target {entry['desired']}" if entry["desired"] else ""
            detail = f" · {entry['message']}" if entry["message"] else ""
            print_fn(f"- {entry['kind']}: {entry['title']} [{entry['status']}]{current}{target}{detail}")
    return 0


def _drift(identifier: str, document: Any) -> dict[str, Any]:
    from core.actions.operation_controller import OperationController
    from core.actions.stores import ActionRunStore
    from core.tasks.setup_intelligence import evaluate_drift
    from core.tasks.tweaks import TweakState, _profile_desktop, snapshot, visible_tweaks
    from services.software.installed_applications import InstalledApplicationService
    from services.system import SystemManager

    profile = SystemManager.get_platform_profile()
    host_desktop = _profile_desktop(profile)
    controller = OperationController()
    inventory = InstalledApplicationService().snapshot()
    states: tuple[TweakState, ...] = ()
    if document.profile.settings and document.profile.desktop == host_desktop:
        allowed = {tweak.id for tweak in visible_tweaks(profile)}
        requested = tuple(key for key, _value in document.profile.settings if key in allowed)
        states = snapshot(profile, controller.orchestrator.runtime, tweak_ids=requested)
    runs = ActionRunStore().list_read_only(limit=100)
    return evaluate_drift(identifier, document, inventory, states, desktop=host_desktop, action_runs=runs).to_dict()


def _compare(identifier: str, document: Any) -> dict[str, Any]:
    from core.actions.operation_controller import OperationController
    from core.tasks.tweaks import _profile_desktop, snapshot, visible_tweaks
    from core.tasks.setup_configurations import compare_setup
    from services.software.installed_applications import InstalledApplicationService
    from services.system import SystemManager

    profile = SystemManager.get_platform_profile()
    host_desktop = _profile_desktop(profile)
    controller = OperationController()
    inventory = InstalledApplicationService().snapshot()
    from core.tasks.tweaks import TweakState
    states: tuple[TweakState, ...] = ()
    if document.profile.settings and document.profile.desktop == host_desktop:
        allowed = {tweak.id for tweak in visible_tweaks(profile)}
        requested = tuple(key for key, _value in document.profile.settings if key in allowed)
        states = snapshot(profile, controller.orchestrator.runtime, tweak_ids=requested)
    return compare_setup(document, identifier, inventory, states, current_desktop=host_desktop).to_dict()
