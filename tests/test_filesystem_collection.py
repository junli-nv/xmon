import json
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch
from xmon.filesystems import Filesystems, mounts


class FilesystemTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.proc = Path(self.temp.name) / "proc"
        (self.proc / "self").mkdir(parents=True)
        self.mount = Path(self.temp.name) / "with space"
        self.mount.mkdir()
        encoded = str(self.mount).replace(" ", "\\040")
        (self.proc / "self/mountinfo").write_text(
            f"10 1 8:0 / {encoded} rw - ext4 /dev/SYNTHETIC rw\n"
            "11 1 0:1 / /proc rw - proc proc rw\n")

    def test_mount_identity_and_statvfs_capacity_inode_math(self):
        self.assertEqual(mounts(self.proc)[0]["mount"], str(self.mount))
        self.assertEqual(len(mounts(self.proc)), 1)
        worker = """import json,sys,time
for item in json.load(sys.stdin):
 item["stat"]=[4096,1000,200,100,1000,100,90]
 item["observed_monotonic"]=time.monotonic()
 print(json.dumps(item),flush=True)
"""
        c = Filesystems(self.proc, timeout=1)
        self.addCleanup(c.close)
        with patch("xmon.filesystems.WORKER", worker):
            rows, issues = c.collect(1, "boot")
        self.assertFalse(issues, issues)
        values = {r["name"]: r["value"] for r in rows if r["group"] == "filesystem"}
        self.assertEqual(values["total"], 4096000)
        self.assertEqual(values["used"], 3276800)
        self.assertEqual(values["available"], 409600)
        self.assertEqual(values["reserved"], 409600)
        self.assertAlmostEqual(values["used_pct"], 800/900*100)
        self.assertEqual(values["inodes_used_pct"], 90)
        self.assertTrue(all("observed_monotonic" in r for r in rows if r["group"] == "filesystem"))

    def test_blocking_query_has_one_worker_and_bounded_cleanup(self):
        c = Filesystems(self.proc, timeout=.01, max_age=10)
        self.addCleanup(c.close)
        original = subprocess.Popen
        with patch("xmon.filesystems.WORKER", "import time; time.sleep(5)"), \
             patch("xmon.filesystems.subprocess.Popen", wraps=original) as start:
            before = time.monotonic()
            rows, issues = c.collect(1, "boot")
            worker = c.worker
            c.collect(2, "boot")
            self.assertEqual(start.call_count, 1)
            self.assertEqual(rows[0]["status"], "pending")
            self.assertLess(time.monotonic()-before, 1)
            c.close()
            self.assertIsNotNone(worker.poll())
