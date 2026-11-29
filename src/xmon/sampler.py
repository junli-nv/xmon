"""Local selected collection with shared snapshots and explicit coverage."""
from datetime import datetime, timezone
import socket
import sys
import time
from .core import Rates, read
from .gpu import GPU
from .dcgm import DCGM, nvlink_totals
from .linux import Linux
from .rdma import RDMA
from .topology import discover
from .processes import Processes, process_metrics
from .general import General
from .filesystems import Filesystems
from .async_sensors import AsyncSensors
from .selection import BASE, COLLECTIONS


class Sampler:
    def __init__(self, debug=False, collect=None, cgroup_paths=(), process_ids=()):
        self.rates, self.sequence, self.debug = Rates(), 0, debug
        self.explicit = collect is not None
        self.selected = set(BASE if collect is None else collect)
        if not self.selected or self.selected - set(COLLECTIONS):
            raise ValueError("invalid collection selection")
        self.processes = Processes(details="processes" in self.selected, pids=process_ids)
        self.process_ids = sorted(process_ids)
        self.processes_enabled = False
        self.gpu_advanced = False
        self.gpu_ids = set()
        self.gpu = None
        self.dcgm = None
        self.firmware = {}
        self.collectors = []
        basic = self.selected & {"cpu", "memory", "disk", "network"}
        if basic:
            self.collectors.append(Linux(self.rates, groups=basic))
        if "gpu" in self.selected:
            self.gpu = GPU(rates=self.rates)
            self.dcgm = DCGM()
            self.collectors.append(self.gpu)
        if "rdma" in self.selected:
            self.firmware = discover(probe=True)["firmware"]
            self.collectors.append(RDMA(self.rates))
        if self.explicit:
            self.collectors.append(General(self.rates, self.selected - {"sensors"}, cgroup_paths=cgroup_paths))
        if "sensors" in self.selected:
            self.collectors.append(AsyncSensors())
        if "filesystem" in self.selected:
            self.collectors.append(Filesystems())

    def close(self):
        if self.dcgm is not None:
            self.dcgm.close()
        for collector in self.collectors:
            if hasattr(collector, "close"):
                collector.close()

    def sample(self):
        started = time.monotonic()
        boot = read("/proc/sys/kernel/random/boot_id")
        rows, issues, metadata = [], [], {}
        timings = {}
        self.rates.seen = set()
        for collector in self.collectors:
            name, tick = type(collector).__name__, time.monotonic()
            try:
                values, errors = collector.collect(tick, boot)
                rows.extend(values)
                issues.extend(errors)
                metadata.update(getattr(collector, "metadata", {}))
            except (OSError, ValueError, RuntimeError) as exc:
                issues.append(name + ": " + str(exc))
            timings[name] = time.monotonic()-tick
            if self.debug:
                print(f"[xmon:{name}] seconds={time.monotonic()-tick:.4f}", file=sys.stderr, flush=True)
        if self.gpu is not None:
            extra, errors = self.dcgm.collect_for(rows, time.monotonic(), self.gpu_advanced)
            rows.extend(extra)
            self.gpu_ids.update(r["entity"] for r in rows if r["group"] == "gpu")
            rows.extend(nvlink_totals(rows, self.gpu_ids, self.gpu.inventory_complete))
            issues.extend(errors)
        self.rates.retain(self.rates.seen)
        self.sequence += 1
        processes = None
        wanted = "processes" in self.selected if self.explicit else self.processes_enabled
        if wanted:
            try:
                process_started = time.monotonic()
                processes = self.processes.collect(process_started)
                timings["Processes"] = time.monotonic()-process_started
                missing = set(self.process_ids) - {row["pid"] for row in processes}
                if missing:
                    issues.append("Processes: selected PIDs unavailable: " + ",".join(map(str, sorted(missing))))
                if self.explicit:
                    rows.extend(process_metrics(processes))
            except (OSError, ValueError, IndexError) as exc:
                issues.append("Processes: " + str(exc))
            if self.explicit:
                from .core import metric
                rows.append(metric("collector", "processes", "available",
                                   int(processes is not None), "bool", source="procfs process list"))
        else:
            self.processes.reset()
        topology = dict(discover(), firmware=self.firmware) if "rdma" in self.selected else dict(
            devices=[], physical_ports=[], firmware={})
        metadata["collector_seconds"] = timings
        return dict(type="sample", schema="xmon/1", hostname=socket.gethostname(),
                    boot_id=boot, sequence=self.sequence,
                    timestamp=datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                    monotonic=started, collection_seconds=time.monotonic()-started,
                    metrics=rows, issues=issues, processes=processes, topology=topology,
                    collection_profile=dict(selected=sorted(self.selected), explicit=self.explicit, pids=self.process_ids),
                    collection_metadata=metadata,
                    gpu_inventory_complete=self.gpu.inventory_complete if self.gpu else False,
                    gpu_devices=self.gpu.devices if self.gpu else [],
                    gpu_xid_events=self.gpu.xid_events if self.gpu else [])
