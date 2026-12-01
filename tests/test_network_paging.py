import re
import unittest
from xmon.canvas import Canvas
from xmon.charts import chart
from xmon.core import metric
from xmon.dashboard import Dashboard
from xmon.history import DEFAULT


class NetworkPagingTests(unittest.TestCase):
    def dashboard(self, names):
        d = Dashboard((set(DEFAULT) - {"tensor"}) | {"network"})
        rows = []
        for name in names:
            rows.append(metric("netdev", name, "physical_ethernet_up", 1, "bool"))
            for direction in ("rx", "tx"):
                rows.append(metric("netdev", name, direction + "_bytes_per_s", 1e9, "B/s"))
        d.update(dict(monotonic=1, timestamp="test", hostname="SYNTHETIC",
                      sequence=1, issues=[], metrics=rows))
        return d

    def test_expanded_network_shows_more_than_four_legend_rows(self):
        names = [f"ens{i:04d}f0np0" for i in range(20)]
        d = self.dashboard(names)
        d.focus = "network"
        d.key("ENTER")
        text = d.frame(80, 40).text()
        for name in names:
            self.assertIn(name + " RX 1.0 TX 1.0", text)
        self.assertNotRegex(text, r"devices \d+/\d+")

    def test_device_keys_cover_all_ports_in_default_layout(self):
        names = [f"ens{i:04d}f0np0" for i in range(10)]
        d = self.dashboard(names)
        text = d.frame(160, 48).text()
        first = re.findall(r"ens\d{4}f0np0 RX", text)
        self.assertGreater(len(first), 4)
        while d.focus != "network":
            d.key("TAB")
        d.key("]")
        second = d.frame(160, 48).text()
        seen = first + re.findall(r"ens\d{4}f0np0 RX", second)
        self.assertCountEqual(seen, [name + " RX" for name in names])
        d.key("[")
        self.assertEqual(d.frame(160, 48).text(), text)

    def test_small_chart_pages_every_port_without_clipping(self):
        names = [f"ens{i:04d}f0np0" for i in range(48)]
        d = self.dashboard(names)
        seen = []
        page = 0
        while True:
            canvas = Canvas(80, 24)
            pages = chart(canvas, "network", (0, 0, 80, 24), d.history,
                          device_page=page)
            seen.extend(re.findall(r"ens\d{4}f0np0 RX", canvas.text()))
            page += 1
            if page >= pages:
                break
        self.assertGreater(pages, 1)
        self.assertIn("[ ] devices", canvas.text().splitlines()[-1])
        self.assertCountEqual(seen, [name + " RX" for name in names])

    def test_every_chart_uses_available_space_for_sixteen_devices(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from xmon.history import PANELS

        series = [
            dict(entity=f"dev{i:02d}", label=f"dev{i:02d}", direction=direction,
                 capacity=None, color=1, points=[(1, 1.0)])
            for i in range(16) for direction in ("RX", "TX")
        ]
        history = SimpleNamespace(end=1, series=lambda *args: series)
        for panel in set(PANELS) - {"top"}:
            with self.subTest(panel=panel):
                canvas = Canvas(120, 40)
                with patch.object(Canvas, "curve", autospec=True) as draw:
                    pages = chart(canvas, panel, (0, 0, 120, 40), history)
                self.assertEqual(pages, 1)
                self.assertEqual(draw.call_count, 32)
                for i in range(16):
                    self.assertIn(f"dev{i:02d} RX", canvas.text())
