"""Local Linux procfs collectors. No subprocesses or system changes."""
from pathlib import Path
import re
from .core import counter, metric, read


class Linux:
    def __init__(self, rates, proc="/proc", sys="/sys"):
        self.rates, self.proc, self.sys = rates, Path(proc), Path(sys)

    def collect(self, at, boot):
        rows = []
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
            total = sum(delta) if ok else 0
            for name, value in (("busy_pct", total - delta[3] - delta[4] if ok else 0),
                                ("wait_pct", delta[4] if ok else 0)):
                rows.append(metric("cpu", cpu, name, 100 * value / total if total else None,
                                   "%", status="ok" if total else next((s for s in states if s != "ok"), "unavailable"), source="procfs"))
        memory = {}
        for line in (read(self.proc / "meminfo") or "").splitlines():
            parts = line.replace(":", "").split()
            if len(parts) >= 2:
                memory[parts[0]] = int(parts[1]) * 1024
        total, avail = memory.get("MemTotal"), memory.get("MemAvailable")
        for name, value in (("total", total), ("available", avail),
                            ("used", total - avail if total is not None and avail is not None else None)):
            rows.append(metric("memory", "RAM", name, value, "B", source="procfs"))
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
