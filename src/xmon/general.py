"""Optional Linux telemetry, independent of visible panels."""
import math
import os
from pathlib import Path
from .core import counter, metric, read
from .io_metrics import IOMetrics
from .resources import ResourceMetrics
from .cgroups import CgroupMetrics


class General(IOMetrics, ResourceMetrics, CgroupMetrics):
    def __init__(self, rates, groups, proc="/proc", sys="/sys", cgroup_paths=()):
        self.rates, self.groups = rates, set(groups)
        self.proc, self.sys = Path(proc), Path(sys)
        self.cgroup_paths = tuple(cgroup_paths)
        self.metadata = {}

    def add(self, group, entity, name, value, unit, **kwargs):
        kwargs.setdefault("source", self.source)
        row = metric(group, entity, name, value, unit, **kwargs)
        self.rows.append(row)
        return row

    def count(self, group, entity, name, value, unit, identity=None):
        counter(self.rows, self.rates, group, entity, name, value, self.at,
                self.boot if identity is None else identity, unit=unit, source=self.source)
        return self.rows[-1]

    def collect(self, at, boot):
        self.at, self.boot, self.rows, self.issues = at, boot, [], []
        self.metadata = {}
        for name in sorted(self.groups):
            method = getattr(self, "_" + name, None)
            if method is None:
                continue
            start = len(self.rows)
            self.source = "Linux " + name
            try:
                method()
            except (OSError, ValueError, IndexError, KeyError) as exc:
                self.issues.append(name + ": " + str(exc))
            available = len(self.rows) > start
            self.add("collector", name, "available", int(available), "bool",
                     source="source availability, not a measurement")
            if not available:
                self.issues.append(name + ": source unavailable or not supported")
        return self.rows, self.issues

    def _cpu(self):
        text = read(self.proc / "stat")
        if text is None:
            return
        for line in text.splitlines():
            fields = line.split()
            if not fields or not (fields[0] == "cpu" or
                                  fields[0].startswith("cpu") and fields[0][3:].isdigit()):
                continue
            values = [int(v) for v in fields[1:9]]
            if len(values) != 8:
                continue
            entity = "total" if fields[0] == "cpu" else fields[0]
            names = ("user", "nice", "system", "idle", "wait", "irq", "softirq", "steal")
            rates = [self.count("cpu", entity, name + "_ticks", value, "ticks")
                     for name, value in zip(names, values)]
            total = math.fsum(r["value"] for r in rates) if all(r["status"] == "ok" for r in rates) else 0
            for name, row in zip(names, rates):
                if name == "wait":
                    continue
                state = next((r["status"] for r in rates if r["status"] != "ok"), "unavailable")
                self.add("cpu", entity, name + "_pct",
                         row["value"] / total * 100 if total else None, "%",
                         status="ok" if total else state,
                         source="/proc/stat; guest is not counted twice")
        self.add("cpu", "total", "clock_ticks_per_second", os.sysconf("SC_CLK_TCK"), "Hz")

    def _system(self):
        fields = (read(self.proc / "loadavg") or "").split()
        if len(fields) >= 4:
            for name, value in zip(("load1", "load5", "load15"), fields):
                self.add("system", "host", name, float(value), "tasks")
            running, tasks = map(int, fields[3].split("/"))
            self.add("system", "host", "runnable", running, "tasks")
            self.add("system", "host", "tasks", tasks, "tasks")
        for line in (read(self.proc / "stat") or "").splitlines():
            parts = line.split()
            if parts and parts[0] in ("ctxt", "intr", "processes"):
                self.count("system", "host", parts[0], int(parts[1]), "events")
            elif parts and parts[0] in ("procs_running", "procs_blocked", "btime"):
                self.add("system", "host", parts[0], int(parts[1]),
                         "s" if parts[0] == "btime" else "tasks")
        uptime = (read(self.proc / "uptime") or "").split()
        if uptime:
            self.add("system", "host", "uptime", float(uptime[0]), "s")
        self.metadata["host"] = dict(zip(
            ("system", "node", "release", "version", "machine"), os.uname()))

    def _memory(self):
        for line in (read(self.proc / "meminfo") or "").splitlines():
            fields = line.replace(":", "").split()
            if fields and ("Huge" in fields[0] or fields[0] in (
                    "Unevictable", "Mlocked", "PageTables", "KernelStack")):
                value = int(fields[1])
                unit = "B" if len(fields) > 2 and fields[2] == "kB" else "pages"
                self.add("memory", "RAM", fields[0], value * 1024 if unit == "B" else value, unit)
