"""Atomic, bounded stores for v14 Action Center plans and runs."""

from __future__ import annotations

import json
import math
import time
from pathlib import Path
from typing import Iterable, List, Mapping

from core.actions.contracts import ActionPlan, ActionRun
from core.state.atomic_io import advisory_lock, atomic_write_json, atomic_write_text
from core.state.paths import StatePaths
from core.state.version_constants import ACTION_PLAN_SCHEMA_VERSION, ACTION_RUN_SCHEMA_VERSION

MAX_ACTION_PLANS = 200
MAX_ACTION_RUNS = 100


class ActionStoreVersionError(ValueError):
    """Raised rather than overwriting state written by a newer application."""


def _validate_plan_record(raw: Mapping) -> None:
    """Reject fields that the historical reader would silently coerce or drop."""
    for name in ("plan_id", "action_id"):
        if not isinstance(raw.get(name), str) or not raw[name].strip():
            raise ValueError(f"Invalid persisted {name}.")
    for name in ("parameters", "policy_decision"):
        if name in raw and not isinstance(raw[name], Mapping):
            raise ValueError(f"Invalid persisted {name}.")
    policy = raw.get("policy_decision", {})
    if "facts" in policy and not isinstance(policy["facts"], Mapping):
        raise ValueError("Invalid persisted policy facts.")
    for name in ("preview", "affected_resources"):
        if name in raw and (not isinstance(raw[name], list) or any(not isinstance(item, str) for item in raw[name])):
            raise ValueError(f"Invalid persisted {name}.")
    history = raw.get("state_history", [])
    if not isinstance(history, list) or any(not isinstance(item, Mapping) for item in history):
        raise ValueError("Invalid persisted state history.")
    for name in ("created_at", "expires_at"):
        if name in raw and (isinstance(raw[name], bool) or not math.isfinite(float(raw[name]))):
            raise ValueError(f"Invalid persisted {name}.")
    if "state" in raw and raw["state"] not in {"planned", "ready", "needs_review", "blocked"}:
        raise ValueError("Invalid persisted plan state.")
    if raw.get("finding_context") is not None and not isinstance(raw["finding_context"], Mapping):
        raise ValueError("Invalid persisted finding context.")


class ActionPlanStore:
    """Atomic JSON store retaining recent plans and plans pinned by retained runs."""

    def __init__(self, path: Path | None = None, *, max_plans: int = MAX_ACTION_PLANS):
        self.path = path or (StatePaths.from_environment().data / "action_plans.json")
        self.max_plans = max(1, max_plans)

    def _load_unlocked(self, *, migrate: bool = True) -> list[ActionPlan]:
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return []
        except (json.JSONDecodeError, TypeError, ValueError) as exc:
            raise ValueError("Action plans are unreadable; preserve the file and review State Doctor before recovery.") from exc
        if not isinstance(payload, Mapping):
            raise ValueError("Action plans contain an invalid document; preserve the file and review State Doctor before recovery.")
        try:
            raw_version = payload.get("schema_version", 0)
            if isinstance(raw_version, bool) or not isinstance(raw_version, (int, str)) or not str(raw_version).isdigit():
                raise ValueError("Invalid plan schema version.")
            version = int(raw_version)
        except (TypeError, ValueError) as exc:
            raise ActionStoreVersionError(
                "Action Center plan state has an invalid schema version; preserve it "
                "and use a compatible recovery path."
            ) from exc
        if version not in {1, 2, 3, ACTION_PLAN_SCHEMA_VERSION}:
            raise ActionStoreVersionError(
                f"Action Center plan state uses unsupported schema version {version}; "
                "preserve it and use a compatible newer application."
            )
        raw_plans = payload.get("plans")
        if not isinstance(raw_plans, list):
            raise ValueError("Action plans contain an invalid plan list; preserve the file and review State Doctor before recovery.")
        plans: list[ActionPlan] = []
        for raw in raw_plans:
            if not isinstance(raw, Mapping):
                raise ValueError("Action plans contain an invalid record; preserve the file and review State Doctor before recovery.")
            try:
                _validate_plan_record(raw)
                plans.append(ActionPlan.from_dict(raw))
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError("Action plans contain an invalid plan; preserve the file and review State Doctor before recovery.") from exc
        if migrate and version in {1, 2, 3}:
            self._write_unlocked(plans)
        return plans

    def _write_unlocked(
        self,
        plans: list[ActionPlan],
        *,
        pinned_plan_ids: Iterable[str] = (),
    ) -> None:
        retained = list(plans[-self.max_plans :])
        pinned = {pid for pid in pinned_plan_ids if pid}
        if pinned:
            retained_ids = {candidate.plan_id for candidate in retained}
            extra = [
                candidate
                for candidate in plans[: -self.max_plans]
                if candidate.plan_id in pinned and candidate.plan_id not in retained_ids
            ]
            retained = extra + retained
        atomic_write_json(
            self.path,
            {
                "schema_version": ACTION_PLAN_SCHEMA_VERSION,
                "plans": [candidate.to_dict() for candidate in retained],
            },
        )

    def list(self, *, limit: int | None = None) -> list[ActionPlan]:
        with advisory_lock(self.path):
            plans = self._load_unlocked()
        return plans[-limit:] if limit is not None else plans

    def list_read_only(self, *, limit: int | None = None) -> List[ActionPlan]:
        """Read supported plans without migrating or rewriting their store."""
        with advisory_lock(self.path):
            plans = self._load_unlocked(migrate=False)
        return plans[-limit:] if limit is not None else plans

    def get(self, plan_id: str) -> ActionPlan | None:
        return next((plan for plan in reversed(self.list()) if plan.plan_id == plan_id), None)

    def get_read_only(self, plan_id: str) -> ActionPlan | None:
        """Read one plan without migrating or rewriting its store."""
        return next((plan for plan in reversed(self.list_read_only()) if plan.plan_id == plan_id), None)

    def save(self, plan: ActionPlan, *, pinned_plan_ids: Iterable[str] = ()) -> None:
        with advisory_lock(self.path):
            plans = [candidate for candidate in self._load_unlocked() if candidate.plan_id != plan.plan_id]
            plans.append(plan)
            self._write_unlocked(plans, pinned_plan_ids=pinned_plan_ids)


