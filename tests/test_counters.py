from pathlib import Path
import tempfile
import unittest
from xmon.core import Rates, metric
from xmon.rdma import RDMA


class CounterTests(unittest.TestCase):
    def test_actual_elapsed_and_large_integer_precision(self):
        rates = Rates()
        base = 2**63
        self.assertEqual(rates.rate("x", base, 10, "A"), (None, "warmup"))
        self.assertEqual(rates.rate("x", base+16, 12, "A"), (8, "ok"))

    def test_reset_identity_and_gap_never_make_spikes(self):
        rates = Rates()
        rates.rate("x", 100, 1, "A")
        self.assertEqual(rates.rate("x", 10, 2, "A"), (None, "reset"))
        self.assertEqual(rates.rate("x", 12, 3, "B"), (None, "reset"))
        self.assertEqual(rates.rate("x", None, 4, "B"), (None, "unavailable"))
        self.assertEqual(rates.rate("x", 30, 5, "B"), (None, "warmup"))
        rates.retain(set())
        self.assertEqual(rates.rate("x", 40, 6, "B"), (None, "warmup"))

    def test_invalid_values_do_not_turn_into_zero(self):
        for value in (None, True, float("nan"), float("inf")):
            self.assertIsNone(metric("g", "e", "n", value, "W")["value"])
        self.assertEqual(metric("g", "e", "n", 0, "W")["value"], 0)


class RDMATests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.port = self.root / "class/infiniband/mlx5_0/ports/2"
        self.put("state", "4: ACTIVE")
        self.put("rate", "400 Gb/sec (4X NDR)")
        self.put("link_layer", "InfiniBand")
        self.put("counters/port_rcv_data", "100000000")
        self.put("counters/port_xmit_data", "200000000")
        self.collector = RDMA(Rates(), sys=self.root)

    def put(self, name, text):
        path = self.port / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def values(self, at):
        rows, issues = self.collector.collect(at, "boot")
        return {r["name"]: r for r in rows}

    def test_port_two_units_and_direction_utilization(self):
        self.assertEqual(self.values(1)["port_rcv_data_per_s"]["status"], "warmup")
        self.put("counters/port_rcv_data", "225000000")
        values = self.values(3)
        self.assertEqual(values["port_rcv_data_per_s"]["value"], 250000000)
        self.assertEqual(values["port_rcv_data_per_s"]["unit"], "B/s")
        self.assertEqual(values["port_rcv_data_util_pct"]["value"], .5)
        self.assertEqual(values["port_xmit_data_per_s"]["value"], 0)

    def test_reset_inactive_and_missing_are_explicit(self):
        self.values(1)
        self.put("counters/port_rcv_data", "1")
        self.assertEqual(self.values(2)["port_rcv_data_per_s"]["status"], "reset")
        self.put("state", "1: DOWN")
        values = self.values(3)
        self.assertEqual(values["port_rcv_data"]["value"], 1)
        self.assertEqual(values["port_rcv_data_per_s"]["status"], "inactive")
        self.put("state", "4: ACTIVE")
        self.assertEqual(self.values(4)["port_rcv_data_per_s"]["status"], "warmup")
        (self.port / "counters/port_rcv_data").unlink()
        self.assertIsNone(self.values(5)["port_rcv_data_per_s"]["value"])


class PFCTests(unittest.TestCase):
    def test_priority_five_uses_actual_elapsed_and_mlx5_units(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            driver = root / "class/net/eth0/device/driver"
            driver.parent.mkdir(parents=True)
            driver.symlink_to(root / "drivers/mlx5_core")
            calls, count = [], [1000000]
            def run(argv, **kwargs):
                calls.append(argv)
                return SimpleNamespace(returncode=0, stdout=f"rx_prio5_pause_duration: {count[0]}\nrx_prio5_pause: 0\n")
            collector = RDMA(Rates(), sys=root, runner=run)
            with patch("xmon.rdma.time.monotonic", side_effect=[100, 102]):
                collector.physical({"eth0"}, "boot")
                count[0] += 500000
                rows, issues = collector.physical({"eth0"}, "boot")
            pct = next(r for r in rows if r["name"] == "rx_prio5_pause_duration_pct")
            self.assertEqual(pct["value"], 25)
            self.assertFalse(issues)
            self.assertEqual(calls, [["ethtool", "-S", "eth0"]]*2)
