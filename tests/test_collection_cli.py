from contextlib import redirect_stdout, redirect_stderr
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from xmon import cli, export
from xmon.core import Rates
from xmon.linux import Linux
from xmon.recording import samples
from xmon.selection import BASE, collection_list


class CollectionCLITests(unittest.TestCase):
    def test_profiles_and_invalid_options_fail_before_collection(self):
        self.assertNotIn("gpu", collection_list("all,-gpu,-rdma"))
        self.assertEqual(set(collection_list("default,system")), set(BASE) | {"system"})
        for argv in (["--headless"], ["--collect", "unknown"],
                     ["--collect", "system", "--pid", "1"],
                     ["--collect", "processes", "--pid", "0"],
                     ["--collect", "system", "--nvlink-details"]):
            with self.subTest(argv=argv), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                cli.main(argv)
        with patch("xmon.sampler.Sampler", side_effect=AssertionError("hardware")), \
             redirect_stdout(io.StringIO()) as output:
            self.assertEqual(cli.main(["--list-collectors"]), 0)
        self.assertIn("filesystem", output.getvalue())

    def test_live_gpu_collection_enables_dcgm_unless_disabled(self):
        for options, enabled in (([], True), (["--no-gpu-advanced"], False)):
            with self.subTest(options=options), \
                 patch("xmon.sampler.GPU") as gpu, patch("xmon.sampler.DCGM") as dcgm, \
                 redirect_stdout(io.StringIO()):
                gpu.return_value.collect.return_value = [], []
                gpu.return_value.metadata = {}
                dcgm.return_value.collect_for.return_value = [], []
                self.assertEqual(cli.main(["--collect", "gpu", "--plain", "--count", "1", *options]), 0)
                dcgm.return_value.collect_for.assert_called_once()
                self.assertIs(dcgm.return_value.collect_for.call_args.args[2], enabled)

    def test_linux_reads_only_selected_category(self):
        def read_only_stat(path):
            self.assertEqual(Path(path).name, "stat")
            return "cpu0 1 0 1 1 0 0 0 0"
        with patch("xmon.linux.read", side_effect=read_only_stat):
            rows, _ = Linux(Rates(), groups={"cpu"}).collect(1, "boot")
        self.assertTrue(all(r["group"] == "cpu" for r in rows))

    def test_hidden_processes_record_and_export_without_gpu_or_display(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            capture = root / "capture.jsonl.gz"
            with patch("xmon.sampler.GPU", side_effect=AssertionError("GPU")), \
                 patch("xmon.sampler.RDMA", side_effect=AssertionError("RDMA")), \
                 patch("xmon.sampler.DCGM", side_effect=AssertionError("DCGM")), \
                 patch("xmon.sampler.discover", side_effect=AssertionError("topology")), \
                 patch("xmon.cli.Display", side_effect=AssertionError("display")), \
                 redirect_stdout(io.StringIO()) as stdout:
                status = cli.main(["--headless", "--collect", "system,processes",
                    "--pid", str(os.getpid()), "--count", "2", "--interval", ".01",
                    "--save", str(capture)])
            self.assertEqual(status, 0)
            self.assertEqual(stdout.getvalue(), "")
            records = list(samples(capture))
            self.assertEqual(len(records), 2)
            for record in records:
                keys = [(r["group"], r["entity"], r["name"]) for r in record["metrics"]]
                self.assertEqual(len(keys), len(set(keys)))
                self.assertEqual(len(record["processes"]), 1)
                self.assertEqual(record["processes"][0]["pid"], os.getpid())
                self.assertTrue(any(r["group"] == "process" for r in record["metrics"]))
                self.assertFalse(any(r["group"] == "gpu" for r in record["metrics"]))
            export.html(capture, root / "report.html")
            export.nmon(capture, root / "report.json")
            data = json.loads((root / "report.json").read_text())
            self.assertEqual(len(data["data"]), 2)
            self.assertTrue(any(t["name"].startswith("process /") for t in data["types"]))

    def test_sigterm_finishes_gzip_recording(self):
        import signal
        import subprocess
        import sys
        import time
        with tempfile.TemporaryDirectory() as folder:
            capture = Path(folder) / "signal.jsonl.gz"
            process = subprocess.Popen([sys.executable, "./xmon", "--headless",
                "--collect", "system", "--interval", ".05", "--save", str(capture)],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            try:
                deadline = time.monotonic() + 3
                while not capture.exists() and time.monotonic() < deadline:
                    time.sleep(.02)
                self.assertTrue(capture.exists())
                time.sleep(.15)
                process.send_signal(signal.SIGTERM)
                stdout, stderr = process.communicate(timeout=3)
                self.assertEqual(process.returncode, 0, stderr)
                self.assertEqual(stdout, "")
                self.assertGreater(len(list(samples(capture))), 0)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.communicate()

    def test_process_detail_rates_missing_io_and_pid_reuse(self):
        from xmon.processes import Processes, process_metrics
        with tempfile.TemporaryDirectory() as folder:
            proc = Path(folder)
            (proc / "42").mkdir()
            (proc / "99").mkdir()
            (proc / "meminfo").write_text("MemTotal: 1024 kB\n")
            def put(start, ticks, count):
                fields = ["0"] * 40
                for index, value in ((0, "R"), (1, "1"), (11, str(ticks)),
                                     (15, "20"), (16, "0"), (17, "4"),
                                     (19, str(start)), (20, "2097152"), (21, "64")):
                    fields[index] = value
                (proc / "42/stat").write_text("42 (synthetic worker) " + " ".join(fields))
                (proc / "42/status").write_text("VmSwap: 16 kB\n")
                (proc / "42/io").write_text(f"read_bytes: {count}\nwrite_bytes: 0\n")
            c = Processes(proc=proc, hz=100, page_size=4096, details=True, pids=[42])
            put(10, 100, 1024)
            self.assertIsNone(c.collect(1)[0]["read_bytes_per_s"])
            put(10, 200, 3072)
            row = c.collect(3)[0]
            self.assertEqual(row["cpu_pct"], 50)
            self.assertEqual(row["memory_pct"], 25)
            self.assertEqual(row["read_bytes_per_s"], 1024)
            self.assertEqual(row["swap_bytes"], 16384)
            self.assertEqual(row["threads"], 4)
            self.assertTrue(any(r["name"] == "read_bytes_per_s" for r in process_metrics([row])))
            put(11, 1, 1)
            reused = c.collect(5)[0]
            self.assertIsNone(reused["cpu_pct"])
            self.assertIsNone(reused["read_bytes_per_s"])
            (proc / "42/io").unlink()
            self.assertIsNone(c.collect(7)[0]["read_bytes"])
