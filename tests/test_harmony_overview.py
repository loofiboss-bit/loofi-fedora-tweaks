"""Harmony compact dashboard and progressive disclosure regressions."""

from dataclasses import replace
from unittest import TestCase

from core.tasks.next_steps import NextStep
from PyQt6.QtWidgets import QApplication
from services.system.dashboard import DashboardSnapshot, MetricReading
from ui.icon_pack import get_qicon
from ui.overview_page import OverviewPage


class TestHarmonyOverview(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.page = OverviewPage()
        self.addCleanup(self.page.deleteLater)
        self.strip = self.page.hardware

    def test_device_selection_reflow_and_details(self):
        readings = tuple(
            MetricReading(key, group, key, value, unit, "ready", "fixture", 1.0, sensor_type=sensor)
            for key, group, value, unit, sensor in (
                ("memory", "memory", 42, "%", ""),
                ("ssd", "temperature", 51, "°C", "storage"),
                ("BAT0.health", "battery", 98, "%", ""),
                ("storage", "storage", 47, "%", ""),
                ("cpu", "cpu", 20, "%", ""),
                ("BAT0", "battery", 64, "%", ""),
                ("package", "temperature", 48, "°C", "cpu"),
            )
        )
        self.page.set_snapshot(DashboardSnapshot(readings, {}, 1))
        self.assertEqual(self.strip._keys, ("cpu", "memory", "temperature", "battery"))
        self.assertEqual(self.strip.cells["battery"].value.text(), "64%")
        self.assertEqual(self.strip.cells["temperature"].value.text(), "48°C")
        for width, expected in ((920, (0, 3)), (380, (1, 1)), (200, (3, 0))):
            self.strip.resize(width, 360)
            self.strip._arrange()
            self.assertEqual(self.strip.grid.getItemPosition(3)[:2], expected)
        self.page.set_snapshot(DashboardSnapshot(readings[:5], {}, 2))
        self.assertEqual(self.strip._keys, ("cpu", "memory", "storage"))
        self.assertFalse(self.strip.cells["battery"].graph.points)
        self.page.details_button.click()
        self.assertFalse(self.page._rows["ssd"].isHidden())

    def test_repeated_or_stale_sample_never_invents_live_trend(self):
        cpu = MetricReading("cpu", "cpu", "CPU", 28, "%", "ready", "fixture", 1)
        for stamp in (1, 2):
            self.page.set_snapshot(DashboardSnapshot((cpu,), {}, stamp))
        self.page.set_snapshot(DashboardSnapshot((replace(cpu, status="stale"),), {}, 3))
        cell = self.strip.cells["cpu"]
        self.assertEqual(list(cell.graph.points), [28, None])
        self.assertIn("Last known", cell.value.text())

    def test_evidence_stays_available_without_crowding_the_summary(self):
        step = NextStep(
            "update", "Update", "Review packages", "maintenance:updates", "Review", evidence=(("Source", "system"),), benefit="Review changes first"
        )
        self.page._show_next_steps((step,))
        grid = self.page._next_step_rows[0].layout()
        self.assertEqual(grid.itemAt(1).widget().text(), step.reason)
        evidence = grid.itemAt(3).widget().details.toPlainText()
        self.assertIn(step.benefit, evidence)
        self.assertIn("system", evidence)

    def test_bundled_harmony_icons_are_available(self):
        for name in ("battery", "temperature", "blueprint", "tweaks", "sidebar"):
            self.assertFalse(get_qicon(name, 20, "#ffffff").pixmap(20, 20).isNull(), name)
