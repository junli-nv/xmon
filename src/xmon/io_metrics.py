"""Disk and network counters retain device and namespace identity."""
import os
from .core import read


class IOMetrics:
    def _disk(self):
        for line in (read(self.proc / "diskstats") or "").splitlines():
            f = line.split()
            if len(f) < 14 or not (self.sys / "block" / f[2]).exists():
                continue
            name = f[2]
            if name.startswith(("loop", "ram")):
                continue
            identity = (self.boot, f[0], f[1], read(self.sys / "block" / name / "diskseq"))
            spec = (("read_ios", 3), ("read_merges", 4), ("read_ms", 6),
                    ("write_ios", 7), ("write_merges", 8), ("write_ms", 10),
                    ("io_ms", 12), ("weighted_io_ms", 13),
                    ("discard_ios", 14), ("discard_merges", 15), ("discard_sectors", 16),
                    ("discard_ms", 17), ("flush_ios", 18), ("flush_ms", 19))
            rates = {}
            for key, index in spec:
                if index < len(f):
                    unit = "ms" if key.endswith("_ms") else "sectors" if key.endswith("_sectors") else "operations"
                    rates[key] = self.count("disk", name, key, int(f[index]), unit, identity)
            self.add("disk", name, "in_flight", int(f[11]), "operations")
            for direction, index in (("read", 5), ("write", 9)):
                byte_rate, byte_state = self.rates.rate(
                    ("disk-detail", name, direction + "_bytes"), int(f[index])*512, self.at, identity)
                ios, ms = rates[direction + "_ios"], rates[direction + "_ms"]
                active = ios["status"] == ms["status"] == "ok" and ios["value"] > 0
                state = next((r["status"] for r in (ios, ms) if r["status"] != "ok"), "inactive")
                self.add("disk", name, direction + "_await_ms",
                         ms["value"]/ios["value"] if active else None, "ms",
                         status="ok" if active else state, source="completion time / completed I/O")
                valid = ios["status"] == byte_state == "ok" and ios["value"] > 0
                self.add("disk", name, direction + "_request_bytes",
                         byte_rate/ios["value"] if valid else None, "B",
                         status="ok" if valid else byte_state if byte_state != "ok" else state)
            for field, output, divisor, unit in (
                    ("io_ms", "busy_pct", 10, "%"),
                    ("weighted_io_ms", "queue_average", 1000, "operations")):
                row = rates[field]
                value = row["value"]/divisor if row["value"] is not None else None
                status = row["status"]
                if output == "busy_pct" and value is not None:
                    if value > 100.01:
                        value, status = None, "out_of_range"
                    else:
                        value = min(100, value)
                self.add("disk", name, output, value, unit, status=status,
                         source="kernel time counters; not device saturation")

    def _network(self):
        try:
            namespace = os.readlink(self.proc / "self/ns/net")
        except OSError:
            namespace = "current"
        self.metadata["network_namespace"] = namespace
        spec = (("rx_packets", 1), ("rx_errors", 2), ("rx_dropped", 3),
                ("rx_fifo", 4), ("rx_frame", 5), ("rx_compressed", 6), ("rx_multicast", 7),
                ("tx_packets", 9), ("tx_errors", 10), ("tx_dropped", 11),
                ("tx_fifo", 12), ("tx_collisions", 13), ("tx_carrier", 14), ("tx_compressed", 15))
        for line in (read(self.proc / "net/dev") or "").splitlines()[2:]:
            if ":" not in line:
                continue
            name, data = line.split(":", 1)
            name, values = name.strip(), data.split()
            if len(values) < 16:
                self.issues.append("network: incomplete counters for " + name)
                continue
            path = self.sys / "class/net" / name
            identity = (self.boot, namespace, read(path / "ifindex"))
            for key, index in spec:
                self.count("netdev", name, key, int(values[index]),
                           "packets" if key.endswith(("packets", "multicast")) else "events", identity)
            try:
                speed = int(read(path / "speed") or "-1")
            except ValueError:
                speed = -1
            capacity = speed * 1000000 if speed > 0 else None
            self.add("netdev", name, "capacity", capacity, "bit/s")
            for key in ("mtu", "tx_queue_len"):
                file = "tx_queue_len" if key == "tx_queue_len" else "mtu"
                text = read(path / file)
                self.add("netdev", name, key, int(text) if text is not None else None, "B" if key == "mtu" else "packets")
            duplex = read(path / "duplex")
            self.add("netdev", name, "full_duplex", int(duplex == "full") if duplex in ("full", "half") else None, "bool")
            for direction, index in (("rx", 0), ("tx", 8)):
                rate, status = self.rates.rate(("network-detail", name, direction),
                    int(values[index]), self.at, (identity, capacity))
                self.add("netdev", name, direction + "_util_pct",
                         rate*8/capacity*100 if rate is not None and capacity else None,
                         "%", status=status if capacity else "unavailable",
                         source="per-direction bytes / reported link capacity")
        allowed = {
            "Tcp": {"ActiveOpens", "PassiveOpens", "AttemptFails", "EstabResets", "CurrEstab",
                    "InSegs", "OutSegs", "RetransSegs", "InErrs", "OutRsts"},
            "Udp": {"InDatagrams", "NoPorts", "InErrors", "OutDatagrams", "RcvbufErrors", "SndbufErrors"},
            "TcpExt": {"ListenOverflows", "ListenDrops", "TCPTimeouts", "TCPSynRetrans", "TCPRetransFail"},
        }
        for filename in ("snmp", "netstat"):
            lines = (read(self.proc / "net" / filename) or "").splitlines()
            for index in range(0, len(lines)-1, 2):
                header, values = lines[index].split(), lines[index+1].split()
                protocol = header[0].rstrip(":") if header else ""
                if not values or values[0] != header[0] or protocol not in allowed:
                    continue
                for key, value in zip(header[1:], values[1:]):
                    if key not in allowed[protocol]:
                        continue
                    if key == "CurrEstab":
                        self.add("network_protocol", protocol, key, int(value), "connections")
                    else:
                        self.count("network_protocol", protocol, key, int(value), "events",
                                   (self.boot, namespace))
