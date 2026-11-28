"""Local collection with shared snapshots and explicit partial coverage."""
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
from .processes import Processes


class Sampler:
    def __init__(self, debug=False):
        self.rates, self.sequence, self.debug = Rates(), 0, debug
        self.processes = Processes()
        self.processes_enabled = False
        self.gpu_advanced = False
        self.dcgm = DCGM()
        self.gpu_ids = set()
        self.firmware = discover(probe=True)["firmware"]
        self.collectors = [Linux(self.rates), GPU(rates=self.rates), RDMA(self.rates)]

    def close(self):
        self.dcgm.close()
        for collector in self.collectors:
            if hasattr(collector, "close"):
                collector.close()

    def sample(self):
        started = time.monotonic()
        boot = read("/proc/sys/kernel/random/boot_id")
        rows, issues = [], []
        self.rates.seen = set()
        for collector in self.collectors:
            name, tick = type(collector).__name__, time.monotonic()
            try:
                values, errors = collector.collect(tick, boot)
                rows.extend(values)
                issues.extend(errors)
            except (OSError, ValueError, RuntimeError) as exc:
                issues.append(name + ": " + str(exc))
            if self.debug:
                print(f"[xmon:{name}] seconds={time.monotonic()-tick:.4f}", file=sys.stderr, flush=True)
        extra, errors = self.dcgm.collect_for(rows, time.monotonic(), self.gpu_advanced)
        rows.extend(extra)
        self.gpu_ids.update(r["entity"] for r in rows if r["group"] == "gpu")
        rows.extend(nvlink_totals(rows, self.gpu_ids, self.collectors[1].inventory_complete))
        issues.extend(errors)
        self.rates.retain(self.rates.seen)
        self.sequence += 1
        processes = None
        if self.processes_enabled:
            processes = self.processes.collect(time.monotonic())
        else:
            self.processes.reset()
        return dict(type="sample", schema="xmon/1", hostname=socket.gethostname(),
                    boot_id=boot, sequence=self.sequence,
                    timestamp=datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                    monotonic=started, collection_seconds=time.monotonic()-started,
                    metrics=rows, issues=issues,
                    gpu_inventory_complete=self.collectors[1].inventory_complete,
                    gpu_devices=self.collectors[1].devices,
                    gpu_xid_events=self.collectors[1].xid_events,
                    topology=dict(discover(), firmware=self.firmware), processes=processes)
