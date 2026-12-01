"""Time-based chart series; display visibility never changes recorded metrics."""
from collections import defaultdict, deque
import re
import math
from .dcgm import nvlink_totals

DEFAULT_WINDOW, MIN_WINDOW, HISTORY_SECONDS = 60, 10, 600
TREND_AVERAGE_SECONDS = 5

PANELS = {
    "gpu": ("GPU utilization", "%", 100),
    "vram": ("GPU memory", "GiB", None),
    "rdma": ("IB / RoCE bandwidth", "Gb/s", None),
    "power": ("GPU power", "W", None),
    "temperature": ("GPU temperature", "C", None),
    "clock": ("GPU SM clock", "MHz", None),
    "tensor": ("Tensor activity", "%", 100),
    "nvlink": ("NVLink bandwidth", "Gb/s", None),
    "cpu": ("CPU utilization", "%", 100),
    "memory": ("System memory", "GiB", None),
    "network": ("Network throughput", "GB/s", None),
    "disk": ("Disk I/O", "MiB/s", None),
    "top": ("Processes", "", None),
    "errors": ("GPU Xid events", " events", None),
}
PRIMARY = ("gpu", "vram", "rdma", "power")
DEFAULT = ("gpu", "vram", "power", "rdma", "tensor", "nvlink")
NARROW_DEFAULT = ("gpu", "rdma", "vram", "power", "tensor", "nvlink")
KEYS = dict(g="gpu", v="vram", i="rdma", c="cpu", m="memory",
            n="network", d="disk", t="top", w="power", h="temperature", f="clock", e="tensor", l="nvlink", j="errors")

GPU_VIEWS = {
    "gpu": (("memory_busy", "Memory copy utilization"),),
    "vram": (("memory_free", "GPU free memory"), ("memory_total", "GPU total memory")),
    "clock": (("memory_clock", "GPU memory clock"),),
    "temperature": (("memory_temp", "GPU memory temperature"),),
    "power": (("power_limit", "GPU enforced power limit"),),
    "tensor": (("tensor_imma_active", "Tensor IMMA activity"), ("tensor_hmma_active", "Tensor HMMA activity"),
               ("fp64_active", "FP64 activity"), ("fp32_active", "FP32 activity")),
    "errors": (("ecc_corrected", "GPU volatile ECC SBE"), ("ecc_uncorrected", "GPU volatile ECC DBE"),
               ("ecc_corrected_aggregate", "GPU aggregate ECC SBE"),
               ("ecc_uncorrected_aggregate", "GPU aggregate ECC DBE")),
}
_GPU_VIEW_FIELDS = {field for views in GPU_VIEWS.values() for field, _ in views}


DETAIL_SPECS = {
    "memory_activity": ("Memory activity", "MiB", None),
    "memory_swap": ("Swap capacity", "GiB", None),
    "memory_paging": ("Paging and swap I/O", "MiB/s", None),
    "memory_faults": ("Page faults", "events/s", None),
}
METRIC_VIEWS = {**GPU_VIEWS, "memory": tuple((key, value[0]) for key, value in DETAIL_SPECS.items())}
MEMORY_SERIES = {
    **{name: ("memory", label, 1024**3) for name, label in (
        ("total", "Total"), ("used", "Used"), ("available", "Available"),
        ("free", "Free"), ("cached", "Cache"), ("buffers", "Buffers"))},
    **{name: ("memory_activity", label, 1024**2) for name, label in (
        ("active", "Active"), ("inactive", "Inactive"), ("dirty", "Dirty"),
        ("writeback", "Writeback"), ("anon", "Anon"), ("mapped", "Mapped"),
        ("shared", "Shared"), ("slab", "Slab"), ("reclaimable", "Reclaimable"),
        ("swap_cached", "SwapCached"), ("committed", "Committed"),
        ("commit_limit", "CommitLimit"))},
    **{name: ("memory_swap", label, 1024**3) for name, label in (
        ("swap_total", "Swap total"), ("swap_used", "Swap used"), ("swap_free", "Swap free"))},
}
VM_SERIES = {
    **{name + "_per_s": ("memory_paging", label, 1024**2) for name, label in (
        ("swap_in_bytes", "Swap in"), ("swap_out_bytes", "Swap out"),
        ("page_in_bytes", "Page in"), ("page_out_bytes", "Page out"))},
    "faults_per_s": ("memory_faults", "Faults", 1),
    "major_faults_per_s": ("memory_faults", "Major faults", 1),
}

_COUNT_VIEWS = {"errors", "nvlink-errors", *(field for field, _ in GPU_VIEWS["errors"])}


