"""Local observations from fixture readings only."""
from dataclasses import replace
from pathlib import Path
from threading import Event
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import MagicMock, patch

from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from core.diagnostics.adaptive import AdaptiveHistory, RETENTION
from core.tasks.next_steps import all_insights
from services.hardware.battery_readings import battery_percentages
from services.system.dashboard import DashboardService, DashboardSnapshot, MetricReading
from ui.dashboard_controller import DashboardController
from ui.fix_workflow import FixWorkflowPage


def cpu(stamp, level):
    return MetricReading("cpu.usage", "cpu", "CPU", level, "%", "ready", "/proc/stat", stamp)


def temperature(stamp, level):
    return MetricReading("temperature:0", "temperature", "Package", level, "°C", "ready", "/private/device", stamp, sensor_type="cpu")


def battery(stamp, level, state="Discharging"):
    return MetricReading("battery:0", "battery", "BAT0", level, "%", "ready", "/private/device", stamp, detail=state)


class AdaptiveTests(unittest.TestCase):
    def setUp(self):
        cache = tempfile.TemporaryDirectory()
        self.addCleanup(cache.cleanup)
        self.path = Path(cache.name) / "data.sqlite"
        self.history = AdaptiveHistory(self.path)

    def test_sustained_difference_and_expiry(self):
        for stamp in range(1000, 1481, 5):
            readings = (cpu(stamp, 10 if stamp <= 1360 else 80),)
            event = self.history.observe(readings, stamp)
            if stamp < 1480:
                self.assertFalse(event["findings"])
        self.assertEqual(event["findings"][0]["count"], 6)
        self.assertEqual(event["findings"][0]["usual"], 10)
        data = {"adaptive": event}
        current = all_insights(data, now=1480)
        self.assertEqual(current[0].context["symptom"], "system_slow")
        self.assertFalse(any(i.id.startswith("adaptive-") for i in all_insights(data, now=1496)))
        self.assertFalse(self.history.observe(readings, 1496)["findings"])
        AdaptiveHistory(self.path).observe((), 1481 + RETENTION)
        with sqlite3.connect(self.path) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM periods").fetchone()[0], 0)
        conn.close()

    def test_temperature_different_load_and_profile_are_not_comparable(self):
        for stamp in range(1000, 1721, 5):
            readings = (cpu(stamp, 10 if stamp <= 1360 or stamp > 1480 else 50), temperature(stamp, 45 if stamp <= 1360 else 75))
            event = self.history.observe(readings, stamp, "balanced" if stamp <= 1480 else "performance")
            self.assertFalse(any(f["kind"] == "temperature" for f in event["findings"]))
        self.assertNotIn(b"/private/device", self.path.read_bytes())

    def test_battery_needs_continuous_discharge(self):
        for offset in range(0, 4801, 10):
            stamp = 1000 + offset
            level = 96 - min(offset, 3600) / 600 - max(0, offset - 3600) / 200
            readings = (cpu(stamp, 10), battery(stamp, level))
            event = self.history.observe(readings, stamp)
            if offset < 4800:
                self.assertFalse(event["findings"])
        self.assertEqual(event["findings"][0]["kind"], "battery")
        self.assertEqual(event["findings"][0]["current"], 18)
        self.assertEqual(all_insights({"adaptive": event}, now=5800)[0].context["symptom"], "battery_problem")
        self.assertFalse(self.history.observe((cpu(5810, 10), battery(5810, 80, "Charging")), 5810)["findings"])

    def test_gaps_and_unclassified_sensors_never_complete_a_period(self):
        for stamp in range(1000, 1800, 20):
            readings = (cpu(stamp, 50), replace(temperature(stamp, 90), sensor_type="unknown"))
            self.assertFalse(self.history.observe(readings, stamp)["findings"])
        with sqlite3.connect(self.path) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM periods").fetchone()[0], 0)
        conn.close()

    def test_charge_and_health_use_coherent_units(self):
        values = {"energy_full": "100", "charge_now": "20", "charge_full": "40", "charge_full_design": "50"}
        self.assertEqual(battery_percentages(values.get), (50, 80, "charge"))
        del values["charge_full"]
        self.assertEqual(battery_percentages(values.get), (None, None, None))

    def test_history_unavailable_does_not_break_sampling(self):
        self.path.write_bytes(b"corrupt")
        event = self.history.observe((cpu(1000, 70),), 1000)
        self.assertEqual(event["status"], "unavailable")
        self.assertFalse(event["findings"])


class HealthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    @patch("services.system.dashboard.DashboardService")
    def test_slow_probe_does_not_block_or_replace_fast_readings(self, factory):
        entered, release = Event(), Event()

        def temperatures():
            entered.set()
            release.wait(2)
            return [temperature(1000, 60)]

        service = DashboardService(collector=MagicMock(), adaptive_history=MagicMock(), clock=lambda: 1000)
        service._facts = MagicMock(return_value={})
        service._fast = MagicMock(return_value=[cpu(1000, 30)])
        service._temperatures = temperatures
        service._gpus = service._batteries = service._storage = MagicMock(return_value=[])
        service._read = MagicMock(return_value="balanced")
        service._maintenance = MagicMock(return_value={})
        factory.return_value = service
        controller = DashboardController()
        try:
            controller.set_consumer_active("overview", True)
            self.assertTrue(entered.wait(1))
            for _ in range(100):
                QTest.qWait(5)
                if controller.latest_snapshot:
                    break
            self.assertEqual(controller.latest_snapshot.metrics, (cpu(1000, 30),))
            release.set()
            for _ in range(100):
                QTest.qWait(5)
                if not controller.busy:
                    break
            self.assertEqual(controller.latest_snapshot.metrics, (cpu(1000, 30), temperature(1000, 60)))
            service._history.observe.assert_called_once_with(controller.latest_snapshot.metrics, 1000, "balanced")
        finally:
            release.set()
            self.assertTrue(controller.cleanup())

    @patch("ui.fix_workflow.FixWorkflowPage")
    def test_lazy_health_factory_binds_the_window_sampler(self, page_class):
        from ui.main_window_utility import MainWindowUtilityMixin
        window = MagicMock()
        window._platform_profile = None
        page = MainWindowUtilityMixin._create_utility_workflow_page(window, "fix")
        self.assertIs(page, page_class.return_value)
        page.set_dashboard_controller.assert_called_once_with(window._shared_dashboard_controller.return_value)

    def test_health_consumes_shared_observations_only_while_visible(self):
        controller = MagicMock()
        now = time.time()
        finding = dict(kind="battery", current=18, usual=6, sampled_at=now, count=7)
        history = dict(status="ready", observed_at=now, power="Discharging", findings=(finding,))
        controller.latest_snapshot = DashboardSnapshot((cpu(now, 10), battery(now, 55)), {}, now, {"adaptive": history})
        sessions = MagicMock()
        sessions.latest.return_value = (None, "")
        page = FixWorkflowPage(history=sessions)
        self.addCleanup(page.cleanup)
        page.set_dashboard_controller(controller)
        page.show()
        controller.set_consumer_active.assert_called_with("health", True)
        self.assertIn("Battery drain", page.observations.title_label.text())
        self.assertIn("7 comparable periods", page.observation_details.details.toPlainText())
        self.assertTrue(page.focus_task("battery_problem"))
        page.hide()
        controller.set_consumer_active.assert_called_with("health", False)
