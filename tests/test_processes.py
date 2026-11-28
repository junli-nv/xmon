from pathlib import Path
import tempfile
import unittest
from xmon.canvas import Canvas
from xmon.processes import Processes, process_panel


class ProcessTests(unittest.TestCase):
    def test_interval_cpu_pid_reuse_and_rss_units(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            pid = root / "123"
            pid.mkdir()
            def put(ticks, start=10):
                fields = ["0"]*22
                fields[0], fields[11], fields[12] = "R", str(ticks), "0"
                fields[19], fields[21] = str(start), "256"
                (pid / "stat").write_text("123 (example worker) " + " ".join(fields))
            collector = Processes(root, hz=100, page_size=4096)
            put(100)
            self.assertIsNone(collector.collect(1)[0]["cpu_pct"])
            put(300)
            row = collector.collect(3)[0]
            self.assertEqual(row["cpu_pct"], 100)
            self.assertEqual(row["rss_bytes"], 1024**2)
            self.assertEqual(row["name"], "example worker")
            put(500, start=20)
            self.assertIsNone(collector.collect(4)[0]["cpu_pct"])
            collector.reset()
            self.assertIsNone(collector.collect(5)[0]["cpu_pct"])

    def test_memory_sort_and_missing_recorded_processes(self):
        canvas = Canvas(100, 15)
        sample = {"processes": [
            dict(pid=1, user="example", name="cpu-worker", cpu_pct=90, rss_bytes=100),
            dict(pid=2, user="example", name="memory-worker", cpu_pct=10, rss_bytes=10000)]}
        process_panel(canvas, (0, 0, 100, 15), sample, sort="memory")
        text = canvas.text()
        self.assertLess(text.index("memory-worker"), text.index("cpu-worker"))
        canvas = Canvas(100, 15)
        process_panel(canvas, (0, 0, 100, 15), {})
        self.assertIn("Not collected", canvas.text())
