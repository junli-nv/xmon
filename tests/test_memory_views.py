import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from xmon.core import Rates
from xmon.dashboard import Dashboard
from xmon.linux import Linux
from test_cpu_display import snapshot


class MemoryViewsTests(unittest.TestCase):
    def test_capacity_activity_swap_and_interval_units(self):
        with tempfile.TemporaryDirectory() as folder:
            proc = Path(folder)
            fields = dict(MemTotal=1048576, MemAvailable=524288, MemFree=262144,
                          Cached=131072, Buffers=32768, Active=65536, Inactive=98304,
                          Dirty=1024, Writeback=512, SwapTotal=262144, SwapFree=131072)
            (proc / "meminfo").write_text("".join(f"{k}: {v} kB\n" for k, v in fields.items()))
            names = ("pswpin", "pswpout", "pgpgin", "pgpgout", "pgfault", "pgmajfault")
            def vm(value):
                (proc / "vmstat").write_text("".join(f"{k} {value}\n" for k in names))
            c = Linux(Rates(), proc=proc, sys=proc / "sys")
            with patch("xmon.linux.os.sysconf", return_value=65536):
                vm(100)
                first, _ = c.collect(1, "boot")
                self.assertTrue(all(r["value"] is None for r in first
                                    if r["group"] == "vm" and r["kind"] == "rate"))
                vm(102)
                rows, _ = c.collect(3, "boot")
                values = {(r["group"], r["name"]): r["value"] for r in rows}
                self.assertEqual(values["memory", "used"], 512 * 1024**2)
                self.assertEqual(values["memory", "free"], 256 * 1024**2)
                self.assertEqual(values["memory", "cached"], 128 * 1024**2)
                self.assertEqual(values["memory", "swap_used"], 128 * 1024**2)
                self.assertEqual(values["vm", "swap_in_bytes_per_s"], 65536)
                self.assertEqual(values["vm", "page_in_bytes_per_s"], 1024)
                self.assertEqual(values["vm", "faults_per_s"], 1)
                d = Dashboard(["memory"])
                d.update(snapshot(rows, 3))
                self.assertEqual({r["label"] for r in d.history.series("memory")},
                                 {"Total", "Used", "Available", "Free", "Cache", "Buffers"})
                d.frame(120, 40)
                d.focus = "memory"
                for title, unit in (("Memory activity", "MiB"), ("Swap capacity", "GiB"),
                                    ("Paging and swap I/O", "MiB/s"), ("Page faults", "events/s")):
                    d.key("s")
                    text = d.frame(120, 40).text()
                    self.assertIn(title, text)
                    self.assertIn(unit, text)
                    self.assertIn(unit, d.summary())
                d.key("s")
                self.assertIn("System memory", d.frame(120, 40).text())
                vm(1)
                reset, _ = c.collect(4, "boot")
                self.assertTrue(all(r["status"] == "reset" and r["value"] is None
                                    for r in reset if r["group"] == "vm" and r["kind"] == "rate"))

    def test_missing_memory_and_vm_fields_remain_missing(self):
        with tempfile.TemporaryDirectory() as folder:
            proc = Path(folder)
            (proc / "meminfo").write_text("MemTotal: 1024 kB\n")
            rows, _ = Linux(Rates(), proc=proc, sys=proc / "sys").collect(1, "boot")
            values = {(r["group"], r["name"]): r["value"] for r in rows}
            for name in ("free", "cached", "active", "swap_used"):
                self.assertIsNone(values["memory", name])
            self.assertIsNone(values["vm", "page_out_bytes_per_s"])