class ActionRunStore:
    """Atomic JSONL store retaining the newest 100 run records."""

    def __init__(self, path: Path | None = None, *, max_runs: int = MAX_ACTION_RUNS):
        self.path = path or (StatePaths.from_environment().data / "action_runs.jsonl")
        self.max_runs = max(1, max_runs)

    def _load_unlocked(self, *, migrate: bool = True, strict: bool = False) -> list[ActionRun]:
        # Any path that can migrate or rewrite state must preserve corrupt input.
        strict = strict or migrate
        try:
            lines = self.path.read_text(encoding="utf-8").splitlines()
        except FileNotFoundError:
            return []
        except OSError:
            if strict:
                raise
            return []
        runs: list[ActionRun] = []
        migration_required = False
        for line in lines:
            try:
                raw = json.loads(line)
            except (json.JSONDecodeError, TypeError):
                if strict:
                    raise ValueError("Action history contains an unreadable record.")
                continue
            if not isinstance(raw, Mapping):
                if strict:
                    raise ValueError("Action history contains an invalid record.")
                continue
            try:
                version = int(raw.get("action_run_schema_version", 0))
            except (TypeError, ValueError) as exc:
                raise ActionStoreVersionError(
                    "Action Center run state has an invalid schema version; preserve it "
                    "and use a compatible recovery path."
                ) from exc
            if version not in {1, 2, 3, ACTION_RUN_SCHEMA_VERSION}:
                raise ActionStoreVersionError(
                    f"Action Center run state uses unsupported schema version {version}; "
                    "preserve it and use a compatible newer application."
                )
            migration_required = migration_required or version in {1, 2, 3}
            try:
                runs.append(ActionRun.from_dict(raw))
            except (KeyError, TypeError, ValueError):
                if strict:
                    raise ValueError("Action history contains an invalid run.")
                continue
        if migrate and migration_required:
            self._write_unlocked(runs)
        return runs

    def _write_unlocked(self, runs: list[ActionRun]) -> None:
        records = []
        for run in runs[-self.max_runs :]:
            records.append(json.dumps({"action_run_schema_version": ACTION_RUN_SCHEMA_VERSION, **run.to_dict()}, sort_keys=True, default=str))
        atomic_write_text(self.path, ("\n".join(records) + "\n") if records else "")

    def list(self, *, limit: int | None = None) -> list[ActionRun]:
        with advisory_lock(self.path):
            runs = self._load_unlocked()
        return runs[-limit:] if limit is not None else runs

    def list_read_only(self, *, limit: int | None = None, strict: bool = False) -> List[ActionRun]:
        """Read supported runs without migrating or rewriting their store."""
        with advisory_lock(self.path):
            runs = self._load_unlocked(migrate=False, strict=strict)
        return runs[-limit:] if limit is not None else runs

    def get(self, run_id: str) -> ActionRun | None:
        # Targeted history navigation must not migrate or rewrite saved state.
        return next((run for run in reversed(self.list_read_only()) if run.run_id == run_id), None)

    def save(self, run: ActionRun) -> None:
        with advisory_lock(self.path):
            runs = self._load_unlocked()
            for index, candidate in enumerate(runs):
                if candidate.run_id == run.run_id:
                    runs[index] = run
                    break
            else:
                runs.append(run)
            # Preserve creation order even across result updates and clock changes.
            self._write_unlocked(runs)

    def interrupt_incomplete(self, *, now: float | None = None) -> List[ActionRun]:
        """Mark stale non-terminal work interrupted; never retry or roll it back."""
        timestamp = time.time() if now is None else now
        interrupted: List[ActionRun] = []
        with advisory_lock(self.path):
            runs = self._load_unlocked()
            for run in runs:
                # Only execution-in-progress is abandoned on restart.  A
                # persisted ``verifying`` state is the deliberate hand-off
                # between ``apply`` and the separate CLI/GUI verify step.
                if run.state == "running":
                    run.transition("interrupted", "application-restart", at=timestamp)
                    run.recovery_status = "manual-review-required"
                    interrupted.append(run)
            if interrupted:
                self._write_unlocked(runs)
        return interrupted
