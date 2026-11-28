"""Read RDMA port counters; never clear counters or start MST services."""
from pathlib import Path
import re
import subprocess
import time
from .core import counter, metric, read, number

ERRORS = ("symbol_error", "link_error_recovery", "link_downed",
          "port_rcv_errors", "port_xmit_discards", "port_xmit_wait")
HW = ("roce_adp_retrans", "roce_adp_retrans_to", "np_cnp_sent", "rp_cnp_handled",
      "rp_cnp_ignored", "np_ecn_marked_roce_packets", "out_of_buffer",
      "out_of_sequence", "packet_seq_err", "local_ack_timeout_err")
PHY = re.compile(r"^(?:[rt]x_prio[0-7]_(?:pause|pause_duration|discards|bytes|packets)|"
                 r"(?:rx|tx)_(?:bytes_phy|crc_errors_phy|discards_phy)|"
                 r"tx_pause_storm_(?:warning|error)_events)$")


def integer(path):
    value = read(path)
    try:
        return int(value) if value is not None else None
    except ValueError:
        return None


class RDMA:
    def __init__(self, rates, sys="/sys", runner=subprocess.run):
        self.rates, self.sys, self.run = rates, Path(sys), runner

    def collect(self, at, boot):
        rows, issues, physical = [], [], set()
        root = self.sys / "class/infiniband"
        for device in sorted(root.glob("*")):
            pci = (device / "device").resolve()
            guid = read(device / "node_guid")
            vf = (device / "device/physfn").exists()
            if not vf:
                physical.update(p.name for p in (device / "device/net").glob("*")
                    if read(self.sys / "class/net" / p.name / "type") in (None, "1") and not re.search(r"(?:vf|sf)\d+", read(self.sys / "class/net" / p.name / "phys_port_name") or ""))
            for port in sorted((device / "ports").glob("*")):
                entity = device.name + ":" + port.name
                state = read(port / "state") or ""
                active = "ACTIVE" in state
                identity = (boot, str(pci), guid, port.name, state)
                layer = read(port / "link_layer") or "unknown"
                source = f"sysfs {layer} {pci.name} {'VF' if vf else 'PF'} guid={guid}"
                rows.append(metric("rdma-port", entity, "active", int(active), "bool", source=source))
                rate = read(port / "rate") or ""
                match = re.match(r"([\d.]+)\s+Gb", rate)
                speed = float(match[1]) if match else None
                rows.append(metric("rdma-port", entity, "link_speed", speed, "Gb/s", source=source))
                for field in ("port_rcv_data", "port_xmit_data", *ERRORS):
                    path = port / "counters" / field
                    traffic = field.endswith("_data")
                    extended = port / "counters_ext" / (field + "_64")
                    if traffic and extended.exists():
                        path = extended
                    value = integer(path)
                    counter(rows, self.rates, "rdma-port", entity, field,
                            value, at, (*identity, str(path)),
                            unit="words4" if traffic else "ticks" if field == "port_xmit_wait" else "events",
                            factor=4 if traffic else 1, source=source)
                    if not active:
                        self.rates.rate(("rdma-port", entity, field), None, at, identity)
                        rows[-1].update(value=None, status="inactive")
                    if traffic:
                        result = rows[-1]["value"]
                        pct = result * 8 / (speed * 1e9) * 100 if result is not None and speed else None
                        rows.append(metric("rdma-port", entity, field + "_util_pct",
                                           pct, "%", status=rows[-1]["status"] if result is None else None, source=source))
                for field in HW:
                    counter(rows, self.rates, "rdma-events", entity, field,
                            integer(port / "hw_counters" / field), at, identity, source=source)
            for field in HW:
                path = device / "hw_counters" / field
                if path.exists():
                    counter(rows, self.rates, "rdma-device-events", device.name, field,
                            integer(path), at, (boot, str(pci), guid),
                            source="device-level sysfs " + str(path))
        if not list(root.glob("*")):
            issues.append("RDMA: no devices detected")
        from .topology import physical_links
        physical.update(p["netdev"] for p in physical_links(self.sys))
        extra, errors = self.physical(physical, boot)
        return rows + extra, issues + errors

    def physical(self, names, boot):
        from concurrent.futures import ThreadPoolExecutor
        def query(name):
            try:
                result = self.run(["ethtool", "-S", name], capture_output=True,
                                  text=True, timeout=2, check=False)
                if result.returncode:
                    return name, None, time.monotonic()
                values = {}
                for line in result.stdout.splitlines():
                    key, sep, value = line.strip().partition(":")
                    if sep and PHY.fullmatch(key) and value.strip().isdigit():
                        values[key] = int(value)
                return name, values, time.monotonic()
            except (OSError, subprocess.TimeoutExpired):
                return name, None, time.monotonic()
        rows, issues = [], []
        with ThreadPoolExecutor(max_workers=min(8, len(names) or 1)) as pool:
            for name, values, at in sorted(pool.map(query, sorted(names))):
                if values is None:
                    issues.append("RoCE physical counters unavailable: " + name)
                    continue
                path = self.sys / "class/net" / name
                driver = (path / "device/driver").resolve().name
                speed = number(read(path / "speed"))
                speed = speed if speed is not None and speed > 0 else None
                state = read(path / "operstate")
                identity = (boot, str((path / "device").resolve()), read(path / "ifindex"), driver, speed, state)
                rows.append(metric("roce-physical", name, "link_speed", speed, "Mb/s", source="sysfs speed"))
                for key, value in values.items():
                    duration = key.endswith("_pause_duration")
                    unit = "us" if duration and driver == "mlx5_core" else "driver_ticks" if duration else "B" if "bytes" in key else "events"
                    counter(rows, self.rates, "roce-physical", name, key, value, at, identity,
                            unit=unit, source="ethtool -S; physical port; " + driver)
                    if key in ("rx_bytes_phy", "tx_bytes_phy"):
                        rate = rows[-1]["value"]
                        pct = rate * 8 / (speed * 1e6) * 100 if rate is not None and speed else None
                        rows.append(metric("roce-physical", name, key + "_util_pct", pct, "%",
                            status=rows[-1]["status"] if rate is None else None, source="physical port; current link speed"))
                    if duration and unit == "us":
                        rate = rows[-1]["value"]
                        rows.append(metric("roce-physical", name, key + "_pct",
                            None if rate is None else rate / 10000, "%",
                            status=rows[-1]["status"], source="mlx5 pause duration in microseconds"))
        return rows, issues
