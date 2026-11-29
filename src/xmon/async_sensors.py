"""Slow hwmon/BMC reads run outside the sampling path."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from .core import metric

WORKER = '''
import json, sys, time
from xmon.core import Rates
from xmon.general import General
c = General(Rates(), ["sensors"], proc=sys.argv[1], sys=sys.argv[2])
started = time.monotonic()
rows, issues = c.collect(started, None)
print(json.dumps(dict(rows=rows, issues=issues, metadata=c.metadata,
                     observed=time.monotonic(), seconds=time.monotonic()-started)))
'''


class AsyncSensors:
    def __init__(self, proc="/proc", sys="/sys", refresh=5, timeout=.01):
        self.proc, self.sys = proc, sys
        self.refresh, self.timeout = refresh, timeout
        self.worker, self.data = None, None
        self.next_start = 0
        self.metadata = {}

    def close(self):
        if self.worker is not None:
            if self.worker.poll() is None:
                self.worker.kill()
            try:
                self.worker.communicate(timeout=.1)
            except subprocess.TimeoutExpired:
                for pipe in (self.worker.stdout, self.worker.stderr):
                    if pipe and not pipe.closed:
                        pipe.close()
            self.worker = None

    def collect(self, at, boot):
        now, issues, fresh = time.monotonic(), [], False
        if self.worker is None and now >= self.next_start:
            env = dict(os.environ)
            source = str(Path(__file__).resolve().parents[1])
            env["PYTHONPATH"] = source + os.pathsep + env.get("PYTHONPATH", "")
            self.worker = subprocess.Popen([sys.executable, "-c", WORKER, str(self.proc), str(self.sys)],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
            self.started = now
            self.next_start = now + self.refresh
        if self.worker is not None:
            try:
                output, errors = self.worker.communicate(timeout=self.timeout)
            except subprocess.TimeoutExpired:
                if now - self.started > max(15, self.refresh*3):
                    self.worker.kill()
                    issues.append("sensors: worker timed out; no overlapping worker started")
            else:
                status = self.worker.returncode
                self.worker = None
                if status == 0:
                    try:
                        self.data = json.loads(output)
                        fresh = True
                    except ValueError:
                        issues.append("sensors: invalid worker result")
                else:
                    issues.append("sensors: source worker failed")
        rows = []
        if self.data is not None:
            observed = self.data["observed"]
            for original in self.data["rows"]:
                if original["group"] == "collector":
                    continue
                row = dict(original, observed_monotonic=observed)
                if row["value"] is not None:
                    row["status"] = "stale" if now-observed > self.refresh*2 else "ok" if fresh else "cached"
                rows.append(row)
            issues.extend(self.data["issues"])
            self.metadata = dict(self.data["metadata"], sensor_observed_monotonic=observed,
                                 sensor_source_seconds=self.data["seconds"], sensor_refresh_seconds=self.refresh)
        else:
            issues.append("sensors: initial observation pending")
        rows.append(metric("collector", "sensors", "available", int(bool(rows)), "bool", source="hwmon worker",
                           status="ok" if rows else "unavailable" if self.data is not None else "pending"))
        return rows, issues
