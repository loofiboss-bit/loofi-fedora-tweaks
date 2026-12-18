"""Portable adaptation, chronological local versions and review isolation."""
from dataclasses import replace
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PyQt6.QtWidgets import QApplication, QComboBox, QDialog
from cli.commands.setup_commands import handle_setup
from core.tasks.setup_configurations import SetupApplication, SetupDocument, SetupLibrary, SetupProgressStore, compare_setup, serialize_setup
from core.tasks.setup_intelligence import adaptation_items, adapt_document
from core.tasks.tweak_profiles import TweakProfile
from core.tasks.tweaks import BY_ID, TweakState
from services.software.installed_applications import InstalledApplication, InstalledInventory
from ui.setup_configurations import SetupConfigurationsPage


class HarmonyBlueprintTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.library = SetupLibrary(Path(tmp.name) / "library.json")
        self.store = SetupProgressStore(Path(tmp.name) / "progress.json")
        self.original = SetupDocument("Original", (), TweakProfile("KDE", "kde", (("kde-single-click", "true"),)))
        self.key = self.library.add(self.original)
        self.library.set_active_reference(self.key)
        self.local = replace(self.original, name="Laptop")
        self.state = TweakState(BY_ID["kde-single-click"], "ready", "false")

    def test_revision_identity_is_independent_of_portable_digest(self):
        first = self.library.save_revision(self.key, self.local)
        binding = self.library.review_binding(first.setup_id, first)
        other = self.library.save_revision(self.key, self.local)
        self.assertNotEqual(binding, self.library.review_binding(other.setup_id, other))
        before = self.library.path.read_bytes()
        self.assertEqual(self.library.save_revision(self.key, self.local, previous=first), first)
        self.assertEqual(before, self.library.path.read_bytes())
        second = self.library.save_revision(self.key, replace(self.local, name="Renamed"), previous=first)
        with self.assertRaises(ValueError):
            self.library.save_revision(self.key, self.local, previous=first)
        third = self.library.restore_revision(second, first)
        reopened = SetupLibrary(self.library.path)
        self.assertEqual(reopened.revisions(first.variant_id), (first, second, third))
        self.assertEqual(third.restored_from, first.revision_id)
        self.assertEqual(first.setup_id, third.setup_id)
        self.assertNotEqual(binding, reopened.review_binding(third.setup_id, third))
        self.assertEqual(reopened.get_active_reference(), self.key)
        self.assertEqual(len(reopened.list()), 3)
        self.assertNotIn(b"revision", serialize_setup(reopened.get(third.setup_id)))
        with self.assertRaises(ValueError):
            reopened.review_binding(first.setup_id, first)
        with self.assertRaises(ValueError):
            reopened.remove(second.setup_id)
        with self.assertRaises(ValueError):
            reopened.restore_revision(third, other)

    def test_changed_reference_cannot_reconcile_an_earlier_run(self):
        head = self.library.save_revision(self.key, self.local)
        old = self.library.review_binding(head.setup_id, head)
        self.store.start(head.setup_id, head.setup_id, ("setting:kde-single-click",), review_binding=old)
        self.library.set_active_reference(None)
        new = self.library.review_binding(head.setup_id, head)
        self.assertNotEqual(old, new)
        before = self.store.list()
        comparison = compare_setup(self.local, head.setup_id, InstalledInventory(()), (replace(self.state, value="true"),))
        self.store.reconcile(head.setup_id, head.setup_id, comparison, review_binding=new)
        self.assertEqual(self.store.list(), before)
        self.store.reconcile(head.setup_id, head.setup_id, comparison, review_binding=old)
        self.assertNotEqual(self.store.list(), before)

    def test_corrupt_history_is_preserved(self):
        self.library.save_revision(self.key, self.local)
        payload = json.loads(self.library.path.read_bytes())
        payload["revisions"][0]["number"] = 2
        self.library.path.write_text(json.dumps(payload))
        with self.assertRaises(ValueError):
            self.library.add(replace(self.local, name="Another"))
        self.assertEqual(json.loads(self.library.path.read_bytes()), payload)

    def test_unavailable_hardware_and_source_conflicts_are_excluded(self):
        app = SetupApplication("flatpak", "org.mozilla.firefox", "app/org.mozilla.firefox/x86_64/stable", "user", "flathub", "Firefox")
        doc = replace(self.original, applications=(app,), profile=replace(
            self.original.profile, settings=self.original.profile.settings + (("kde-touchpad-natural-scroll", "true"),)))
        inventory = InstalledInventory((InstalledApplication("Firefox", "firefox", "fedora", "system", "firefox"),))
        states = (self.state, TweakState(BY_ID["kde-touchpad-natural-scroll"], "ready", "true"))
        items = adaptation_items(doc, inventory, states, (), "kde", touchpads=0)
        self.assertEqual([item.category for item in items], ["conflict", "compatible", "unsupported"])
        self.assertEqual(adapt_document(doc, "Laptop", items, {items[1].identity}), self.local)
        with self.assertRaises(ValueError):
            adapt_document(doc, "Laptop", items, {items[2].identity})
        self.assertEqual(adaptation_items(doc, inventory, states, (), "kde")[-1].category, "unknown")
        self.assertEqual(adaptation_items(doc, inventory, states, (), "kde", touchpads=1)[-1].category, "matching")

    def test_cli_chronology(self):
        first = self.library.save_revision(self.key, self.local)
        self.library.save_revision(self.key, self.original, previous=first)
        out = []
        with patch("core.tasks.setup_configurations.SetupLibrary", return_value=self.library), \
                patch("core.tasks.setup_configurations.SetupProgressStore", return_value=self.store):
            rc = handle_setup(SimpleNamespace(setup_action="history", setup_id=self.key), json_output=True,
                              output_json=out.append, print_fn=self.fail, error_fn=self.fail)
        self.assertEqual(rc, 0)
        self.assertEqual([row["number"] for row in out[0]["revisions"]], [1, 2])

    def test_ui_save_and_restore_stay_local(self):
        self.app = QApplication.instance() or QApplication([])
        with patch("ui.setup_configurations.SetupLibrary", return_value=self.library), \
                patch("ui.setup_configurations.SetupProgressStore", return_value=self.store):
            page = SetupConfigurationsPage()
            self.addCleanup(page.close)
            page.setup_picker.setCurrentIndex(1)
            items = adaptation_items(self.original, InstalledInventory(()), (self.state,), (), "kde")
            with patch.object(QDialog, "exec", return_value=QDialog.DialogCode.Accepted):
                page.show_adaptation(self.original, items)
                first = page._selected_revision
                page.show_adaptation(self.original, items)
                self.assertEqual(first, page._selected_revision)
            second = self.library.save_revision(self.key, self.local, previous=first)
            page.reload_setup_library()
            self.assertEqual(page._selected_revision, second)

            def choose_first(dialog):
                dialog.findChild(QComboBox).setCurrentIndex(0)
                return QDialog.DialogCode.Accepted

            with patch.object(QDialog, "exec", choose_first):
                page._variant_history()
            self.assertEqual(page._selected_revision.restored_from, first.revision_id)
            self.assertEqual(self.library.get_active_reference(), self.key)
            self.assertEqual(self.store.list(), ())
