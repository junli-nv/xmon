"""Read-only NVML bindings using the installed NVIDIA driver library."""
import ctypes as C
from .core import metric


class Memory(C.Structure):
    _fields_ = [(name, C.c_ulonglong) for name in ("total", "free", "used")]


class Utilization(C.Structure):
    _fields_ = [("gpu", C.c_uint), ("memory", C.c_uint)]


class GPU:
    def __init__(self, loader=C.CDLL):
        self.lib, self.issue = None, None
        self.inventory_complete = False
        try:
            self.lib = loader("libnvidia-ml.so.1")
            self.call("nvmlInit_v2")
        except (OSError, RuntimeError, AttributeError) as exc:
            self.issue = "GPU unavailable: " + str(exc)
            self.lib = None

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

    def close(self):
        if self.lib is not None:
            try:
                self.call("nvmlShutdown")
            except (RuntimeError, AttributeError):
                pass
            self.lib = None

    def collect(self, at, boot):
        self.inventory_complete = False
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
                values = [
                    ("gpu_busy", utilization[0], "%"),
                    ("memory_busy", utilization[1], "%"),
                    *[(key, value, "B") for key, value in zip(("memory_total", "memory_used", "memory_free"), mem)],
                    ("temperature", self.scalar("nvmlDeviceGetTemperature", handle, 0), "C"),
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
        self.inventory_complete = not issues
        return rows, issues
