"""Read-only NVML bindings using the installed NVIDIA driver library."""
import ctypes as C
import time
from .core import Rates, metric
from .xid import XidEvents


class Memory(C.Structure):
    _fields_ = [(name, C.c_ulonglong) for name in ("total", "free", "used")]


class Utilization(C.Structure):
    _fields_ = [("gpu", C.c_uint), ("memory", C.c_uint)]


class PciInfo(C.Structure):
    _fields_ = [("legacy_bus_id", C.c_char * 16),
                *[(name, C.c_uint) for name in
                  ("domain", "bus", "device", "device_id", "subsystem_id")],
                ("bus_id", C.c_char * 32)]


# nvmlValueType_t enum order.
_FIELD_TYPES = (("double", C.c_double), ("uint", C.c_uint), ("ulong", C.c_ulong),
                ("ullong", C.c_ulonglong), ("llong", C.c_longlong),
                ("int", C.c_int), ("ushort", C.c_ushort))


class FieldData(C.Union):
    _fields_ = list(_FIELD_TYPES)


class FieldValue(C.Structure):
    _fields_ = [("field_id", C.c_uint), ("scope_id", C.c_uint),
                ("timestamp", C.c_longlong), ("latency_us", C.c_longlong),
                ("value_type", C.c_int), ("status", C.c_int), ("data", FieldData)]


NVML_FI_DEV_MEMORY_TEMP = 82
# Aggregate wire counts include protocol overhead in KiB.
NVML_NVLINK_RAW_FIELDS = (("rx", 141), ("tx", 140))
NVML_NVLINK_PAYLOAD_FIELDS = (("rx", 139), ("tx", 138))
NVML_SCOPE_ALL_LINKS = C.c_uint(-1).value
NVML_NVLINK_LINK_COUNT = 91
NVML_NVLINK_MAX_LINKS = 36
_NVLINK_ERROR_FIELDS = (
    ("malformed_packet_errors", 206), ("buffer_overrun_errors", 207),
    ("rx_errors", 208), ("rx_remote_errors", 209), ("rx_general_errors", 210),
    ("local_link_integrity_errors", 211), ("tx_discards", 212),
    ("recovery_successes", 213), ("recovery_failures", 214), ("recovery_events", 215),
    ("effective_errors", 219), ("symbol_errors", 221),
    ("legacy_replay_errors", 161), ("legacy_recovery_errors", 162), ("legacy_crc_errors", 163),
)



