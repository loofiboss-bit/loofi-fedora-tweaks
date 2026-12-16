"""Private, restartable personal setting selections. No execution grants are stored."""
from __future__ import annotations

import json
import re
import uuid
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any, Callable, Iterable

from core.actions.operation_controller import OperationController
from core.state.atomic_io import advisory_lock, atomic_write_json
from core.state.inventory import StateInventory
from core.tasks.tweak_history import read_tweak_runs
from core.tasks.tweak_profiles import (
    ProfileEntryResult, ProfileResult, ProfileReview, TweakProfile, _unique_object,
    apply_profile, parse_profile, review_profile,
)
from core.tasks.tweaks import BY_ID

_MAX_BYTES = 256 * 1024
_MAX_PLANS = 30
_SCHEMA = "loofi.profile-progress"
_STATUSES = {"not_started", "running", "succeeded", "blocked", "cancelled", "interrupted", "failed", "verification_failed"}


@dataclass(frozen=True)
class ProgressStep:
    id: str
    value: str
    status: str = "not_started"
    run_id: str = ""


@dataclass(frozen=True)
class ProfileProgress:
    id: str
    name: str
    desktop: str
    steps: tuple[ProgressStep, ...]

    @property
    def settings(self) -> tuple[tuple[str, str], ...]:
        return tuple((step.id, step.value) for step in self.steps)

    def review(self, controller: OperationController, is_cancelled: Callable[[], bool] | None = None) -> ProfileReview:
        """Read the exact saved targets again. A later change to a completed row is a new task."""
        profile = TweakProfile(self.name, self.desktop, self.settings)
        fresh = review_profile(profile, controller, is_cancelled=is_cancelled)
        runs, _ = read_tweak_runs(controller.orchestrator.runtime)
        history = {run.run_id: run for run in runs}
        entries = []
        for entry, step in zip(fresh.entries, self.steps, strict=True):
            if step.status == "succeeded":
                # Never reselect an earlier completed step, even after its proof expired.
                run = history.get(step.run_id)
                verified = (run is not None and run.action_id == entry.action_id
                            and run.parameters == {"value": step.value}
                            and run.state == "succeeded" and run.completed_at is not None
                            and (run.verification_result or {}).get("success") is True)
                entry = replace(entry, status="completed" if verified else "unconfirmed")
            entries.append(entry)
        return replace(fresh, entries=tuple(entries))


def _parse_plan(data: Any) -> ProfileProgress:
    if (not isinstance(data, dict) or set(data) != {"id", "name", "desktop", "steps"}
            or not isinstance(data["id"], str) or not re.fullmatch(r"[a-f0-9]{32}", data["id"])
            or not isinstance(data["steps"], list) or not data["steps"]):
        raise ValueError("Invalid unfinished profile.")
    steps = []
    for row in data["steps"]:
        if (not isinstance(row, dict) or set(row) != {"id", "value", "status", "run_id"}
                or not isinstance(row["status"], str) or row["status"] not in _STATUSES
                or not isinstance(row["run_id"], str) or not re.fullmatch(r"[a-zA-Z0-9_.-]{0,128}", row["run_id"])):
            raise ValueError("Invalid profile progress row.")
        steps.append(ProgressStep(**row))
    progress = ProfileProgress(data["id"], data["name"], data["desktop"], tuple(steps))
    profile = TweakProfile(progress.name, progress.desktop, progress.settings)
    parse_profile(json.dumps(profile.to_dict()).encode())
    return progress


