"""Time-based chart series; display visibility never changes recorded metrics."""
from collections import defaultdict, deque
import re
from .dcgm import nvlink_totals

PANELS = {
    "gpu": ("GPU utilization", "%", 100),
    "vram": ("GPU memory", "GiB", None),
    "rdma": ("IB / RoCE bandwidth", "Gb/s", None),
    "power": ("GPU power", "W", None),
    "temperature": ("GPU temperature", "C", None),
    "tensor": ("Tensor activity", "%", 100),
    "nvlink": ("NVLink bandwidth", "GB/s", None),
    "cpu": ("CPU utilization", "%", 100),
    "memory": ("System memory", "GiB", None),
    "network": ("Network throughput", "Mb/s", None),
    "disk": ("Disk I/O", "MiB/s", None),
    "top": ("Processes", "", None),
}
DEFAULT = ("gpu", "vram", "rdma", "power")
KEYS = dict(g="gpu", v="vram", i="rdma", c="cpu", m="memory",
            n="network", d="disk", t="top", w="power", h="temperature", e="tensor", l="nvlink")


class History:
    def __init__(self):
        self.data = defaultdict(dict)
        self.meta = defaultdict(dict)
        self.end, self.boot = None, None
        self.colors = {}
        self.gpus = set()

    def update(self, sample):
        at, boot = sample["monotonic"], sample.get("boot_id")
        if self.end is not None and (boot != self.boot or at <= self.end):
            self.data.clear()
            self.meta.clear()
            self.gpus.clear()
        self.end, self.boot = at, boot
        rows = list(sample["metrics"])
        self.gpus.update(r["entity"] for r in rows if r["group"] == "gpu")
        rows = [r for r in rows if r["group"] != "gpu-node"]
        rows.extend(nvlink_totals(rows, self.gpus, sample.get("gpu_inventory_complete", True)))
        lookup = {(r["group"], r["entity"], r["name"]): r["value"] for r in rows}
        found = set()
        for row in rows:
            group, entity, name = row["group"], row["entity"], row["name"]
            panel, divisor, capacity = None, 1, None
            label, direction = entity, ""
            if group == "gpu-node":
                panel, divisor, direction = "nvlink-node", 1e9, name[-2:].upper()
                label = row["source"]
            elif group == "gpu":
                match = re.search(r"\bGPU(\d+)\b", row.get("source", ""))
                label = "GPU" + match[1] if match else entity.replace("GPU-example-", "GPU")
                if name == "gpu_busy":
                    panel = "gpu"
                elif name in ("power", "temperature"):
                    panel = name
                elif name == "tensor_active":
                    panel = "tensor"
                elif name in ("nvlink_tx", "nvlink_rx"):
                    panel, divisor, direction = "nvlink-gpu", 1e9, name[-2:].upper()
                elif name == "memory_used":
                    panel, divisor = "vram", 1024**3
                    capacity = lookup.get((group, entity, "memory_total"))
            elif group == "cpu" and entity == "total" and name == "busy_pct":
                panel, label = "cpu", "CPU total"
            elif group == "memory" and name == "used":
                panel, divisor = "memory", 1024**3
                capacity = lookup.get((group, entity, "total"))
            elif group in ("rdma-port", "roce-physical", "netdev", "disk"):
                spec = {
                    ("rdma-port", "port_rcv_data_per_s"): ("rdma-logical", 1e9/8, "RX"),
                    ("rdma-port", "port_xmit_data_per_s"): ("rdma-logical", 1e9/8, "TX"),
                    ("roce-physical", "rx_bytes_phy_per_s"): ("rdma-physical", 1e9/8, "RX"),
                    ("roce-physical", "tx_bytes_phy_per_s"): ("rdma-physical", 1e9/8, "TX"),
                    ("netdev", "rx_bytes_per_s"): ("network", 1e6/8, "RX"),
                    ("netdev", "tx_bytes_per_s"): ("network", 1e6/8, "TX"),
                    ("disk", "read_bytes_per_s"): ("disk", 1024**2, "R"),
                    ("disk", "write_bytes_per_s"): ("disk", 1024**2, "W"),
                }.get((group, name))
                if spec:
                    panel, divisor, direction = spec
            if panel is None:
                continue
            key = entity, name
            found.add((panel, key))
            series = self.data[panel].setdefault(key, deque(maxlen=2048))
            value = row["value"]
            series.append((at, value / divisor if value is not None else None))
            self.colors.setdefault(entity, (1, 2, 3, 4, 5, 6, 7, 9)[len(self.colors) % 8])
            self.meta[panel][key] = dict(entity=entity, label=label, direction=direction,
                capacity=capacity/divisor if capacity is not None else None,
                color=self.colors[entity], status=row["status"])
        for panel, values in list(self.data.items()):
            for key, series in list(values.items()):
                if (panel, key) not in found:
                    series.append((at, None))
                while len(series) > 1 and series[1][0] < at - 600:
                    series.popleft()
                if not any(value is not None for _, value in series) and (panel, key) not in found and key[0] not in self.gpus:
                    del values[key]
                    self.meta[panel].pop(key, None)

    def series(self, panel, window=60, end=None, scope="logical", nvlink_mode="node"):
        key = "rdma-" + scope if panel == "rdma" else panel
        if panel == "nvlink":
            key = "nvlink-"+nvlink_mode
        end = self.end if end is None else end
        if end is None:
            return []
        result = []
        for identity, values in self.data.get(key, {}).items():
            points = [(at, value) for at, value in values if end-window <= at <= end]
            result.append(dict(self.meta[key][identity], points=points))
        return sorted(result, key=lambda s: (s["label"], s["direction"]))


def layout(enabled, width, height, page=0, expanded=None):
    active = [p for p in PANELS if p in enabled]
    if not active:
        return [], 1, 0
    if expanded in active:
        return [(expanded, (0, 2, width, max(1, height-5)))], 1, 0
    wide = width >= 110
    if wide and set(DEFAULT).issubset(enabled):
        extra = [p for p in PANELS if p in enabled and p not in DEFAULT]
        pages = max(1, (len(extra)+1)//2)
        page %= pages
        companions = extra[page*2:(page+1)*2]
        area = max(1, height-5)
        top = area//2
        result = []
        for column, panel in enumerate(("gpu", "vram", "power")):
            left, right = width*column//3, width*(column+1)//3
            result.append((panel, (left, 2, right-left, top)))
        lower = ["rdma"]+companions
        for column, panel in enumerate(lower):
            left, right = width*column//len(lower), width*(column+1)//len(lower)
            result.append((panel, (left, 2+top, right-left, area-top)))
        return result, pages, page
    if not wide:
        priority = ("gpu", "rdma", "vram", "cpu", "memory", "network", "disk", "top")
        active.sort(key=lambda p: priority.index(p) if p in priority else len(priority)+list(PANELS).index(p))
    area = max(1, height-5)
    columns = 2 if wide else 1
    rows = min(2 if wide else 3, max(1, area // 9))
    capacity = rows * columns
    pages = (len(active)+capacity-1)//capacity
    page %= pages
    chosen = active[page*capacity:(page+1)*capacity]
    row_count = (len(chosen)+columns-1)//columns
    result = []
    for i, panel in enumerate(chosen):
        row, column = divmod(i, columns)
        y0, y1 = 2 + area*row//row_count, 2 + area*(row+1)//row_count
        span = columns == 1 or (i == len(chosen)-1 and len(chosen) % columns)
        x0 = 0 if span else width*column//columns
        x1 = width if span else width*(column+1)//columns
        result.append((panel, (x0, y0, x1-x0, y1-y0)))
    return result, pages, page