class GPU:
    def __init__(self, loader=C.CDLL, *, rates=None):
        self.rates = rates if rates is not None else Rates()
        self.nvlink_details = False
        self.lib, self.issue = None, None
        self.inventory_complete = False
        self.devices = {}
        self._field_buffers = {}
        try:
            self.lib = loader("libnvidia-ml.so.1")
            self.call("nvmlInit_v2")
        except (OSError, RuntimeError, AttributeError) as exc:
            self.issue = "GPU unavailable: " + str(exc)
            self.lib = None
        self.xid = XidEvents(self.lib) if self.lib is not None else None
        self.xid_events = []

    def call(self, name, *args):
        rc = getattr(self.lib, name)(*args)
        if rc:
            raise RuntimeError(f"{name}: NVML status {rc}")

    def scalar(self, name, handle, *args, wide=False):
        result = C.c_ulonglong() if wide else C.c_uint()
        try:
            self.call(name, handle, *[C.c_uint(v) for v in args], C.byref(result))
            return result.value
        except (RuntimeError, AttributeError):
            return None

    def text(self, name, handle):
        result = C.create_string_buffer(128)
        self.call(name, handle, result, C.c_uint(len(result)))
        return result.value.decode("utf-8", errors="replace")

    def pci_bus_id(self, handle):
        pci = PciInfo()
        try:
            self.call("nvmlDeviceGetPciInfo_v3", handle, C.byref(pci))
        except (RuntimeError, AttributeError):
            return None
        return (pci.bus_id or pci.legacy_bus_id).decode("ascii", errors="replace") or None

    def field_values(self, handle, requests):
        count = len(requests)
        if not count:
            return []
        fields = self._field_buffers.get(count)
        if fields is None:
            fields = self._field_buffers[count] = (FieldValue * count)()
        C.memset(C.addressof(fields), 0, C.sizeof(fields))
        for field, (field_id, scope_id) in zip(fields, requests):
            field.field_id, field.scope_id = field_id, scope_id
            field.status = -1  # Treat an output NVML leaves untouched as missing.
        try:
            self.call("nvmlDeviceGetFieldValues", handle, C.c_int(len(fields)), fields)
        except (RuntimeError, AttributeError):
            return [None] * len(requests)
        return [getattr(field.data, _FIELD_TYPES[field.value_type][0])
                if not field.status and 0 <= field.value_type < len(_FIELD_TYPES)
                else None for field in fields]

    def nvlink(self, rows, entity, counts, at, boot, source, group="gpu", payload=False):
        for direction, count in zip(("rx", "tx"), counts):
            if type(count) is not int or count < 0:
                count = None
            rate_name = f"nvlink_payload_{direction}" if payload else f"nvlink_{direction}"
            counter_name = f"nvlink_{'payload' if payload else 'raw'}_{direction}_kib"
            rows.append(metric(group, entity, counter_name, count, "KiB", kind="counter", source=source))
            rate, status = self.rates.rate((group, entity, counter_name), count, at, boot)
            if count is not None or group == "nvlink-link":
                rows.append(metric(group, entity, rate_name,
                                   rate * 1024 if rate is not None else None, "B/s",
                                   kind="rate", status=status, source=source))

    def links(self, rows, uuid, handle, boot, source):
        count, = self.field_values(handle, [(NVML_NVLINK_LINK_COUNT, 0)])
        known_count = type(count) is int and 0 <= count <= NVML_NVLINK_MAX_LINKS
        totals = {name: [] for name, _ in _NVLINK_ERROR_FIELDS}
        fields = (*NVML_NVLINK_RAW_FIELDS, *NVML_NVLINK_PAYLOAD_FIELDS, *_NVLINK_ERROR_FIELDS)
        limit = count if known_count else NVML_NVLINK_MAX_LINKS
        for first in range(0, limit, 4):
            links = range(first, min(first + 4, limit))
            result = self.field_values(handle, [(field, link) for link in links for _, field in fields])
            tick = time.monotonic()
            for offset, link in enumerate(links):
                values = result[offset * len(fields):(offset + 1) * len(fields)]
                if all(value is None for value in values):
                    continue
                entity = f"{uuid}/L{link}"
                label = f"{source} L{link}; NVML"
                self.nvlink(rows, entity, values[:2], tick, boot, label, group="nvlink-link")
                self.nvlink(rows, entity, values[2:4], tick, boot, label, group="nvlink-link", payload=True)
                for (name, _), value in zip(_NVLINK_ERROR_FIELDS, values[4:]):
                    rows.append(metric("nvlink-link", entity, name, value, "events", kind="counter", source=label))
                    if type(value) is int and value >= 0:
                        totals[name].append(value)
        for name, values in totals.items():
            total = sum(values) if known_count and count and len(values) == count else None
            rows.append(metric("gpu", uuid, "nvlink_" + name + "_total", total,
                               "events", kind="counter", source=source + "; NVML complete link sum"))

    def close(self):
        if self.xid is not None:
            self.xid.close()
        if self.lib is not None:
            try:
                self.call("nvmlShutdown")
            except (RuntimeError, AttributeError):
                pass
            self.lib = None

    def collect(self, at, boot):
        self.inventory_complete = False
        self.xid_events = []
        self.devices = {}
        if self.lib is None:
            return [], [self.issue or "GPU unavailable"]
        rows, issues = [], []
        count = C.c_uint()
        self.call("nvmlDeviceGetCount_v2", C.byref(count))
        for index in range(count.value):
            try:
                handle = C.c_void_p()
                self.call("nvmlDeviceGetHandleByIndex_v2", C.c_uint(index), C.byref(handle))
                uuid = self.text("nvmlDeviceGetUUID", handle)
                name = self.text("nvmlDeviceGetName", handle)
                self.xid.register(handle, uuid)
                self.devices[uuid] = dict(index=index, name=name, pci_busid=self.pci_bus_id(handle))
                source = f"NVML GPU{index} {name}"
                util, memory = Utilization(), Memory()
                try:
                    self.call("nvmlDeviceGetUtilizationRates", handle, C.byref(util))
                    utilization = (util.gpu, util.memory)
                except (RuntimeError, AttributeError):
                    utilization = (None, None)
                try:
                    self.call("nvmlDeviceGetMemoryInfo", handle, C.byref(memory))
                    mem = (memory.total, memory.used, memory.free)
                except (RuntimeError, AttributeError):
                    mem = (None, None, None)
                mem_temp, *nvlink = self.field_values(
                    handle, [(NVML_FI_DEV_MEMORY_TEMP, 0),
                             *((field, NVML_SCOPE_ALL_LINKS) for _, field in NVML_NVLINK_RAW_FIELDS)])
                tick = time.monotonic()
                self.nvlink(rows, uuid, nvlink, tick, boot, source + "; NVML all NVLink links, raw bytes")
                if self.nvlink_details:
                    payload = self.field_values(handle, [(field, NVML_SCOPE_ALL_LINKS)
                                                         for _, field in NVML_NVLINK_PAYLOAD_FIELDS])
                    self.nvlink(rows, uuid, payload, time.monotonic(), boot, source + "; NVML payload", payload=True)
                    self.links(rows, uuid, handle, boot, source)
                values = [
                    ("gpu_busy", utilization[0], "%"),
                    ("memory_busy", utilization[1], "%"),
                    *[(key, value, "B") for key, value in zip(("memory_total", "memory_used", "memory_free"), mem)],
                    ("temperature", self.scalar("nvmlDeviceGetTemperature", handle, 0), "C"),
                    ("memory_temp", mem_temp, "C"),
                    ("sm_clock", self.scalar("nvmlDeviceGetClockInfo", handle, 1), "MHz"),
                    ("memory_clock", self.scalar("nvmlDeviceGetClockInfo", handle, 2), "MHz"),
                    ("pcie_tx", self.scalar("nvmlDeviceGetPcieThroughput", handle, 0), "KB/s"),
                    ("pcie_rx", self.scalar("nvmlDeviceGetPcieThroughput", handle, 1), "KB/s"),
                ]
                for key, function in (("power", "nvmlDeviceGetPowerUsage"), ("power_limit", "nvmlDeviceGetEnforcedPowerLimit")):
                    value = self.scalar(function, handle)
                    values.append((key, value / 1000 if value is not None else None, "W"))
                for key, kind in (("ecc_corrected", 0), ("ecc_uncorrected", 1)):
                    value = self.scalar("nvmlDeviceGetTotalEccErrors", handle, kind, 0, wide=True)
                    rows.append(metric("gpu", uuid, key, value, "events", kind="counter", source=source))
                for key, kind in (("ecc_corrected_aggregate", 0), ("ecc_uncorrected_aggregate", 1)):
                    value = self.scalar("nvmlDeviceGetTotalEccErrors", handle, kind, 1, wide=True)
                    rows.append(metric("gpu", uuid, key, value, "events", kind="counter", source=source))
                rows.extend(metric("gpu", uuid, key, value, unit, source=source) for key, value, unit in values)
            except (RuntimeError, AttributeError) as exc:
                issues.append(f"GPU{index}: {exc}")
        self.xid_events = self.xid.read()
        for uuid, device in self.devices.items():
            rows.append(metric("gpu", uuid, "xid_errors", self.xid.total(uuid), "events",
                               kind="counter", source=f"NVML GPU{device['index']} Xid events this session"))
        self.inventory_complete = not issues
        return rows, issues