class ProfileProgressStore:
    """Only keep unfinished selections. Verified operations live in Action Center."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or StateInventory().get("profile_progress").path

    def pending(self) -> tuple[ProfileProgress, ...]:
        if self.path.is_symlink():
            raise ValueError("Profile progress must not be a symbolic link.")
        if not self.path.exists():
            return ()
        if not self.path.is_file() or self.path.stat().st_size > _MAX_BYTES:
            raise ValueError("Invalid profile progress file.")
        try:
            data = json.loads(self.path.read_bytes(), object_pairs_hook=_unique_object)
        except RecursionError as exc:
            raise ValueError("Invalid profile progress file.") from exc
        if (not isinstance(data, dict) or set(data) != {"schema_id", "schema_version", "plans"}
                or data["schema_id"] != _SCHEMA or type(data["schema_version"]) is not int or data["schema_version"] != 1
                or not isinstance(data["plans"], list) or len(data["plans"]) > _MAX_PLANS):
            raise ValueError("Unknown or invalid profile progress format.")
        plans = tuple(_parse_plan(item) for item in data["plans"])
        if len({item.id for item in plans}) != len(plans):
            raise ValueError("Duplicate profile progress ID.")
        return plans

    def _write(self, plans: list[ProfileProgress]) -> None:
        data = {"schema_id": _SCHEMA, "schema_version": 1, "plans": [asdict(item) for item in plans]}
        if len(plans) > _MAX_PLANS or len(json.dumps(data, indent=2).encode()) > _MAX_BYTES:
            raise ValueError("Close an unfinished profile before starting another one.")
        if self.path.with_suffix(self.path.suffix + ".lkg").is_symlink():
            raise ValueError("Profile progress backup must not be a symbolic link.")
        atomic_write_json(self.path, data, mode=0o600)

    def start(self, review: ProfileReview, selected_ids: Iterable[str], *, previous: ProfileProgress | None = None) -> ProfileProgress:
        selected = set(selected_ids)
        entries = [item for item in review.entries if item.id in selected]
        if not selected or {item.id for item in entries} != selected:
            raise ValueError("Choose available personal settings from the current review.")
        for item in entries:
            tweak = BY_ID.get(item.id)
            if (item.status != "ready" or tweak is None or tweak.privileged or tweak.system_wide
                    or tweak.desktop != review.desktop or item.action_id != tweak.action_id):
                raise ValueError("Only supported personal settings can be resumed.")
        steps = tuple(ProgressStep(item.id, item.value) for item in entries)
        plan = ProfileProgress(uuid.uuid4().hex, review.name, review.desktop, steps)
        _parse_plan(json.loads(json.dumps(asdict(plan))))
        with advisory_lock(self.path):
            plans = list(self.pending())
            if previous is not None:
                remaining = {(step.id, step.value) for step in previous.steps if step.status != "succeeded"}
                if (previous not in plans or previous.desktop != plan.desktop or previous.name != plan.name
                        or not set(plan.settings) <= remaining):
                    raise ValueError("The unfinished plan changed. Refresh and review it again.")
                # Unchecking a change defers it. Only a fresh matching read or an
                # explicit dismissal can retire an unfinished, unselected row.
                matched = {(entry.id, entry.value) for entry in review.entries if entry.status == "unchanged"}
                plan = replace(plan, steps=tuple(
                    ProgressStep(step.id, step.value) if step.id in selected else step
                    for step in previous.steps if step.status == "succeeded" or (step.id, step.value) not in matched
                ))
                plans.remove(previous)
            self._write([plan, *plans])
        return plan

    def record(self, plan_id: str, result: ProfileEntryResult) -> None:
        with advisory_lock(self.path):
            plans = list(self.pending())
            plan = next((item for item in plans if item.id == plan_id), None)
            if plan is None or result.id not in dict(plan.settings):
                raise ValueError("The unfinished plan is no longer available.")
            status = result.status if result.status in _STATUSES else "failed"
            steps = tuple(
                replace(step, status=status, run_id=result.run_id or "") if step.id == result.id else step
                for step in plan.steps
            )
            if all(step.status == "succeeded" for step in steps):
                plans.remove(plan)
            else:
                updated = replace(plan, steps=steps)
                _parse_plan(json.loads(json.dumps(asdict(updated))))
                plans[plans.index(plan)] = updated
            self._write(plans)

    def dismiss(self, plan: ProfileProgress) -> None:
        """Forget an exact unfinished selection without changing any desktop value."""
        with advisory_lock(self.path.with_suffix(".execution"), timeout=0), advisory_lock(self.path):
            plans = list(self.pending())
            if plan not in plans:
                raise ValueError("The unfinished plan changed. Refresh and review it again.")
            plans.remove(plan)
            self._write(plans)

    def apply(self, review: ProfileReview, controller: OperationController, *, selected_ids: Iterable[str],
              confirmed: bool, previous: ProfileProgress | None = None,
              is_cancelled: Callable[[], bool] | None = None) -> ProfileResult:
        """Save the selection before execution, never the confirmation or command vectors."""
        if not confirmed:
            return ProfileResult("confirmation_required", (), "Review the profile and explicitly confirm its changes.")
        selected = tuple(selected_ids)
        # Keep a second window from replacing a running plan between checkpoints.
        # The kernel releases this lease when the applying process exits.
        with advisory_lock(self.path.with_suffix(".execution"), timeout=0):
            plan = self.start(review, selected, previous=previous)
            return apply_profile(review, controller, confirmed=True, selected_ids=selected, is_cancelled=is_cancelled,
                                 progress=lambda result: self.record(plan.id, result))
