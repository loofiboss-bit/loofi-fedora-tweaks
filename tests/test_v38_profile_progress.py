"""Restart and review boundaries for personal setting plans."""
from __future__ import annotations

import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication, QDialog, QDialogButtonBox

from core.actions.catalog import ActionCatalog
from core.actions.operation_controller import OperationController
from core.actions.orchestrator import ActionCenterOrchestrator
from core.actions.stores import ActionPlanStore, ActionRunStore
from core.executor.action_result import ActionResult
from core.state.atomic_io import StateBusyError, advisory_lock
from core.tasks.profile_progress import ProfileProgressStore
from core.tasks.tweak_profiles import ProfileEntryResult, TweakProfile, review_profile
from core.tasks.tweaks import BY_ID
from test_tweaks_v30_2 import HistoryRuntime
from ui.tweak_profile_views import ProfileLibraryView
from ui.tweak_profiles import ProfileSelectionDialog, TweakProfilesMixin


class TestProfileProgress(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.store = ProfileProgressStore(root / "selection.json")
        runs = ActionRunStore(root / "runs.jsonl")
        self.runtime = HistoryRuntime(store=runs)
        self.facade = Mock()
        self.facade.execute.side_effect = self.execute
        orchestrator = ActionCenterOrchestrator(
            catalog=ActionCatalog(), runtime=self.runtime, facade=self.facade,
            plan_store=ActionPlanStore(root / "plans.json"), run_store=runs, lease_path=root / "lease")
        self.controller = OperationController(orchestrator=orchestrator, facade=self.facade)
        self.ids = ("gnome-battery", "gnome-keyboard-repeat", "gnome-animations")
        profile = TweakProfile("Daily", "gnome", tuple(zip(self.ids, ("true", "false", "false"))))
        self.review = review_profile(profile, self.controller)

    def execute(self, command, **kwargs):
        self.assertEqual(kwargs["authority"], "action_center")
        tweak = next(t for t in BY_ID.values() if t.action_id == kwargs["action_id"])
        self.runtime.output[tweak.id] = command[-1]
        return ActionResult.ok("Saved", exit_code=0)

    def interrupt(self):
        result = self.store.apply(self.review, self.controller, selected_ids=self.ids, confirmed=True,
                                  is_cancelled=lambda: self.facade.execute.called)
        self.assertEqual(result.status, "cancelled", result.message)
        self.store = ProfileProgressStore(self.store.path)
        plan, = self.store.pending()
        self.assertEqual([step.status for step in plan.steps], ["succeeded", "cancelled", "not_started"])
        return plan

    def test_selective_resume_requires_fresh_approval_and_reads_each_value_again(self):
        result = self.store.apply(self.review, self.controller, selected_ids=self.ids, confirmed=False)
        self.assertEqual(result.status, "confirmation_required")
        self.assertFalse(self.store.path.exists())
        plan = self.interrupt()
        self.runtime.output[self.ids[1]] = "false"
        fresh = plan.review(self.controller)
        self.assertEqual([item.status for item in fresh.entries], ["completed", "unchanged", "ready"])
        for approved in (False, True):
            outcome = self.store.apply(fresh, self.controller, selected_ids=self.ids[2:], confirmed=approved, previous=plan)
            self.assertEqual(outcome.success, approved)
            self.assertEqual(self.facade.execute.call_count, 1 + approved)
            self.assertEqual(self.store.pending(), () if approved else (plan,))

    def test_earlier_change_is_never_replayed_even_after_history_expiry(self):
        plan = self.interrupt()
        self.runtime.output[self.ids[0]] = "false"
        self.assertEqual(plan.review(self.controller).entries[0].status, "completed")
        self.runtime.store = None
        self.assertEqual(plan.review(self.controller).entries[0].status, "unconfirmed")
        with self.assertRaises(ValueError):
            self.store.apply(self.review, self.controller, selected_ids=self.ids, confirmed=True, previous=plan)
        self.assertEqual(self.facade.execute.call_count, 1)

    def test_drift_blocks_remaining_actions(self):
        plan = self.interrupt()
        fresh = plan.review(self.controller)
        self.runtime.output[self.ids[1]] = "false"
        result = self.store.apply(fresh, self.controller, selected_ids=self.ids[1:], confirmed=True, previous=plan)
        self.assertEqual(result.status, "blocked")
        self.assertEqual([s.status for s in self.store.pending()[0].steps], ["succeeded", "blocked", "not_started"])
        self.assertEqual(self.facade.execute.call_count, 1)

    def test_partial_resume_preserves_deferred_choices_and_verified_progress(self):
        plan = self.interrupt()
        outcome = self.store.apply(plan.review(self.controller), self.controller, selected_ids=self.ids[1:2],
                                   confirmed=True, previous=plan)
        self.assertTrue(outcome.success)
        remaining, = self.store.pending()
        self.assertEqual([s.status for s in remaining.steps], ["succeeded", "succeeded", "not_started"])
        self.assertEqual([e.status for e in remaining.review(self.controller).entries], ["completed", "completed", "ready"])
        self.assertEqual(self.facade.execute.call_count, 2)

    def test_expired_review_and_invalid_selection(self):
        with self.assertRaises(ValueError):
            self.store.start(self.review, ["unknown"])
        expired = replace(self.review, created_at=1)
        result = self.store.apply(expired, self.controller, selected_ids=self.ids, confirmed=True)
        self.assertEqual(result.status, "blocked")
        self.facade.execute.assert_not_called()

    def test_unavailable_progress_storage_prevents_execution(self):
        with patch("core.tasks.profile_progress.atomic_write_json", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.store.apply(self.review, self.controller, selected_ids=self.ids, confirmed=True)
        self.facade.execute.assert_not_called()

    def test_failed_checkpoint_stops_the_plan(self):
        record = self.store.record

        def checkpoint(plan_id, row):
            if row.status == "succeeded":
                raise OSError("disk full")
            record(plan_id, row)

        with patch.object(self.store, "record", side_effect=checkpoint):
            result = self.store.apply(self.review, self.controller, selected_ids=self.ids, confirmed=True)
        self.assertEqual(result.status, "interrupted")
        self.assertEqual(self.facade.execute.call_count, 1)
        plan, = self.store.pending()
        self.assertEqual([step.status for step in plan.steps], ["running", "not_started", "not_started"])
        self.assertEqual(plan.review(self.controller).entries[0].status, "unchanged")

    def test_crash_after_write_is_not_proof_of_verification(self):
        def power_loss(command, **kwargs):
            self.execute(command, **kwargs)
            raise KeyboardInterrupt

        self.facade.execute.side_effect = power_loss
        with self.assertRaises(KeyboardInterrupt):
            self.store.apply(self.review, self.controller, selected_ids=self.ids, confirmed=True)
        plan, = ProfileProgressStore(self.store.path).pending()
        self.assertEqual(plan.steps[0].status, "running")
        self.assertEqual(plan.review(self.controller).entries[0].status, "unchanged")
        self.assertEqual(self.facade.execute.call_count, 1)

    def test_multiple_plans_exact_dismissal_and_stale_review(self):
        first = self.store.start(self.review, self.ids[:1])
        second = self.store.start(self.review, self.ids[1:])
        self.assertEqual(self.store.pending(), (second, first))
        with advisory_lock(self.store.path.with_suffix(".execution")):
            with self.assertRaises(StateBusyError):
                self.store.dismiss(first)
            with self.assertRaises(StateBusyError):
                self.store.apply(self.review, self.controller, selected_ids=self.ids[:1], confirmed=True, previous=first)
        self.store.record(first.id, ProfileEntryResult(self.ids[0], "failed", "error"))
        with self.assertRaises(ValueError):
            self.store.dismiss(first)
        with self.assertRaises(ValueError):
            self.store.apply(self.review, self.controller, selected_ids=self.ids[:1], confirmed=True, previous=first)
        self.store.dismiss(second)
        self.assertEqual(self.store.pending()[0].id, first.id)
        self.facade.execute.assert_not_called()

    def test_private_minimal_selection_and_invalid_files(self):
        plan = self.store.start(self.review, self.ids[:1])
        path = self.store.path
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(plan.settings, ((self.ids[0], "true"),))
        data = json.loads(path.read_text())
        self.assertEqual(set(data["plans"][0]["steps"][0]), {"id", "status", "value", "run_id"})
        path.write_text(json.dumps(data).replace(self.ids[0], "unknown"))
        changed = self.store.pending()[0]
        review = changed.review(self.controller)
        self.assertEqual(review.entries[0].status, "unavailable")
        with self.assertRaises(ValueError):
            self.store.apply(review, self.controller, selected_ids=["unknown"], confirmed=True, previous=changed)
        for invalid in ("{", "x" * 262145, json.dumps(dict(data, schema_version=2)),
                        json.dumps(data).replace(self.ids[0], "bad/id"),
                        json.dumps(dict(data, plans=data["plans"] * 2))):
            path.write_text(invalid)
            with self.assertRaises(ValueError):
                self.store.pending()
        path.unlink()
        path.symlink_to(path.with_name("missing"))
        with self.assertRaises(ValueError):
            self.store.pending()
        self.facade.execute.assert_not_called()

    def test_library_selection_review_and_cancel_are_read_only(self):
        plan = self.interrupt()
        other = self.store.start(self.review, self.ids[1:])
        library = ProfileLibraryView()
        received = []
        library.actionRequested.connect(lambda *args: received.append(args))
        library.set_pending_plans(self.store.pending())
        library.pending_plans.setCurrentIndex(1)
        library.resume_button.click()
        self.assertEqual(received, [("resume", plan)])
        owner, page = Mock(), Mock()
        owner.tr = page.tr = lambda text: text
        with patch("ui.tweak_profiles.ProfileSelectionDialog") as dialog:
            dialog.return_value.exec.return_value = QDialog.DialogCode.Rejected
            TweakProfilesMixin._review_tweak_profile_import(owner, page, plan.review(self.controller), previous=plan)
            rows = dialog.call_args.args[2]
        owner._new_utility_operation_adapter.assert_not_called()
        self.assertEqual(self.store.pending(), (other, plan))
        selection = ProfileSelectionDialog("Review", "Changes", rows, **dialog.call_args.kwargs)
        self.assertEqual(selection.selected_ids(), self.ids[1:])
        for index in (1, 2):
            selection.entries.item(index).setCheckState(Qt.CheckState.Unchecked)
        buttons = selection.findChild(QDialogButtonBox)
        self.assertFalse(buttons.button(QDialogButtonBox.StandardButton.Ok).isEnabled())
        self.assertEqual(self.facade.execute.call_count, 1)
