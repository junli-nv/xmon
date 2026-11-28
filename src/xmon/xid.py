"""Live Xid events from the NVML event queue, scoped to this recording."""
from collections import Counter
import ctypes as C

XID_CRITICAL = 0x8
NVML_TIMEOUT = 10


class Event(C.Structure):
    _fields_ = [("device", C.c_void_p), ("event_type", C.c_ulonglong),
                ("code", C.c_ulonglong), ("gpu_instance", C.c_uint),
                ("compute_instance", C.c_uint)]


class XidEvents:
    def __init__(self, lib):
        self.lib = lib
        self.event_set = C.c_void_p()
        self.attempted = False
        self.registered = {}
        self.count = Counter()
        self.failed = False

    def register(self, handle, uuid):
        if not self.attempted:
            self.attempted = True
            try:
                self.failed = bool(self.lib.nvmlEventSetCreate(C.byref(self.event_set)))
            except AttributeError:
                self.failed = True
        if self.failed or handle.value in self.registered:
            return
        try:
            rc = self.lib.nvmlDeviceRegisterEvents(handle, C.c_ulonglong(XID_CRITICAL), self.event_set)
            self.registered[handle.value] = None if rc else uuid
        except AttributeError:
            self.failed = True

    def read(self):
        result = []
        if self.failed or not any(self.registered.values()):
            return result
        for _ in range(64):
            event = Event()
            try:
                rc = self.lib.nvmlEventSetWait_v2(self.event_set, C.byref(event), C.c_uint(0))
            except AttributeError:
                self.failed = True
                break
            if rc == NVML_TIMEOUT:
                break
            if rc:
                self.failed = True
                break
            uuid = self.registered.get(event.device)
            if uuid and event.event_type == XID_CRITICAL:
                self.count[uuid] += 1
                result.append({"uuid": uuid, "code": event.code})
        return result

    def total(self, uuid):
        return self.count[uuid] if not self.failed and uuid in self.registered.values() else None

    def close(self):
        if self.event_set:
            try:
                self.lib.nvmlEventSetFree(self.event_set)
            except AttributeError:
                pass
            self.event_set = C.c_void_p()
