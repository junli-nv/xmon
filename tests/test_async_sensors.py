import subprocess
import time
import unittest
from unittest.mock import patch
from xmon.async_sensors import AsyncSensors


class AsyncSensorTests(unittest.TestCase):
    def test_slow_source_does_not_block_and_cache_keeps_observation_time(self):
        worker = """import json,time
time.sleep(.2)
print(json.dumps(dict(rows=[dict(group="sensor",entity="test",name="temperature",
 value=42,unit="C",status="ok",kind="gauge",source="SYNTHETIC")],
 issues=[],metadata={},observed=time.monotonic(),seconds=.2)))
"""
        c = AsyncSensors(refresh=60)
        self.addCleanup(c.close)
        with patch("xmon.async_sensors.WORKER", worker):
            started = time.monotonic()
            rows, _ = c.collect(1, "boot")
            self.assertLess(time.monotonic()-started, .15)
            self.assertEqual(rows[-1]["status"], "pending")
            deadline = time.monotonic() + 2
            while c.data is None and time.monotonic() < deadline:
                time.sleep(.03)
                rows, _ = c.collect(2, "boot")
        self.assertIsNotNone(c.data)
        self.assertEqual(rows[0]["value"], 42)
        observed = rows[0]["observed_monotonic"]
        rows, _ = c.collect(3, "boot")
        self.assertEqual(rows[0]["status"], "cached")
        self.assertEqual(rows[0]["observed_monotonic"], observed)
        c.data["observed"] = time.monotonic() - 181
        rows, _ = c.collect(4, "boot")
        self.assertEqual(rows[0]["status"], "stale")

    def test_pending_source_never_starts_overlapping_workers(self):
        c = AsyncSensors(refresh=60)
        self.addCleanup(c.close)
        original = subprocess.Popen
        with patch("xmon.async_sensors.WORKER", "import time; time.sleep(5)"), \
             patch("xmon.async_sensors.subprocess.Popen", wraps=original) as start:
            c.collect(1, "boot")
            worker = c.worker
            c.collect(2, "boot")
            self.assertEqual(start.call_count, 1)
            c.close()
            self.assertIsNotNone(worker.poll())
