"""Local Linux procfs collectors. No subprocesses or system changes."""
from pathlib import Path
import os
import math
import re
from .core import counter, metric, read


class Linux:
    def __init__(self, rates, proc="/proc", sys="/sys", groups=None):
        self.rates, self.proc, self.sys = rates, Path(proc), Path(sys)
        self.groups = {"cpu", "memory", "disk", "network"} if groups is None else set(groups)

    def collect(self, at, boot):
        rows = []
        if "cpu" in self.groups:
            for line in (read(self.proc / "stat") or "").splitlines():
                parts = line.split()
                if not parts or not parts[0].startswith("cpu"):
                    continue
                ticks = [int(v) for v in parts[1:9]]
                if len(ticks) < 5:
                    continue
                cpu = "total" if parts[0] == "cpu" else parts[0]
                delta = []
                states = []
                for name, value in zip(("user", "nice", "system", "idle", "wait", "irq", "softirq", "steal"), ticks):
                    rate, state = self.rates.rate(("cpu", cpu, name), value, at, boot)
                    delta.append(rate)
                    states.append(state)
                ok = all(s == "ok" for s in states)
                total = math.fsum(delta) if ok else 0
                for name, value in (("busy_pct", math.fsum(v for i, v in enumerate(delta) if i not in (3, 4)) if ok else 0),
                                    ("wait_pct", delta[4] if ok else 0)):
                    rows.append(metric("cpu", cpu, name, value / total * 100 if total else None,
                                       "%", status="ok" if total else next((s for s in states if s != "ok"), "unavailable"), source="procfs"))
        if "memory" in self.groups:
            memory = {}
            for line in (read(self.proc / "meminfo") or "").splitlines():
                parts = line.replace(":", "").split()
                if len(parts) >= 2:
                    memory[parts[0]] = int(parts[1]) * 1024
            total, avail = memory.get("MemTotal"), memory.get("MemAvailable")
            for name, value in (("total", total), ("available", avail),
                                ("used", total - avail if total is not None and avail is not None else None)):
                rows.append(metric("memory", "RAM", name, value, "B", source="procfs"))
            fields = {
                "free": "MemFree", "cached": "Cached", "buffers": "Buffers",
                "active": "Active", "inactive": "Inactive", "dirty": "Dirty",
                "writeback": "Writeback", "anon": "AnonPages", "mapped": "Mapped",
                "shared": "Shmem", "slab": "Slab", "reclaimable": "SReclaimable",
                "swap_cached": "SwapCached", "committed": "Committed_AS",
                "commit_limit": "CommitLimit", "swap_total": "SwapTotal", "swap_free": "SwapFree",
            }
            for name, field in fields.items():
                rows.append(metric("memory", "RAM", name, memory.get(field), "B", source="procfs meminfo " + field))
            swap_total, swap_free = memory.get("SwapTotal"), memory.get("SwapFree")
            rows.append(metric("memory", "RAM", "swap_used",
                               swap_total-swap_free if swap_total is not None and swap_free is not None else None,
                               "B", source="procfs meminfo SwapTotal - SwapFree"))
            vm = {}
            for line in (read(self.proc / "vmstat") or "").splitlines():
                parts = line.split()
                if len(parts) == 2:
                    vm[parts[0]] = int(parts[1])
            page_size = os.sysconf("SC_PAGE_SIZE")
            for field, name, factor, unit in (
                ("pswpin", "swap_in_bytes", page_size, "B"),
                ("pswpout", "swap_out_bytes", page_size, "B"),
                ("pgpgin", "page_in_bytes", 1024, "B"),
                ("pgpgout", "page_out_bytes", 1024, "B"),
                ("pgfault", "faults", 1, "events"),
                ("pgmajfault", "major_faults", 1, "events"),
            ):
                value = vm.get(field)
                counter(rows, self.rates, "vm", "RAM", name, None if value is None else value*factor,
                        at, boot, unit=unit, source=f"procfs vmstat {field} x {factor}")
        if "network" in self.groups:
            for line in (read(self.proc / "net/dev") or "").splitlines()[2:]:
                if ":" not in line:
                    continue
                name, values = line.split(":", 1)
                name, values = name.strip(), values.split()
                interface = self.sys / "class/net" / name
                identity = (boot, read(interface / "ifindex"))
                if ((interface / "device").exists()
                        and not (interface / "device/physfn").exists()
                        and read(interface / "type") == "1"
                        and not re.search(r"(?:vf|sf)\d+", read(interface / "phys_port_name") or "")):
                    carrier = read(interface / "carrier")
                    active = carrier == "1" if carrier is not None else read(interface / "operstate") == "up"
                    rows.append(metric("netdev", name, "physical_ethernet_up", int(active), "bool",
                                       source="sysfs Ethernet device and carrier"))
                for key, index in (("rx_bytes", 0), ("tx_bytes", 8)):
                    counter(rows, self.rates, "netdev", name, key, int(values[index]),
                            at, identity, unit="B", source="procfs netdev (includes non-RDMA traffic)")
        if "disk" in self.groups:
            for line in (read(self.proc / "diskstats") or "").splitlines():
                fields = line.split()
                if len(fields) < 14:
                    continue
                name = fields[2]
                if name.startswith(("loop", "ram")) or not (self.sys / "block" / name).exists():
                    continue
                identity = (boot, fields[0], fields[1], read(self.sys / "block" / name / "diskseq"))
                for key, index in (("read_bytes", 5), ("write_bytes", 9)):
                    counter(rows, self.rates, "disk", name, key, int(fields[index]) * 512,
                            at, identity, unit="B", source="procfs diskstats sectors * 512")
        return rows, []
