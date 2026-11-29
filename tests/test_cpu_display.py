import re
import unittest
from xmon.canvas import Canvas
from xmon.charts import chart
from xmon.core import metric
from xmon.dashboard import Dashboard


def snapshot(rows, at=1):
    return dict(monotonic=at, boot_id="test", timestamp="test",
                hostname="SYNTHETIC", sequence=at, issues=[], metrics=rows)


class CPUDisplayTests(unittest.TestCase):
    def test_cores_have_distinct_values_and_numeric_order(self):
        d = Dashboard(["cpu"])
        d.update(snapshot([metric("cpu", name, "busy_pct", value, "%")
                           for name, value in (("total", 50), ("cpu10", 90),
                                               ("cpu2", 50), ("cpu0", 10))]))
        series = d.history.series("cpu")
        self.assertEqual([s["label"] for s in series], ["CPU0", "CPU2", "CPU10"])
        self.assertEqual([s["points"][-1][1] for s in series], [10, 50, 90])
        text = d.frame(120, 40).text()
        self.assertIn("CPU0 10.0%", text)
        self.assertIn("CPU10 90.0%", text)
        self.assertNotIn("CPU total", text)

    def test_192_cores_remain_accessible_across_device_pages(self):
        d = Dashboard(["cpu"])
        d.update(snapshot([metric("cpu", f"cpu{i}", "busy_pct", i % 100, "%")
                           for i in range(192)]))
        names = []
        page = 0
        while True:
            c = Canvas(80, 24)
            pages = chart(c, "cpu", (0, 0, 80, 24), d.history, device_page=page)
            names.extend(re.findall(r"\bCPU(\d+) ", c.text()))
            page += 1
            if page >= pages:
                break
        self.assertCountEqual(names, map(str, range(192)))

    def test_aggregate_only_recordings_and_missing_core_are_preserved(self):
        d = Dashboard(["cpu"])
        d.update(snapshot([metric("cpu", "total", "busy_pct", 37, "%")]))
        self.assertIn("CPU total 37.0%", d.frame().text())
        d.update(snapshot([metric("cpu", "cpu0", "busy_pct", None, "%")], 2))
        self.assertEqual([s["label"] for s in d.history.series("cpu")], ["CPU0"])
        self.assertIn("CPU0 N/A", d.frame().text())


class CPUAccuracyTests(unittest.TestCase):
    def test_idle_cpu_with_iowait_never_has_negative_busy(self):
        import math
        import tempfile
        from pathlib import Path
        from xmon.core import Rates
        from xmon.linux import Linux
        with tempfile.TemporaryDirectory() as folder:
            proc = Path(folder)
            c = Linux(Rates(), proc=proc, sys=proc / "sys")
            def put(idle, wait):
                (proc / "stat").write_text(f"cpu99 0 0 0 {idle} {wait} 0 0 0\n")
            put(100, 100)
            c.collect(1, "boot")
            put(102, 103)
            rows, _ = c.collect(8, "boot")
            busy = next(r["value"] for r in rows if r["name"] == "busy_pct")
            self.assertEqual(busy, 0.0)
            self.assertEqual(math.copysign(1, busy), 1)
            d = Dashboard(["cpu"])
            d.update(snapshot(rows, 8))
            self.assertIn("CPU99 0.0%", d.frame().text())
            self.assertNotIn("-0.0%", d.summary())

    def test_rolling_average_drops_expired_values_without_residual(self):
        from xmon.history import _rolling_points
        points = [(1, .3), (2, .2), (3, .1), (7, 0.0), (8, 0.0)]
        values = list(_rolling_points(points, 0, 8))
        self.assertEqual(values[-1], (8, 0.0))
        self.assertTrue(all(v >= 0 for _, v in values))
        points = [(1, 1e16), (2, 1.0), (6, 1.0)]
        self.assertEqual(list(_rolling_points(points, 0, 6))[-1], (6, 1.0))