def is_count_view(panel, nvlink_mode="node"):
    return panel in _COUNT_VIEWS or (panel == "nvlink" and nvlink_mode == "errors")


def _rolling_points(values, start, end):
    recent = deque()
    for at, value in values:
        if at <= start - TREND_AVERAGE_SECONDS:
            continue
        if at > end:
            break
        if value is None:
            recent.clear()
        else:
            while recent and recent[0][0] <= at - TREND_AVERAGE_SECONDS:
                recent.popleft()
            recent.append((at, value))
        if at >= start:
            yield at, math.fsum(v for _, v in recent) / len(recent) if recent else None


class History:
    def __init__(self):
        self.data = defaultdict(dict)
        self.meta = defaultdict(dict)
        self.end, self.boot = None, None
        self.colors = {}
        self.gpus = set()
        self.management_rdma = set()
        self.management_netdevs = set()

    def update(self, sample):
        at, boot = sample["monotonic"], sample.get("boot_id")
        if self.end is not None and (boot != self.boot or at <= self.end):
            self.data.clear()
            self.meta.clear()
            self.gpus.clear()
        self.end, self.boot = at, boot
        topology = sample.get("topology") or {}
        management = [device for device in topology.get("devices", [])
                      if device.get("role") == "nvswitch-management"]
        self.management_rdma = {device["rdma"] for device in management}
        management_pci = {device["pci"] for device in management if device.get("pci")}
        self.management_netdevs = {port["netdev"] for port in topology.get("physical_ports", [])
                                   if port.get("pci") in management_pci}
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
                panel, divisor, direction = "nvlink-node", 1e9/8, name[-2:].upper()
                label = row["source"]
            elif group == "gpu":
                match = re.search(r"\bGPU(\d+)\b", row.get("source", ""))
                label = "GPU" + match[1] if match else entity.replace("GPU-example-", "GPU")
                if name == "gpu_busy":
                    panel = "gpu"
                elif name in ("power", "temperature"):
                    panel = name
                elif name == "sm_clock":
                    panel = "clock"
                elif name == "tensor_active":
                    panel = "tensor"
                elif name in ("nvlink_tx", "nvlink_rx"):
                    panel, divisor, direction = "nvlink-gpu", 1e9/8, name[-2:].upper()
                elif name == "xid_errors":
                    panel = "errors"
                elif name in _GPU_VIEW_FIELDS:
                    panel = name
                    if name in ("memory_total", "memory_free"):
                        divisor = 1024**3
                elif name == "memory_used":
                    panel, divisor = "vram", 1024**3
                    capacity = lookup.get((group, entity, "memory_total"))
            elif group == "nvlink-link":
                match = re.search(r"\b(GPU\d+)\b.*\b(L\d+)\b", row.get("source", ""))
                if match:
                    label = " ".join(match.groups())
                if name in ("nvlink_rx", "nvlink_tx"):
                    panel, divisor, direction = "nvlink-link", 1e9/8, name[-2:].upper()
                elif name == "rx_errors":
                    panel = "nvlink-errors"
            elif group == "cpu" and name == "busy_pct":
                if entity == "total" or re.fullmatch(r"cpu\d+", entity):
                    panel, label = "cpu", "CPU total" if entity == "total" else entity.upper()
            elif group in ("memory", "vm"):
                spec = (MEMORY_SERIES if group == "memory" else VM_SERIES).get(name)
                if spec:
                    panel, label, divisor = spec
                    entity = label
            elif group in ("rdma-port", "roce-physical", "netdev", "disk"):
                spec = {
                    ("rdma-port", "port_rcv_data_per_s"): ("rdma-logical", 1e9/8, "RX"),
                    ("rdma-port", "port_xmit_data_per_s"): ("rdma-logical", 1e9/8, "TX"),
                    ("roce-physical", "rx_bytes_phy_per_s"): ("rdma-physical", 1e9/8, "RX"),
                    ("roce-physical", "tx_bytes_phy_per_s"): ("rdma-physical", 1e9/8, "TX"),
                    ("netdev", "rx_bytes_per_s"): ("network", 1e9, "RX"),
                    ("netdev", "tx_bytes_per_s"): ("network", 1e9, "TX"),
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
            series.append((at, value / divisor if divisor != 1 and value is not None else value))
            self.colors.setdefault(entity, (1, 2, 3, 4, 5, 6, 7, 9)[len(self.colors) % 8])
            self.meta[panel][key] = dict(entity=entity, label=label, direction=direction,
                capacity=capacity/divisor if capacity is not None else None,
                color=self.colors[entity], status=row["status"])
            if panel == "network":
                self.meta[panel][key]["active"] = lookup.get((group, entity, "physical_ethernet_up")) == 1
            if panel == "rdma-logical":
                self.meta[panel][key].update(
                    active=lookup.get((group, entity, "active")) == 1,
                    link_speed=lookup.get((group, entity, "link_speed")) or 0,
                )
        for panel, values in list(self.data.items()):
            for key, series in list(values.items()):
                if (panel, key) not in found:
                    series.append((at, None))
                while len(series) > 1 and series[1][0] < at - HISTORY_SECONDS:
                    series.popleft()
                if not any(value is not None for _, value in series) and (panel, key) not in found and key[0] not in self.gpus:
                    del values[key]
                    self.meta[panel].pop(key, None)

    def series(self, panel, window=DEFAULT_WINDOW, end=None, scope="logical", nvlink_mode="node"):
        key = "rdma-" + scope if panel == "rdma" else panel
        if panel == "nvlink":
            key = "nvlink-"+nvlink_mode
        end = self.end if end is None else end
        if end is None:
            return []
        start = end - window
        averaged = not is_count_view(key)
        result = []
        for identity, values in self.data.get(key, {}).items():
            entity = identity[0]
            if key == "rdma-logical" and entity.rpartition(":")[0] in self.management_rdma:
                continue
            if key == "rdma-physical" and entity in self.management_netdevs:
                continue
            if averaged:
                points = list(_rolling_points(values, start, end))
            else:
                points = [(at, value) for at, value in values if start <= at <= end]
            result.append(dict(self.meta[key][identity], points=points))
        if key == "rdma-logical":
            # Defer slower and inactive ports without discarding their history.
            return sorted(result, key=lambda s: (not s["active"], -s["link_speed"],
                                                  s["label"], s["direction"]))
        if panel == "cpu":
            cores = [s for s in result if re.fullmatch(r"cpu\d+", s["entity"])]
            return sorted(cores, key=lambda s: int(s["entity"][3:])) if cores else result
        if panel == "network":
            return sorted(result, key=lambda s: (not s["active"], s["label"], s["direction"]))
        return sorted(result, key=lambda s: (s["label"], s["direction"]))


def page_capacity(width, height, *, first=False):
    if first and 80 <= width < 110 and height >= 23:
        return 3  # One full-width chart above two side by side.
    columns = 3 if width >= 110 else 1
    rows = min(2 if width >= 110 else 3, max(1, (height - 5) // 9))
    return rows * columns


def panel_groups(enabled, width, height, assigned=None):
    if assigned is not None:
        pages = []
        for group in assigned:
            start = 0
            while start < len(group):
                stop = start + page_capacity(width, height, first=not pages)
                pages.append(group[start:stop])
                start = stop
        return pages or [[]]

    default_order = DEFAULT if width >= 110 else NARROW_DEFAULT
    active = [panel for panel in dict.fromkeys((*default_order, *PANELS))
              if panel in enabled]
    pages = []
    if (80 <= width < 110 and height >= 23
            and set(PRIMARY).issubset(enabled) and "tensor" in enabled):
        pages.append(["gpu", "rdma", "tensor"])
        active = [panel for panel in active if panel not in pages[0]]
    capacity = page_capacity(width, height)
    pages.extend(active[i:i+capacity] for i in range(0, len(active), capacity))
    return pages or [[]]


def layout(enabled, width, height, page=0, expanded=None, *, assigned=None):
    area = max(1, height-5)
    if expanded in enabled:
        return [(expanded, (0, 2, width, area))], 1, 0
    groups = panel_groups(enabled, width, height, assigned)
    pages = len(groups)
    page %= pages
    chosen = groups[page]
    mixed_first = assigned is not None or (set(PRIMARY).issubset(enabled) and "tensor" in enabled)
    if mixed_first and page == 0 and 80 <= width < 110 and height >= 23 and len(chosen) == 3:
        top, left = area//2, width//2
        first, second, third = chosen
        return [(first, (0, 2, width, top)),
                (second, (0, 2+top, left, area-top)),
                (third, (left, 2+top, width-left, area-top))], pages, page
    columns = 3 if width >= 110 else 1
    row_count = (len(chosen)+columns-1)//columns
    result = []
    for i, panel in enumerate(chosen):
        row, column = divmod(i, columns)
        y0, y1 = 2 + area*row//row_count, 2 + area*(row+1)//row_count
        row_columns = min(columns, len(chosen) - row * columns)
        x0 = width * column // row_columns
        x1 = width * (column + 1) // row_columns
        result.append((panel, (x0, y0, x1-x0, y1-y0)))
    return result, pages, page
