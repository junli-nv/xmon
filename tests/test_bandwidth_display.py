import copy
import re
import unittest
from unittest.mock import patch
from xmon.core import metric
from xmon.dashboard import Dashboard
from xmon.charts import chart
from xmon.canvas import Canvas
from xmon.history import History


def sample(values, at=1, group="rdma-port"):
    fields = ("port_rcv_data_per_s", "port_xmit_data_per_s") if group == "rdma-port" else (
        "rx_bytes_phy_per_s", "tx_bytes_phy_per_s")
    return dict(monotonic=at, boot_id="test", hostname="SYNTHETIC",
        timestamp="2026-01-01T00:00:00+00:00", sequence=at, issues=[],
        metrics=[metric(group, f"port{index}", field, value, "B/s")
                 for index, value in enumerate(values) for field in fields])


class BandwidthDisplayTests(unittest.TestCase):
    def test_small_traffic_ticks_legends_and_summary_agree(self):
        d = Dashboard(["rdma"])
        original = sample([2500, 5000])
        saved = copy.deepcopy(original)
        d.update(original)
        text = d.frame(120, 30).text()
        self.assertIn("Gb/s", text)
        self.assertIn("RX 0.0 TX 0.0", text)
        self.assertIn("5s avg", text)
        self.assertNotRegex(text, r"\de[+-]\d")
        self.assertIn("(Gb/s, 5s avg)", d.summary())
        self.assertIn("RX 0.0", d.summary())
        self.assertEqual(original, saved)

    def test_mixed_ports_keep_common_units_and_full_precision_samples(self):
        d = Dashboard(["rdma"])
        d.update(sample([2500, 50e9]))
        text = d.frame(120, 30).text()
        self.assertIn("RX 0.0 TX 0.0", text)
        self.assertIn("RX 400.0 TX 400.0", text)
        self.assertIn("Gb/s", text)
        self.assertNotIn("kb/s", text)
        self.assertEqual(d.history.series("rdma")[0]["points"][-1][1], 2500*8/1e9)

    def test_paging_keeps_scale_from_all_ports(self):
        h = History()
        h.update(sample([2500]*39+[100e9]))
        for page in (0, 1):
            canvas = Canvas(80, 24)
            pages = chart(canvas, "rdma", (0, 0, 80, 24), h, device_page=page)
            self.assertGreater(pages, 1)
            text = canvas.text()
            self.assertIn(f"devices {page+1}/{pages}", text)
            self.assertIn("Gb/s", text)
            self.assertIn("800", text)
            self.assertNotRegex(text, r"\de[+-]\d")

    def test_tiny_rate_has_distinct_one_decimal_ticks(self):
        h = History()
        h.update(sample([1]))
        canvas = Canvas(80, 24)
        chart(canvas, "rdma", (0, 0, 80, 24), h)
        self.assertIn("0.2", canvas.text())
        self.assertIn("0.1", canvas.text())

    def test_physical_missing_and_frozen_window(self):
        h = History()
        h.update(sample([None], group="roce-physical"))
        self.assertIsNone(h.series("rdma", scope="physical")[0]["points"][-1][1])
        h.update(sample([2500], at=2, group="roce-physical"))
        h.update(sample([100e9], at=3, group="roce-physical"))
        canvas = Canvas(80, 24)
        chart(canvas, "rdma", (0, 0, 80, 24), h, end=2, scope="physical")
        self.assertIn("RX 0.0 TX 0.0", canvas.text())
        self.assertIn("Gb/s", canvas.text())

    def test_rising_traffic_legend_matches_last_point_and_zoom(self):
        d = Dashboard(["rdma"])
        for at, speed in ((1, 0), (2, 400), (3, 800), (4, 800), (5, 800), (6, 800)):
            d.update(sample([speed * 1e9 / 8], at=at))
        with patch.object(Canvas, "curve", autospec=True) as draw:
            text = d.frame(120, 30).text()
        self.assertIn("port0 RX 720.0 TX 720.0", text)
        self.assertIn("port0 RX 720.0 TX 720.0", d.summary())
        self.assertEqual([call.args[2][-1] for call in draw.call_args_list], [(6, 720)] * 2)
        d.key("-")
        self.assertIn("port0 RX 720.0 TX 720.0", d.frame(120, 30).text())
        d.update(sample([100e9], at=7))
        self.assertIn("port0 RX 800.0 TX 800.0", d.summary())

    def test_average_has_no_lookahead_and_preserves_gaps(self):
        h = History()
        for at, speed in ((1, 100), (4, 200), (5, None), (6, 400), (9, 800)):
            h.update(sample([speed * 1e9 / 8 if speed is not None else None], at=at))
        points = h.series("rdma", window=2, end=6)[0]["points"]
        self.assertEqual(points, [(4, 150.0), (5, None), (6, 400.0)])
        canvas = Canvas(80, 24)
        chart(canvas, "rdma", (0, 0, 80, 24), h, end=5)
        self.assertIn("port0 RX - TX -", canvas.text())

    def test_mixed_rdma_speeds_prioritize_eight_active_workload_ports(self):
        metrics = []
        ports = [(f"aa{i}:1", 100, 1) for i in range(4)]
        ports += [(f"zz{i}:1", 800, 1) for i in range(8)]
        ports += [("aa-down:1", 800, 0)]
        for name, speed, active in ports:
            metrics += [
                metric("rdma-port", name, "active", active, "bool"),
                metric("rdma-port", name, "link_speed", speed, "Gb/s"),
                metric("rdma-port", name, "port_rcv_data_per_s", 0, "B/s"),
                metric("rdma-port", name, "port_xmit_data_per_s", 0, "B/s"),
            ]
        snapshot = sample([])
        snapshot["metrics"] = copy.deepcopy(metrics)
        dashboard = Dashboard(["gpu", "vram", "power", "rdma"])
        dashboard.update(snapshot)
        text = dashboard.frame(160, 48).text()
        names = re.findall(r"\b(?:aa(?:\d+|-down)|zz\d+):1", text)
        self.assertEqual(names[:8], [f"zz{i}:1" for i in range(8)])
        self.assertIn("aa0:1", names)
        self.assertEqual(names[-1], "aa-down:1")
        self.assertEqual(snapshot["metrics"], metrics)

    def test_rdma_view_displays_sixteen_ports_and_pages_larger_sets(self):
        for group in ("rdma-port", "roce-physical"):
            scope = "logical" if group == "rdma-port" else "physical"
            with self.subTest(scope=scope):
                h = History()
                h.update(sample([0]*16, group=group))
                canvas = Canvas(120, 40)
                pages = chart(canvas, "rdma", (0, 0, 120, 40), h, scope=scope)
                self.assertEqual(pages, 1)
                self.assertCountEqual(re.findall(r"\bport(\d+) RX", canvas.text()), map(str, range(16)))

                h.update(sample([0]*48, at=2, group=group))
                names = []
                page = 0
                while True:
                    canvas = Canvas(80, 24)
                    pages = chart(canvas, "rdma", (0, 0, 80, 24), h, device_page=page, scope=scope)
                    self.assertGreater(pages, 1)
                    names.extend(re.findall(r"\bport(\d+) RX", canvas.text()))
                    page += 1
                    if page >= pages:
                        break
                self.assertCountEqual(names, map(str, range(48)))

    def test_only_verified_management_ports_are_hidden_from_rdma_views(self):
        names = ("unusual-name:1", "nvl_named_workload:1")
        snapshot = sample([1, 2])
        for metric_row in snapshot["metrics"]:
            metric_row["entity"] = names[int(metric_row["entity"][-1])]
        snapshot["metrics"].extend([
            metric("roce-physical", "bridge-net", "rx_bytes_phy_per_s", 3, "B/s"),
            metric("roce-physical", "ordinary-net", "rx_bytes_phy_per_s", 4, "B/s"),
        ])
        snapshot["topology"] = {"devices": [
            {"rdma": "unusual-name", "pci": "0000:03:00.0", "role": "nvswitch-management"},
            {"rdma": "nvl_named_workload", "pci": "0000:04:00.0", "role": "unknown"}],
            "physical_ports": [
                {"netdev": "bridge-net", "pci": "0000:03:00.0"},
                {"netdev": "ordinary-net", "pci": "0000:04:00.0"}]}
        original = copy.deepcopy(snapshot)
        history = History()
        history.update(snapshot)
        self.assertEqual({row["entity"] for row in history.series("rdma")}, {names[1]})
        self.assertEqual({row["entity"] for row in history.series("rdma", scope="physical")}, {"ordinary-net"})
        self.assertEqual(snapshot, original)
