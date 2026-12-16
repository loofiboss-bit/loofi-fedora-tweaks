"""Cross-process review of an interrupted personal profile in the disposable KDE guest."""
from __future__ import annotations

import json
import subprocess
import sys

from core.actions.operation_controller import OperationController
from core.actions.stores import ActionRunStore
from core.tasks.profile_progress import ProfileProgressStore
from helpers import application_environment, click, wait_for_node, wait_until

# Independent KDE readback, unrelated to the ShowFullPath and BrowseThroughArchives
# settings under test elsewhere in this guest.
SETTINGS = (
    ("kde-dolphin-editable-location", "EditableUrl", "false"),
    ("kde-dolphin-remember-tabs", "RememberOpenedTabs", "true"),
    ("kde-dolphin-confirm-close-tabs", "ConfirmClosingMultipleTabs", "true"),
)
NAME = "Interrupted guest selection"


def _values() -> tuple[str, ...]:
    values = []
    for _, key, default in SETTINGS:
        result = subprocess.run(
            ["kreadconfig6", "--file", "dolphinrc", "--group", "General", "--key", key, "--default", default],
            check=True, capture_output=True, text=True, timeout=10,
        )
        value = result.stdout.strip().lower()
        assert value in {"true", "false"}
        values.append(value)
    return tuple(values)


def _runs() -> dict[str, str]:
    actions = {"set-" + key for key, _, _ in SETTINGS}
    return {run.run_id: run.action_id for run in ActionRunStore().list_read_only(strict=True) if run.action_id in actions}


def interrupt_after_verified_change() -> str:
    """Stop the RPM's real profile writer immediately after the first durable readback."""
    store = ProfileProgressStore()
    assert not store.pending()
    before = _values()
    targets = tuple("true" if value == "false" else "false" for value in before)
    selection = [(key, target) for (key, _, _), target in zip(SETTINGS, targets, strict=True)]
    writer = """
import json
import os
import sys
from core.actions.operation_controller import OperationController
from core.tasks.profile_progress import ProfileProgressStore
from core.tasks.tweak_profiles import TweakProfile, review_profile

class InterruptedWriter(ProfileProgressStore):
    def record(self, plan_id, result):
        super().record(plan_id, result)
        if result.status == 'succeeded':
            os._exit(86)

controller = OperationController()
profile = TweakProfile(sys.argv[1], 'kde', tuple(map(tuple, json.loads(sys.argv[2]))))
review = review_profile(profile, controller)
assert all(row.status == 'ready' for row in review.entries), review
InterruptedWriter().apply(review, controller, confirmed=True, selected_ids=[row.id for row in review.entries])
"""
    process = subprocess.run(
        [sys.executable, "-c", writer, NAME, json.dumps(selection)], env=application_environment(),
        text=True, capture_output=True, check=False, timeout=90,
    )
    assert process.returncode == 86, process.stderr
    plan, = store.pending()
    assert plan.settings == tuple(selection)
    assert [row.status for row in plan.steps] == ["succeeded", "not_started", "not_started"]
    assert _values() == (targets[0], before[1], before[2])
    # Mimic a manual desktop change outside Loofi while it is interrupted.
    subprocess.run(["kwriteconfig6", "--file", "dolphinrc", "--group", "General", "--key",
                    SETTINGS[1][1], targets[1]], check=True, timeout=10)
    assert _values() == (targets[0], targets[1], before[2])
    return plan.id


def review_interrupted_profile(plan_id: str, *, approve: bool) -> None:
    """Re-enter from Overview and require explicit consent for the single remaining row."""
    store = ProfileProgressStore()
    plan, = store.pending()
    assert plan.id == plan_id and plan.name == NAME
    assert tuple(row.id for row in plan.steps) == tuple(key for key, _, _ in SETTINGS)
    targets = tuple(row.value for row in plan.steps)
    before = _values()
    assert before[:2] == targets[:2] and before[2] != targets[2]
    runs = _runs()
    assert runs == {plan.steps[0].run_id: "set-" + SETTINGS[0][0]}
    review = plan.review(OperationController())
    assert [row.status for row in review.entries] == ["completed", "unchanged", "ready"]
    wait_for_node("Overview", role="table cell").click()
    wait_for_node("Open profiles", enabled=True, timeout=30).click()
    wait_for_node("Review unfinished plan", enabled=True, timeout=60).click()
    wait_for_node("Review unfinished plan: " + NAME, timeout=60)
    wait_for_node("Apply selected settings", enabled=True)
    assert _values() == before and _runs() == runs
    if not approve:
        click("Cancel")
        wait_for_node("Review unfinished plan", enabled=True)
        assert store.pending() == (plan,)
        assert _values() == before and _runs() == runs
        return
    click("Apply selected settings")
    wait_until(lambda: not store.pending(), timeout=90, message="The newly approved selection did not finish")
    assert _values() == targets
    after = _runs()
    assert {key: value for key, value in after.items() if key in runs} == runs
    assert [action for key, action in after.items() if key not in runs] == ["set-" + SETTINGS[2][0]]
