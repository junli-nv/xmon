"""Opt-in DCGM profiling streams; never starts an engine or workload."""
import math
import os
import re
import subprocess
import threading
import time
from .core import metric

FIELDS = {
    1004: ("tensor_active", "%", 100),
    1011: ("nvlink_tx", "B/s", 1),
    1012: ("nvlink_rx", "B/s", 1),
    1006: ("fp64_active", "%", 100),
    1007: ("fp32_active", "%", 100),
    1013: ("tensor_imma_active", "%", 100),
    1014: ("tensor_hmma_active", "%", 100),
}


def identities(text):
    result, current = {}, None
    for line in text.splitlines():
        found = re.match(r"\|\s*(\d+)\s*\|\s*Name:", line)
        if found:
            current = int(found[1])
        uuid = re.search(r"Device UUID:\s*(GPU-[0-9a-fA-F-]{36})(?:\s|\|)", line)
        if uuid and current is not None:
            result[current] = uuid[1]
            current = None
    if len(set(result.values())) != len(result):
        raise ValueError("duplicate DCGM GPU UUID")
    return result


class DCGM:
    def __init__(self):
        self.mapping, self.cache, self.errors = {}, {}, {}
        self.jobs, self.threads = [], []
        self.lock = threading.Lock()
        self.attempted = False

    def start(self):
        if self.attempted:
            return
        self.attempted = True
        try:
            query = subprocess.run(["dcgmi", "discovery", "-l"], text=True,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=4,
                env=dict(os.environ, LC_ALL="C"))
            if query.returncode:
                raise RuntimeError("discovery failed")
            self.mapping = identities(query.stdout)
            if not self.mapping:
                raise RuntimeError("no unambiguous GPU UUID mapping")
            for fields in ((1004,), (1011, 1012), (1006, 1007, 1013, 1014)):
                proc = subprocess.Popen(
                    ["dcgmi", "dmon", "-e", ",".join(map(str, fields)), "-d", "1000"],
                    text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    env=dict(os.environ, LC_ALL="C"), bufsize=1)
                self.jobs.append(proc)
                thread = threading.Thread(target=self.reader, args=(proc, fields), daemon=True)
                self.threads.append(thread)
                thread.start()
        except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as exc:
            self.errors["startup"] = str(exc)

    def feed(self, line, fields, at):
        parts = line.split()
        if len(parts) != len(fields)+2 or parts[0] != "GPU" or not parts[1].isdigit():
            return
        uuid = self.mapping.get(int(parts[1]))
        if not uuid:
            return
        with self.lock:
            for field, raw in zip(fields, parts[2:]):
                try:
                    value = float(raw)
                    if not math.isfinite(value) or value < 0:
                        value = None
                    if value is not None and FIELDS[field][2] == 100 and value > 1:
                        value = None
                except ValueError:
                    value = None
                self.cache[uuid, field] = (at, value)

    def reader(self, proc, fields):
        try:
            for line in proc.stdout:
                self.feed(line, fields, time.monotonic())
            code = proc.wait()
            with self.lock:
                self.errors[str(fields)] = f"stream exited ({code}); check DCGM support/permissions"
        finally:
            proc.stdout.close()

    def collect_for(self, rows, at, enabled):
        devices = {r["entity"]: r["source"] for r in rows if r["group"] == "gpu"}
        native = {(r["entity"], r["name"]) for r in rows
                  if r["group"] == "gpu" and r["name"] in ("nvlink_rx", "nvlink_tx")}
        if enabled and devices:
            self.start()
        result, missing = [], False
        with self.lock:
            cache, errors = dict(self.cache), list(self.errors.values())
        for uuid, source in devices.items():
            for field, (name, unit, scale) in FIELDS.items():
                if (uuid, name) in native:
                    continue
                stamp, value = cache.get((uuid, field), (0, None))
                status = "disabled"
                if enabled:
                    status = "unavailable"
                    if stamp and 0 <= at-stamp <= 3:
                        status = "ok" if value is not None else "unavailable"
                    else:
                        value = None
                    missing |= value is None
                else:
                    value = None
                result.append(metric("gpu", uuid, name,
                    value*scale if value is not None else None, unit,
                    status=status, source=source+"; DCGM field "+str(field)))
        issues = ["DCGM: "+e for e in errors] if enabled else []
        if enabled and missing:
            issues.append("DCGM: partial/unavailable advanced data (startup, unsupported, permission or stale)")
        return result, issues

    def close(self):
        for proc in self.jobs:
            if proc.poll() is None:
                proc.terminate()
        for proc in self.jobs:
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=2)
        for thread in self.threads:
            thread.join(timeout=1)
        self.jobs.clear()
        self.threads.clear()


def nvlink_totals(rows, expected, inventory_complete=True):
    result = []
    for direction in ("tx", "rx"):
        devices = {r["entity"]: r for r in rows
                   if r["group"] == "gpu" and r["name"] == "nvlink_"+direction}
        valid = [devices[uuid]["value"] for uuid in expected
                 if uuid in devices and devices[uuid]["value"] is not None]
        complete = inventory_complete and bool(expected) and len(valid) == len(expected)
        status = "ok" if complete else "incomplete"
        if inventory_complete and expected and not valid and expected <= devices.keys():
            states = {devices[uuid]["status"] for uuid in expected}
            if states == {"warmup"}:
                status = "warmup"
            elif states == {"disabled"}:
                status = "disabled"
        result.append(metric("gpu-node", "node", "nvlink_"+direction,
            sum(valid) if complete else None, "B/s",
            status=status,
            source=f"Node {len(valid)}/{len(expected) if inventory_complete else '?'} GPUs"))
    return result
