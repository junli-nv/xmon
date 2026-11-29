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
