"""Blueprint 2.0 intelligence: config diff, drift, external changes, conflicts, and selective restore."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Callable, Iterable, Literal, Mapping, Sequence

from core.tasks.setup_configurations import SetupApplication, SetupDocument, compare_setup
from core.tasks.tweak_history import restoration_for
from core.tasks.tweaks import TweakState
from core.tweak_commands import values_equal
from services.software.installed_applications import InstalledInventory

DriftCategory = Literal[
    "matching",
    "drifted_externally",
    "drifted_unapplied",
    "missing",
    "conflict",
    "incompatible",
    "unknown",
]


@dataclass(frozen=True)
class SetupDiffItem:
    """One difference between two saved Blueprint configurations."""

    kind: Literal["application", "setting", "source"]
    identity: str
    title: str
    change: Literal["added", "removed", "changed", "scope_changed", "source_changed", "unchanged"]
    left_value: str = ""
    right_value: str = ""
    detail: str = ""

    def to_dict(self) -> dict[str, str]:
        return {
            "kind": self.kind,
            "identity": self.identity,
            "title": self.title,
            "change": self.change,
            "left_value": self.left_value,
            "right_value": self.right_value,
            "detail": self.detail,
        }


@dataclass(frozen=True)
class SetupDiff:
    """Pure comparison between two SetupDocuments (never queries or mutates host)."""

    left_id: str
    left_name: str
    right_id: str
    right_name: str
    desktop_mismatch: bool
    items: tuple[SetupDiffItem, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "loofi.setup-diff/v1",
            "left_id": self.left_id,
            "left_name": self.left_name,
            "right_id": self.right_id,
            "right_name": self.right_name,
            "desktop_mismatch": self.desktop_mismatch,
            "summary": {
                "added": sum(1 for i in self.items if i.change == "added"),
                "removed": sum(1 for i in self.items if i.change == "removed"),
                "changed": sum(1 for i in self.items if i.change in {"changed", "scope_changed", "source_changed"}),
                "unchanged": sum(1 for i in self.items if i.change == "unchanged"),
            },
            "items": [item.to_dict() for item in self.items],
        }


@dataclass(frozen=True)
class DriftEntry:
    """One classified item in a Blueprint drift report."""

    kind: Literal["application", "setting", "source"]
    identity: str
    title: str
    category: DriftCategory
    desired: str = ""
    current: str = ""
    message: str = ""
    source_run_id: str = ""
    last_verified_value: str = ""

    def to_dict(self) -> dict[str, str]:
        return {
            "kind": self.kind,
            "identity": self.identity,
            "title": self.title,
            "category": self.category,
            "desired": self.desired,
            "current": self.current,
            "message": self.message,
            "source_run_id": self.source_run_id,
            "last_verified_value": self.last_verified_value,
        }


@dataclass(frozen=True)
class SetupDriftReport:
    """Structured drift, conflict, and external-change report against a reference Blueprint."""

    reference_id: str
    reference_name: str
    sampled_at: float
    entries: tuple[DriftEntry, ...]
    errors: tuple[str, ...] = ()

    @property
    def counts(self) -> dict[str, int]:
        buckets = ("matching", "drifted_externally", "drifted_unapplied", "missing", "conflict", "incompatible", "unknown")
        return {key: sum(1 for entry in self.entries if entry.category == key) for key in buckets}

    def to_context_summary(self) -> dict[str, Any]:
        """Compact summary consumable by SystemContextService and InsightsEngine."""
        counts = self.counts
        return {
            "status": "error" if self.errors and not self.entries else "ok",
            "reference_id": self.reference_id,
            "reference_name": self.reference_name,
            "sampled_at": self.sampled_at,
            "matching_count": counts["matching"],
            "drifted_count": counts["drifted_externally"] + counts["drifted_unapplied"],
            "externally_changed_count": counts["drifted_externally"],
            "missing_count": counts["missing"],
            "conflict_count": counts["conflict"],
            "incompatible_count": counts["incompatible"],
            "unknown_count": counts["unknown"],
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": "loofi.setup-drift/v1",
            "reference_id": self.reference_id,
            "reference_name": self.reference_name,
            "sampled_at": self.sampled_at,
            "counts": self.counts,
            "entries": [entry.to_dict() for entry in self.entries],
            "errors": list(self.errors),
        }


@dataclass(frozen=True)
class SelectiveRestoreCandidate:
    """One setting evaluated for verifiable selective restoration via Action Center."""

    tweak_id: str
    title: str
    restorable: bool
    strategy: Literal["restore_history", "apply_reference", "none"]
    action_id: str = ""
    target_value: str = ""
    current_value: str = ""
    source_run_id: str = ""
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "tweak_id": self.tweak_id,
            "title": self.title,
            "restorable": self.restorable,
            "strategy": self.strategy,
            "action_id": self.action_id,
            "target_value": self.target_value,
            "current_value": self.current_value,
            "source_run_id": self.source_run_id,
            "reason": self.reason,
        }


def _app_label(app: SetupApplication) -> str:
    return f"{app.source}:{app.installation}:{app.ref}"


def compare_setups(
    left_id: str,
    left: SetupDocument,
    right_id: str,
    right: SetupDocument,
) -> SetupDiff:
    """Compare two saved Blueprint configurations cleanly without host probes."""
    items: list[SetupDiffItem] = []

    left_apps = {app.app_id: app for app in left.applications}
    right_apps = {app.app_id: app for app in right.applications}
    for app_id in sorted(set(left_apps) | set(right_apps)):
        l_app = left_apps.get(app_id)
        r_app = right_apps.get(app_id)
        if l_app is None and r_app is not None:
            items.append(SetupDiffItem("application", app_id, r_app.name or app_id, "added", "", _app_label(r_app)))
        elif l_app is not None and r_app is None:
            items.append(SetupDiffItem("application", app_id, l_app.name or app_id, "removed", _app_label(l_app), ""))
        elif l_app is not None and r_app is not None:
            title = r_app.name or l_app.name or app_id
            if l_app.source != r_app.source:
                items.append(
                    SetupDiffItem(
                        "application",
                        app_id,
                        title,
                        "source_changed",
                        _app_label(l_app),
                        _app_label(r_app),
                        f"Source changed ({l_app.source} -> {r_app.source})",
                    )
                )
            elif l_app.installation != r_app.installation or l_app.ref != r_app.ref:
                items.append(
                    SetupDiffItem(
                        "application",
                        app_id,
                        title,
                        "scope_changed",
                        _app_label(l_app),
                        _app_label(r_app),
                        f"Scope changed ({l_app.installation} -> {r_app.installation})",
                    )
                )
            else:
                items.append(SetupDiffItem("application", app_id, title, "unchanged", _app_label(l_app), _app_label(r_app)))

    left_tweaks = dict(left.profile.settings)
    right_tweaks = dict(right.profile.settings)
    for tweak_id in sorted(set(left_tweaks) | set(right_tweaks)):
        in_left = tweak_id in left_tweaks
        in_right = tweak_id in right_tweaks
        if not in_left and in_right:
            items.append(SetupDiffItem("setting", tweak_id, tweak_id, "added", "", str(right_tweaks[tweak_id])))
        elif in_left and not in_right:
            items.append(SetupDiffItem("setting", tweak_id, tweak_id, "removed", str(left_tweaks[tweak_id]), ""))
        else:
            l_val = str(left_tweaks[tweak_id])
            r_val = str(right_tweaks[tweak_id])
            if values_equal(tweak_id, l_val, r_val):
                items.append(SetupDiffItem("setting", tweak_id, tweak_id, "unchanged", l_val, r_val))
            else:
                items.append(SetupDiffItem("setting", tweak_id, tweak_id, "changed", l_val, r_val))

    left_sources = set(left.sources)
    right_sources = set(right.sources)
    for source_id in sorted(left_sources | right_sources):
        if source_id not in left_sources:
            items.append(SetupDiffItem("source", source_id, source_id, "added", "", "enabled"))
        elif source_id not in right_sources:
            items.append(SetupDiffItem("source", source_id, source_id, "removed", "enabled", ""))
        else:
            items.append(SetupDiffItem("source", source_id, source_id, "unchanged", "enabled", "enabled"))

    return SetupDiff(
        left_id=left_id,
        left_name=left.name,
        right_id=right_id,
        right_name=right.name,
        desktop_mismatch=(left.profile.desktop != right.profile.desktop),
        items=tuple(items),
    )


def inspect_drift(
    identifier: str,
    document: SetupDocument,
    *,
    cancelled: Callable[[], bool] = lambda: False,
) -> SetupDriftReport:
    """Read only the selected reference, without opening a mutating action controller."""
    from core.actions.catalog import SystemActionRuntime
    from core.actions.stores import ActionRunStore
    from core.executor.command_facade import CommandFacade
    from core.tasks.tweaks import _profile_desktop, snapshot, visible_tweaks
    from services.software.installed_applications import InstalledApplicationService
    from services.system.system import SystemManager

    if document.digest != identifier:
        raise ValueError("The selected configuration changed.")
    profile = SystemManager.get_platform_profile()
    desktop = _profile_desktop(profile)
    inventory = InstalledApplicationService().snapshot(cancelled=cancelled) if document.applications else InstalledInventory()
    states: tuple[TweakState, ...] = ()
    if document.profile.settings and document.profile.desktop == desktop and not cancelled():
        allowed = {tweak.id for tweak in visible_tweaks(profile) if not tweak.system_wide and not tweak.privileged}
        requested = tuple(key for key, _value in document.profile.settings if key in allowed)
        if requested:
            states = snapshot(profile, SystemActionRuntime(CommandFacade()), tweak_ids=requested, is_cancelled=cancelled)
    try:
        runs = ActionRunStore().list_read_only(limit=100, strict=True) if states and not cancelled() else ()
    except (OSError, ValueError):
        # A partial history cannot establish who last changed a setting.
        runs = ()
    return evaluate_drift(identifier, document, inventory, states, desktop=desktop, action_runs=runs)


def inspect_active_reference(identifier: str, cancelled: Callable[[], bool]) -> SetupDriftReport | None:
    """Reject stale results even if the user switches references during a scan."""
    from core.tasks.setup_configurations import SetupLibrary

    library = SetupLibrary()
    if not identifier or cancelled() or identifier != library.get_active_reference():
        return None
    report = inspect_drift(identifier, library.get(identifier), cancelled=cancelled)
    return report if not cancelled() and identifier == library.get_active_reference() else None


def evaluate_drift(
    reference_id: str,
    document: SetupDocument,
    inventory: InstalledInventory | None,
    tweak_states: Sequence[TweakState],
    *,
    desktop: str = "",
    action_runs: Sequence[Any] = (),
    enabled_sources: Iterable[str] | None = None,
    rpm_counterparts: Mapping[str, Sequence[str]] | None = None,
    now: float | None = None,
) -> SetupDriftReport:
    """Evaluate configuration drift, external changes, and conflicts against live observations."""
    sampled_at = float(now if now is not None else time.time())
    effective_inventory = (
        inventory
        if inventory is not None
        else InstalledInventory(applications=(), unknown_sources=frozenset({"fedora", "flatpak"}))
    )
    base_comparison = compare_setup(
        document,
        reference_id,
        effective_inventory,
        tweak_states,
        current_desktop=(desktop or None),
        sampled_at=sampled_at,
    )
    tweak_state_by_id = {state.tweak.id: state for state in tweak_states}
    apps_by_identity = {app.identity: app for app in document.applications}
    installed_apps = tuple(inventory.applications) if inventory is not None else ()
    installed_by_source_and_id = {(a.source, a.app_id) for a in installed_apps}
    counterparts = rpm_counterparts or {}

    entries: list[DriftEntry] = []
    for item in base_comparison.entries:
        if item.kind == "application":
            app = apps_by_identity.get(item.identity)
            category: DriftCategory = "unknown"
            message = item.message
            if item.status == "present":
                # Check for RPM vs Flatpak duplicate conflict on host.
                duplicate = _find_cross_source_conflict(app, installed_by_source_and_id, counterparts)
                if duplicate:
                    category = "conflict"
                    message = f"Installed via both {app.source if app else 'saved'} and {duplicate}."
                else:
                    category = "matching"
            elif item.status == "missing":
                duplicate = _find_cross_source_conflict(app, installed_by_source_and_id, counterparts)
                if duplicate:
                    category = "conflict"
                    message = f"Installed via {duplicate} instead of {app.source if app else 'expected source'}."
                else:
                    category = "missing"
            elif item.status in {"other_installation", "needs_target"}:
                category = "conflict"
            elif item.status == "unavailable":
                category = "unknown"
            entries.append(
                DriftEntry(
                    kind="application",
                    identity=item.identity,
                    title=item.title,
                    category=category,
                    desired=item.desired,
                    current=item.current,
                    message=message,
                )
            )
            continue

        if item.kind == "setting":
            tweak_state = tweak_state_by_id.get(item.identity)
            if item.status == "matches":
                entries.append(DriftEntry("setting", item.identity, item.title, "matching", item.desired, item.current))
            elif item.status == "wrong_desktop":
                entries.append(
                    DriftEntry("setting", item.identity, item.title, "incompatible", item.desired, item.current, item.message)
                )
            elif item.status == "unavailable":
                entries.append(
                    DriftEntry("setting", item.identity, item.title, "unknown", item.desired, item.current, item.message)
                )
            else:
                # Differentiate externally changed setting (since last verified Loofi run) vs never applied.
                source_run_id = ""
                last_verified = ""
                drift_cat: DriftCategory = "drifted_unapplied"
                msg = item.message or "Current value differs from reference Blueprint."
                if tweak_state is not None and action_runs:
                    offer = restoration_for(tweak_state.tweak, tweak_state, action_runs)
                    if offer.reason_code == "external-change":
                        drift_cat = "drifted_externally"
                        source_run_id = offer.source_run_id
                        last_verified = offer.after
                        msg = (
                            f"Changed externally since Loofi verified '{offer.after}' "
                            f"(current value: '{offer.current}')."
                        )
                    elif offer.source_run_id:
                        source_run_id = offer.source_run_id
                        last_verified = offer.after
                entries.append(
                    DriftEntry(
                        kind="setting",
                        identity=item.identity,
                        title=item.title,
                        category=drift_cat,
                        desired=item.desired,
                        current=item.current,
                        message=msg,
                        source_run_id=source_run_id,
                        last_verified_value=last_verified,
                    )
                )

    if document.sources:
        active_sources = frozenset(enabled_sources) if enabled_sources is not None else None
        for source_id in document.sources:
            if active_sources is None:
                entries.append(
                    DriftEntry("source", source_id, source_id, "unknown", "enabled", "", "Source status not inspected.")
                )
            elif source_id in active_sources:
                entries.append(DriftEntry("source", source_id, source_id, "matching", "enabled", "enabled"))
            else:
                entries.append(
                    DriftEntry(
                        "source",
                        source_id,
                        source_id,
                        "missing",
                        "enabled",
                        "disabled",
                        "Required software source is not enabled on this host.",
                    )
                )

    return SetupDriftReport(
        reference_id=reference_id,
        reference_name=document.name,
        sampled_at=sampled_at,
        entries=tuple(entries),
        errors=base_comparison.errors,
    )


def _find_cross_source_conflict(
    app: SetupApplication | None,
    installed_pairs: set[tuple[str, str]],
    counterparts: Mapping[str, Sequence[str]],
) -> str:
    if app is None:
        return ""
    if app.source == "flatpak":
        if ("fedora", app.app_id) in installed_pairs:
            return "fedora"
        for rpm_name in counterparts.get(app.app_id, ()):
            if ("fedora", rpm_name) in installed_pairs:
                return f"fedora ({rpm_name})"
    elif app.source == "fedora":
        if ("flatpak", app.app_id) in installed_pairs:
            return "flatpak"
        for flatpak_id, rpm_names in counterparts.items():
            if app.app_id in rpm_names and ("flatpak", flatpak_id) in installed_pairs:
                return f"flatpak ({flatpak_id})"
    return ""


def build_selective_restore_plan(
    drift_report: SetupDriftReport,
    tweak_states: Sequence[TweakState],
    *,
    action_runs: Sequence[Any] = (),
) -> tuple[SelectiveRestoreCandidate, ...]:
    """Identify verifiably restorable settings routed strictly through Action Center."""
    states_by_id = {state.tweak.id: state for state in tweak_states}
    candidates: list[SelectiveRestoreCandidate] = []
    for entry in drift_report.entries:
        if entry.kind != "setting" or entry.category not in {"drifted_externally", "drifted_unapplied"}:
            continue
        state = states_by_id.get(entry.identity)
        if state is None or state.status != "ready":
            candidates.append(
                SelectiveRestoreCandidate(
                    tweak_id=entry.identity,
                    title=entry.title,
                    restorable=False,
                    strategy="none",
                    current_value=entry.current,
                    reason="Setting is currently unavailable or unreadable on this host.",
                )
            )
            continue

        offer = restoration_for(state.tweak, state, action_runs) if action_runs else None
        if offer is not None and offer.source_run_id and not offer.message and values_equal(entry.identity, offer.before, entry.desired):
            candidates.append(
                SelectiveRestoreCandidate(
                    tweak_id=entry.identity,
                    title=entry.title,
                    restorable=True,
                    strategy="restore_history",
                    action_id=f"restore-{entry.identity}",
                    target_value=offer.before,
                    current_value=entry.current,
                    source_run_id=offer.source_run_id,
                    reason="Verified prior value exists in Action Center history and matches reference.",
                )
            )
        else:
            candidates.append(
                SelectiveRestoreCandidate(
                    tweak_id=entry.identity,
                    title=entry.title,
                    restorable=True,
                    strategy="apply_reference",
                    action_id=state.tweak.action_id,
                    target_value=entry.desired,
                    current_value=entry.current,
                    source_run_id=entry.source_run_id,
                    reason=(
                        "Setting was modified externally; selective restore will prepare a reviewed "
                        "Action Center change back to the reference value with independent readback."
                        if entry.category == "drifted_externally"
                        else "Selective restore will prepare a reviewed Action Center change to the reference value."
                    ),
                )
            )
    return tuple(candidates)
