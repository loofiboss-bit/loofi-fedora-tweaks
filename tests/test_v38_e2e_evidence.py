"""Offline release-report validation without a host desktop or libvirt session."""
from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

from e2e import release_evidence as gate


def _suite(required):
    suite = ET.Element("testsuite")
    for module, names in required.items():
        for name in names:
            ET.SubElement(suite, "testcase", classname=f"e2e.tests.{module}", name=name)
    return suite


class TestGuestEvidence(unittest.TestCase):
    def setUp(self):
        storage = TemporaryDirectory()
        self.addCleanup(storage.cleanup)
        self.directory = Path(storage.name)
        self.rpm = self.directory / "candidate-example" / "test.noarch.rpm"
        self.rpm.parent.mkdir()
        self.rpm.write_bytes(b"fixture")
        digest = hashlib.sha256(self.rpm.read_bytes()).hexdigest()
        self.artifact = {"sha256": digest, "artifact_path": str(self.rpm), "filename": self.rpm.name}
        self.boots = {"before_boot_id": "ba341d33-f545-4b25-90d9-4c8dd4c4a0e9",
                      "after_boot_id": "9ce47a5f-650f-484d-ba85-09e1e9e4ea56"}
        self.summary = {"fedora_release": "45", "desktop": "x11", "rpm": self.artifact, "reboot": self.boots, "exit_code": 0, "status": "passed"}
        self.json("summary.json", self.summary)
        for suffix, phase, required, key in (
            ("", "before-reboot", gate.BEFORE, "before_boot_id"),
            ("-after-reboot", "after-reboot", gate.AFTER, "after_boot_id"),
        ):
            self.json(f"guest-result{suffix}.json", {
                "exit_code": 0, "status": "passed", "pytest_exit_code": 0, "phase": phase, "boot_id": self.boots[key],
                "desktop": "x11", "fedora_release": "45", "rpm_sha256": digest, "setup_fixture_exit_code": 0 if not suffix else None,
            })
            ET.ElementTree(_suite(required)).write(self.directory / f"junit{suffix}.xml")
        self.update = {
            **self.boots, "activation_requested": True, "verification": {"status": "succeeded"},
            "before_packages": ["loofi-e2e-offline-update|1.0-1|noarch"], "after_packages": ["loofi-e2e-offline-update|2.0-1|noarch"],
        }
        self.json("offline-update-evidence-after-reboot.json", self.update)

    def json(self, filename, data):
        (self.directory / filename).write_text(json.dumps(data), encoding="utf-8")

    def verify(self):
        gate.verify_reports(self.directory, self.artifact, self.boots, "x11")

    def test_release_contract_points_to_real_guest_tests_without_importing_the_host_guard(self):
        directory = Path(__file__).resolve().parents[1] / "e2e" / "tests"
        for required in (gate.BEFORE, gate.AFTER):
            for module, names in required.items():
                tree = ast.parse((directory / (module + ".py")).read_text())
                functions = {item.name for item in tree.body if isinstance(item, ast.FunctionDef)}
                self.assertLessEqual(set(names), functions)
        self.assertIn("test_interrupted_profile_requires_fresh_review_after_app_restart", gate.BEFORE["test_00_everyday_ux"])
        self.assertIn("test_interrupted_profile_requires_new_approval_after_guest_reboot", gate.AFTER["test_guest_reboot"])

    def test_other_phase_skips_are_allowed_but_required_skips_do_not_pass(self):
        suite = _suite(gate.BEFORE)
        skipped = ET.SubElement(suite, "testcase", classname="test_guest_reboot", name=gate.AFTER["test_guest_reboot"][0])
        ET.SubElement(skipped, "skipped")
        ET.ElementTree(suite).write(self.directory / "junit.xml")
        self.verify()
        ET.SubElement(suite[0], "skipped")
        ET.ElementTree(suite).write(self.directory / "junit.xml")
        with self.assertRaisesRegex(ValueError, "skipped"):
            self.verify()

    def test_green_summary_never_masks_missing_failed_or_duplicated_test(self):
        path = self.directory / "junit-after-reboot.xml"
        path.unlink()
        with self.assertRaises(FileNotFoundError):
            self.verify()
        for kind in ("missing", "failure", "error", "duplicate", "skipped"):
            with self.subTest(kind=kind):
                suite = _suite(gate.AFTER)
                if kind == "missing":
                    suite.remove(suite[-1])
                elif kind == "duplicate":
                    suite.append(suite[-1])
                else:
                    ET.SubElement(suite[-1], kind)
                ET.ElementTree(suite).write(path)
                with self.assertRaises(ValueError):
                    self.verify()

    def test_disallow_dtd_in_guest_reports(self):
        (self.directory / "junit.xml").write_text("<!DOCTYPE testsuite><testsuite/>")
        with self.assertRaisesRegex(ValueError, "invalid JUnit"):
            self.verify()

    def test_reject_replaced_artifact_and_unrelated_usable_rpm(self):
        self.rpm.write_bytes(b"unrelated package")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            self.verify()
        self.artifact["artifact_path"] = str(self.directory / "unexpected.rpm")
        with self.assertRaisesRegex(ValueError, "retained candidate"):
            self.verify()

    def test_require_boot_change_and_fresh_phase_identity(self):
        with self.assertRaisesRegex(ValueError, "did not change"):
            gate.verify_reports(self.directory, self.artifact, {**self.boots, "before_boot_id": self.boots["after_boot_id"]}, "x11")
        path = "guest-result.json"
        original = json.loads((self.directory / path).read_bytes())
        for key, value in (("rpm_sha256", "9" * 64), ("boot_id", self.boots["after_boot_id"]), ("phase", "after-reboot"),
                           ("desktop", "wayland"), ("fedora_release", "44"), ("status", "skipped"), ("setup_fixture_exit_code", 1),
                           ("exit_code", 1), ("pytest_exit_code", 1)):
            with self.subTest(key=key):
                self.json(path, {**original, key: value})
                with self.assertRaisesRegex(ValueError, "identity mismatch"):
                    self.verify()

    def test_require_independent_offline_update_readback(self):
        for key, value in (("before_packages", []), ("after_packages", self.update["before_packages"]),
                           ("verification", {"status": "awaiting_reboot"}), ("activation_requested", False),
                           ("after_boot_id", self.boots["before_boot_id"])):
            with self.subTest(key=key):
                self.json("offline-update-evidence-after-reboot.json", {**self.update, key: value})
                with self.assertRaisesRegex(ValueError, "Offline update"):
                    self.verify()

    @patch("builtins.print")
    @patch("sys.argv", new_callable=list)
    def test_command_requires_successful_host_summary(self, argv, _print):
        argv.extend(["verify", str(self.directory)])
        self.assertEqual(gate.main(), 0)
        self.json("summary.json", {**self.summary, "status": "failed"})
        self.assertEqual(gate.main(), 1)
