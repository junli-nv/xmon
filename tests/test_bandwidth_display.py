import copy
import unittest
from xmon.core import metric
from xmon.dashboard import Dashboard
from xmon.charts import chart, decimal_number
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
    def test_plain_decimals_preserve_small_values_and_integer_zeros(self):
        for value, text in ((0, "0"), (2e-5, "0.00002"), (4e-5, "0.00004"),
                            (8e-9, "0.000000008"), (400, "400"), (1000, "1000")):
            self.assertEqual(decimal_number(value), text)

    def test_small_traffic_ticks_legends_and_summary_agree(self):
        d = Dashboard(["rdma"])
        original = sample([2500, 5000])
        saved = copy.deepcopy(original)
        d.update(original)
        text = d.frame(120, 30).text()
        self.assertIn("Gb/s", text)
        self.assertIn("RX 0.00002 TX 0.00002", text)
        self.assertIn("RX 0.00004 TX 0.00004", text)
        self.assertNotRegex(text, r"\de[+-]\d")
        self.assertIn("(Gb/s)", d.summary())
        self.assertIn("RX 0.00002", d.summary())
        self.assertEqual(original, saved)

    def test_mixed_ports_keep_common_units_and_nonzero_small_legend(self):
        d = Dashboard(["rdma"])
        d.update(sample([2500, 50e9]))
        text = d.frame(120, 30).text()
        self.assertIn("RX 0.00002 TX 0.00002", text)
        self.assertIn("RX 400 TX 400", text)
        self.assertIn("Gb/s", text)
        self.assertNotIn("kb/s", text)
        self.assertEqual(d.history.series("rdma")[0]["points"][-1][1], 2500*8/1e9)

    def test_paging_keeps_scale_from_all_ports(self):
        h = History()
        h.update(sample([2500]*5+[100e9]))
        for page in (0, 1):
            canvas = Canvas(80, 24)
            chart(canvas, "rdma", (0, 0, 80, 24), h, device_page=page)
            text = canvas.text()
            self.assertIn("Gb/s", text)
            self.assertIn("800", text)
            self.assertNotRegex(text, r"\de[+-]\d")

    def test_tiny_rate_expands_axis_margin_instead_of_clipping_ticks(self):
        h = History()
        h.update(sample([1]))
        canvas = Canvas(80, 24)
        chart(canvas, "rdma", (0, 0, 80, 24), h)
        self.assertIn("0.000000008", canvas.text())
        self.assertIn("0.000000004", canvas.text())

    def test_physical_missing_and_frozen_window(self):
        h = History()
        h.update(sample([None], group="roce-physical"))
        self.assertIsNone(h.series("rdma", scope="physical")[0]["points"][-1][1])
        h.update(sample([2500], at=2, group="roce-physical"))
        h.update(sample([100e9], at=3, group="roce-physical"))
        canvas = Canvas(80, 24)
        chart(canvas, "rdma", (0, 0, 80, 24), h, end=2, scope="physical")
        self.assertIn("0.00002", canvas.text())
        self.assertIn("Gb/s", canvas.text())
