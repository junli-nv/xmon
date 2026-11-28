import unittest
from unittest.mock import patch
from xmon.core import metric
from xmon.dcgm import DCGM, identities, nvlink_totals
from xmon.history import History
from xmon.dashboard import Dashboard

U = "GPU-11111111-2222-3333-4444-555555555555"


class AdvancedGPUTests(unittest.TestCase):
    def test_discovery_uses_uuid_not_matching_nvml_index(self):
        text = f"| 7 | Name: example |\n| | Device UUID: {U} |"
        self.assertEqual(identities(text), {7: U})
        self.assertFalse(identities("| 0 | Name: x |\n| | Device UUID: GPU-truncated... |"))

    def test_rates_ratios_invalid_and_stale(self):
        d = DCGM()
        d.attempted, d.mapping = True, {7: U}
        d.feed("GPU 7 0.25", (1004,), 10)
        d.feed("GPU 7 400000000000 N/A", (1011, 1012), 10)
        base = [metric("gpu", U, "memory_total", 100, "B", source="NVML GPU0")]
        rows, issues = d.collect_for(base, 11, True)
        values = {r["name"]: r["value"] for r in rows}
        self.assertEqual(values["tensor_active"], 25)
        self.assertEqual(values["nvlink_tx"], 400000000000)
        self.assertIsNone(values["nvlink_rx"])
        self.assertTrue(issues)
        self.assertTrue(all(r["value"] is None for r in d.collect_for(base, 14, True)[0]))
        d.feed("GPU 7 nan", (1004,), 15)
        self.assertIsNone(d.cache[U, 1004][1])
        d.feed("GPU 7 1.1", (1004,), 15)
        self.assertIsNone(d.cache[U, 1004][1])

    def test_disabled_does_not_launch_dcgm(self):
        d = DCGM()
        with patch.object(d, "start") as start:
            rows, issues = d.collect_for([metric("gpu", U, "power", 500, "W")], 20, False)
        start.assert_not_called()
        self.assertFalse(issues)
        self.assertTrue(all(r["value"] is None and r["status"] == "disabled" for r in rows))

    def test_node_totals_keep_directions_and_missing_not_zero(self):
        rows = [metric("gpu", u, "nvlink_"+direction, value, "B/s")
                for u, tx, rx in (("a", 10e9, 20e9), ("b", 30e9, 40e9))
                for direction, value in (("tx", tx), ("rx", rx))]
        totals = nvlink_totals(rows, {"a", "b"})
        self.assertEqual([r["value"] for r in totals], [40e9, 60e9])
        self.assertIsNone(nvlink_totals(rows, {"a", "b"}, False)[0]["value"])
        rows[2]["value"] = None
        totals = nvlink_totals(rows, {"a", "b"})
        self.assertIsNone(totals[0]["value"])
        self.assertEqual(totals[1]["value"], 60e9)
        self.assertIn("1/2", totals[0]["source"])
        h = History()
        for at, data in ((1, rows), (2, rows[:2])):
            h.update(dict(monotonic=at, boot_id="boot", metrics=data))
        self.assertTrue(all(s["points"][-1][1] is None for s in h.series("nvlink")))
        self.assertEqual(len(h.series("nvlink", nvlink_mode="gpu")), 4)
        d = Dashboard(["nvlink"])
        self.assertEqual(d.nvlink_mode, "node")
        d.key("b")
        self.assertEqual(d.nvlink_mode, "gpu")

    def test_owned_streams_are_reaped_and_optional_failure_is_isolated(self):
        import os
        import sys
        import tempfile
        import time
        from pathlib import Path
        with tempfile.TemporaryDirectory() as directory:
            exe = Path(directory)/"dcgmi"
            exe.write_text("#!"+sys.executable+'''
import sys, time
if "discovery" in sys.argv:
    print("| 7 | Name: example |")
    print("| | Device UUID: '''+U+''' |")
else:
    fields = sys.argv[sys.argv.index("-e")+1].split(",")
    if "1006" in fields:
        sys.exit(3)
    while True:
        print("GPU 7 "+" ".join("0.5" if f == "1004" else "1000000000" for f in fields), flush=True)
        time.sleep(.1)
''')
            exe.chmod(0o700)
            d = DCGM()
            with patch.dict(os.environ, PATH=directory+os.pathsep+os.environ["PATH"]):
                try:
                    d.start()
                    procs, threads = list(d.jobs), list(d.threads)
                    deadline = time.monotonic()+3
                    while time.monotonic() < deadline:
                        with d.lock:
                            ready = (U, 1012) in d.cache and bool(d.errors)
                        if ready:
                            break
                        time.sleep(.02)
                    self.assertTrue(ready)
                    self.assertIn((U, 1004), d.cache)
                    self.assertEqual(len(procs), 3)
                finally:
                    d.close()
            self.assertTrue(all(p.poll() is not None for p in procs))
            self.assertTrue(all(not t.is_alive() for t in threads))

    def test_nvlink_panel_separates_baseline_and_disabled_collection(self):
        for status, message in (("warmup", "Collecting NVLink baseline"),
                                ("disabled", "try --gpu-advanced")):
            d = Dashboard(["nvlink"])
            rows = [metric("gpu", U, f"nvlink_{direction}", None, "B/s", status=status)
                    for direction in ("rx", "tx")]
            d.update(dict(monotonic=1, boot_id="test", metrics=rows))
            self.assertIn(message, d.frame(120, 30).text())
