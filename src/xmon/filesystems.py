"""A bounded owned worker isolates statvfs on unresponsive mounts."""
import json
from pathlib import Path
import re
import subprocess
import sys
import time
from .core import metric, read

WORKER = r'''
import json, os, sys, time
for item in json.load(sys.stdin):
    result = dict(item)
    try:
        s = os.statvfs(item["mount"])
        result["stat"] = [s.f_frsize, s.f_blocks, s.f_bfree, s.f_bavail,
                          s.f_files, s.f_ffree, s.f_favail]
    except OSError as exc:
        result["error"] = str(exc)
    result["observed_monotonic"] = time.monotonic()
    print(json.dumps(result), flush=True)
'''


def mounts(proc):
    result = []
    pseudo = {"proc", "sysfs", "devpts", "cgroup", "cgroup2", "securityfs",
              "debugfs", "tracefs", "configfs", "pstore", "mqueue", "hugetlbfs",
              "fusectl", "binfmt_misc", "rpc_pipefs", "autofs"}
    decode = lambda s: re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), s)
    for line in (read(Path(proc) / "self/mountinfo") or "").splitlines():
        left, sep, right = line.partition(" - ")
        a, b = left.split(), right.split()
        if sep and len(a) >= 6 and len(b) >= 2 and b[0] not in pseudo:
            result.append(dict(id=a[0], device=decode(b[1]), fs_type=b[0],
                               mount=decode(a[4]), read_only="ro" in a[5].split(",")))
    return result


class Filesystems:
    def __init__(self, proc="/proc", timeout=.15, max_age=2):
        self.proc, self.timeout, self.max_age = proc, timeout, max_age
        self.worker = None
        self.metadata = {}

    def close(self):
        if self.worker is not None:
            if self.worker.poll() is None:
                self.worker.kill()
            try:
                self.worker.communicate(timeout=.1)
            except subprocess.TimeoutExpired:
                for pipe in (self.worker.stdin, self.worker.stdout, self.worker.stderr):
                    if pipe and not pipe.closed:
                        pipe.close()
            self.worker = None

    def collect(self, at, boot):
        issues, rows = [], []
        payload = None
        if self.worker is None:
            self.requested = mounts(self.proc)
            self.metadata = {"mounts": self.requested}
            if not self.requested:
                return [metric("collector", "filesystem", "available", 0, "bool", source="statvfs worker")], ["filesystem: mount list unavailable"]
            payload = json.dumps(self.requested)
            self.started = time.monotonic()
            self.worker = subprocess.Popen([sys.executable, "-c", WORKER],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        try:
            output, errors = self.worker.communicate(input=payload, timeout=self.timeout)
        except subprocess.TimeoutExpired:
            if time.monotonic() - self.started < self.max_age:
                return [metric("collector", "filesystem", "available", 0, "bool", source="statvfs worker",
                               status="pending")], ["filesystem: query pending; other collectors continue"]
            self.worker.kill()
            try:
                output, errors = self.worker.communicate(timeout=.05)
            except subprocess.TimeoutExpired:
                return [metric("collector", "filesystem", "available", 0, "bool", source="statvfs worker",
                               status="timeout")], ["filesystem: worker still blocked; no new worker started"]
            issues.append("filesystem: timeout; only completed mounts are present")
        self.worker = None
        if errors:
            issues.append("filesystem: worker reported an error")
        completed = set()
        for line in output.splitlines():
            try:
                item = json.loads(line)
            except ValueError:
                issues.append("filesystem: incomplete worker result")
                continue
            entity = item["id"] + ":" + item["mount"]
            completed.add(item["id"])
            info = {key: item[key] for key in ("device", "fs_type", "mount", "read_only")}
            if "error" in item:
                issues.append("filesystem " + item["mount"] + ": " + item["error"])
                rows.append(metric("filesystem", entity, "total", None, "B", source="statvfs"))
                continue
            size, blocks, free, available, files, ffree, favail = item["stat"]
            used = (blocks-free)*size
            denominator = used + available*size
            values = (
                ("total", blocks*size, "B"), ("used", used, "B"),
                ("free", free*size, "B"), ("available", available*size, "B"),
                ("reserved", (free-available)*size, "B"),
                ("used_pct", used/denominator*100 if denominator else None, "%"),
                ("inodes_total", files, "inodes"), ("inodes_used", files-ffree, "inodes"),
                ("inodes_free", ffree, "inodes"), ("inodes_available", favail, "inodes"),
                ("inodes_used_pct", (files-ffree)/files*100 if files else None, "%"),
                ("read_only", int(item["read_only"]), "bool"),
            )
            for name, value, unit in values:
                row = metric("filesystem", entity, name, value, unit, source="statvfs")
                row.update(info)
                row["observed_monotonic"] = item["observed_monotonic"]
                if time.monotonic() - item["observed_monotonic"] > self.max_age:
                    row["status"] = "stale"
                rows.append(row)
        missing = [m["mount"] for m in self.requested if m["id"] not in completed]
        if missing:
            issues.append("filesystem: no result for " + ", ".join(missing))
        available = any(r["group"] == "filesystem" and r["value"] is not None for r in rows)
        rows.append(metric("collector", "filesystem", "available", int(available), "bool", source="statvfs worker"))
        return rows, issues
