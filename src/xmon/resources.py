"""Optional pressure, sensors, NUMA and NFS sources."""
from .core import read


class ResourceMetrics:
    def _pressure(self):
        for resource in ("cpu", "memory", "io"):
            for line in (read(self.proc / "pressure" / resource) or "").splitlines():
                fields = line.split()
                if not fields or fields[0] not in ("some", "full"):
                    continue
                if resource == "cpu" and fields[0] == "full":
                    continue
                values = dict(item.split("=", 1) for item in fields[1:] if "=" in item)
                entity = resource + ":" + fields[0]
                for key in ("avg10", "avg60", "avg300"):
                    self.add("pressure", entity, key, float(values[key]) if key in values else None,
                             "%", source="/proc/pressure; some/full overlap")
                row = self.count("pressure", entity, "stall_us",
                                 int(values["total"]) if "total" in values else None, "us")
                self.add("pressure", entity, "stall_pct",
                         row["value"]/10000 if row["value"] is not None else None,
                         "%", status=row["status"])

    def _sensors(self):
        cpus = {}
        current = None
        for line in (read(self.proc / "cpuinfo") or "").splitlines():
            if ":" not in line:
                continue
            key, value = (p.strip() for p in line.split(":", 1))
            if key == "processor":
                current = value
                cpus[current] = None
            elif key == "cpu MHz" and current is not None:
                cpus[current] = float(value)
            elif key in ("model name", "Hardware") and "cpu_model" not in self.metadata:
                self.metadata["cpu_model"] = value
        for cpu, fallback in cpus.items():
            path = self.sys / "devices/system/cpu" / ("cpu" + cpu) / "cpufreq/scaling_cur_freq"
            value = read(path)
            self.add("host_cpu", "cpu" + cpu, "frequency", int(value)/1000 if value is not None else fallback,
                     "MHz", source="cpufreq scaling_cur_freq or observed /proc/cpuinfo MHz")
        inventory = {}
        for chip in sorted((self.sys / "class/hwmon").glob("hwmon*")):
            chip_name = read(chip / "name") or chip.name
            for pattern, field, divisor, unit in (
                    ("temp*_input", "temperature", 1000, "C"),
                    ("fan*_input", "fan_speed", 1, "rpm"),
                    ("in*_input", "voltage", 1000, "V"),
                    ("power*_average", "power", 1000000, "W")):
                for path in sorted(chip.glob(pattern)):
                    stem = path.name.rsplit("_", 1)[0]
                    entity = chip.name + "/" + stem
                    value = read(path)
                    self.add("sensor", entity, field, int(value)/divisor if value is not None else None,
                             unit, source=str(path))
                    inventory[entity] = dict(chip=chip_name, label=read(chip / (stem + "_label")),
                                             device=str((chip / "device").resolve()))
                    if field == "temperature":
                        limit = read(chip / (stem + "_crit"))
                        self.add("sensor", entity, "critical_temperature",
                                 int(limit)/1000 if limit is not None else None, "C", source=str(chip))
        self.metadata["sensors"] = inventory

    def _numa(self):
        nodes = {}
        for node in sorted((self.sys / "devices/system/node").glob("node[0-9]*")):
            nodes[node.name] = dict(cpulist=read(node / "cpulist"))
            for line in (read(node / "meminfo") or "").splitlines():
                fields = line.replace(":", "").split()
                if len(fields) < 4 or fields[0] != "Node":
                    continue
                unit = "B" if len(fields) > 4 and fields[4] == "kB" else "pages"
                value = int(fields[3])
                self.add("numa_memory", node.name, fields[2],
                         value*1024 if unit == "B" else value, unit, source=str(node / "meminfo"))
            for line in (read(node / "numastat") or "").splitlines():
                fields = line.split()
                if len(fields) == 2:
                    self.count("numa", node.name, fields[0], int(fields[1]), "pages",
                               (self.boot, node.stat().st_ino))
        self.metadata["numa_nodes"] = nodes

    def _nfs(self):
        for side, filename in (("client", "nfs"), ("server", "nfsd")):
            path = self.proc / "net/rpc" / filename
            for line in (read(path) or "").splitlines():
                fields = line.split()
                if len(fields) < 2:
                    continue
                kind, values = fields[0], fields[1:]
                if kind == "rpc":
                    names = ("calls", "retrans", "authrefresh") if side == "client" else (
                        "calls", "badcalls", "badfmt", "badauth", "badclient")
                elif kind == "net":
                    names = ("packets", "udp", "tcp", "tcp_connections")
                elif kind.startswith("proc"):
                    count = int(values[0])
                    values = values[1:]
                    if len(values) != count:
                        self.issues.append("nfs: incomplete " + side + "/" + kind)
                        continue
                    names = tuple(kind + "_op_" + str(i) for i in range(count))
                else:
                    continue
                for key, value in zip(names, values):
                    self.count("nfs", side, key, int(value), "operations",
                               (self.boot, side, kind, str(path)))
