"""Read selected cgroups without scanning the full hierarchy."""
from pathlib import Path
from .core import read


def pairs(path):
    result = {}
    for line in (read(path) or "").splitlines():
        fields = line.split()
        if len(fields) == 2:
            result[fields[0]] = int(fields[1])
    return result


class CgroupMetrics:
    def _cgroup(self):
        root = (self.sys / "fs/cgroup").resolve()
        membership = (read(self.proc / "self/cgroup") or "").splitlines()
        own = next((line[3:] for line in membership if line.startswith("0::")), None)
        if own is None:
            self._cgroup_v1(root, membership)
            return
        paths = self.cgroup_paths or (str(root / own.lstrip("/")),)
        for raw in paths:
            candidate = Path(raw)
            path = (candidate if candidate.is_absolute() else root / candidate).resolve()
            if not path.is_relative_to(root):
                self.issues.append("cgroup: path outside cgroup mount")
                continue
            if not path.is_dir():
                self.issues.append("cgroup: path unavailable: " + str(path))
                continue
            identity = (self.boot, str(path), path.stat().st_ino)
            entity = str(path)
            for file, name, unit in (
                    ("memory.current", "memory_current", "B"), ("memory.max", "memory_limit", "B"),
                    ("memory.swap.current", "swap_current", "B"), ("memory.swap.max", "swap_limit", "B"),
                    ("memory.peak", "memory_peak", "B"),
                    ("pids.current", "pids_current", "tasks"), ("pids.max", "pids_limit", "tasks")):
                text = read(path / file)
                self.add("cgroup", entity, name, int(text) if text not in (None, "max") else None,
                         unit, status="unlimited" if text == "max" else None, source=str(path / file))
            quota = (read(path / "cpu.max") or "").split()
            if len(quota) == 2:
                limit = None if quota[0] == "max" else int(quota[0])
                self.add("cgroup", entity, "cpu_quota_us", limit, "us",
                         status="unlimited" if limit is None else "ok")
                self.add("cgroup", entity, "cpu_period_us", int(quota[1]), "us")
                self.add("cgroup", entity, "cpu_quota_cores",
                         limit/int(quota[1]) if limit is not None else None, "cores",
                         status="unlimited" if limit is None else "ok",
                         source="local cpu.max; ancestors may be stricter")
            self._cgroup_v2_stats(path, entity, identity)
            self.metadata.setdefault("cgroups", {})[entity] = dict(
                version=2, cpuset=read(path / "cpuset.cpus.effective"))

    def _cgroup_v2_stats(self, path, entity, identity):
        for key, value in pairs(path / "cpu.stat").items():
            unit = "us" if key.endswith("usec") else "events"
            row = self.count("cgroup", entity, "cpu_" + key, value, unit, identity)
            if key == "usage_usec":
                self.add("cgroup", entity, "cpu_util_pct",
                         row["value"]/10000 if row["value"] is not None else None,
                         "%", status=row["status"], source="100% = one logical CPU")
        for file in ("memory.events", "pids.events"):
            for key, value in pairs(path / file).items():
                self.count("cgroup", entity, file.split(".")[0] + "_event_" + key,
                           value, "events", identity)
        for key, value in pairs(path / "memory.stat").items():
            if key in ("anon", "file", "kernel", "slab", "sock", "shmem", "file_dirty", "file_writeback"):
                self.add("cgroup", entity, "memory_" + key, value, "B")
            elif key in ("pgfault", "pgmajfault"):
                self.count("cgroup", entity, key, value, "events", identity)
        for line in (read(path / "io.stat") or "").splitlines():
            fields = line.split()
            for item in fields[1:]:
                key, value = item.split("=", 1)
                self.count("cgroup_io", entity + "|" + fields[0], key, int(value),
                           "B" if key.endswith("bytes") else "operations", identity)

    def _cgroup_v1(self, root, membership):
        if self.cgroup_paths:
            self.issues.append("cgroup: explicit paths require cgroup v2; v1 uses own membership")
            return
        mounts = list(root.iterdir()) if root.is_dir() else []
        seen = set()
        for line in membership:
            fields = line.split(":", 2)
            if len(fields) != 3:
                continue
            controllers = set(fields[1].split(","))
            for mount in mounts:
                if not controllers.intersection(mount.name.split(",")):
                    continue
                path = (mount / fields[2].lstrip("/")).resolve()
                if not path.is_relative_to(mount.resolve()) or not path.is_dir():
                    continue
                if str(path) in seen:
                    continue
                seen.add(str(path))
                identity = (self.boot, str(path), path.stat().st_ino)
                entity = str(path)
                for file, name, unit in (
                        ("memory.usage_in_bytes", "memory_current", "B"),
                        ("memory.limit_in_bytes", "memory_limit", "B"),
                        ("memory.memsw.usage_in_bytes", "memory_memsw", "B"),
                        ("pids.current", "pids_current", "tasks"),
                        ("pids.max", "pids_limit", "tasks"),
                        ("cpu.cfs_quota_us", "cpu_quota_us", "us"),
                        ("cpu.cfs_period_us", "cpu_period_us", "us")):
                    text = read(path / file)
                    if text is None:
                        continue
                    unlimited = text in ("max", "-1")
                    self.add("cgroup", entity, name, None if unlimited else int(text), unit,
                             status="unlimited" if unlimited else "ok", source=str(path / file))
                for file, name, unit in (
                        ("cpuacct.usage", "cpu_usage_ns", "ns"),
                        ("memory.failcnt", "memory_failcnt", "events")):
                    text = read(path / file)
                    if text is not None:
                        self.count("cgroup", entity, name, int(text), unit, identity)
                for key, value in pairs(path / "cpu.stat").items():
                    self.count("cgroup", entity, "cpu_" + key, value,
                               "ns" if key == "throttled_time" else "events", identity)
                self.metadata.setdefault("cgroups", {})[entity] = dict(version=1, controllers=sorted(controllers))
