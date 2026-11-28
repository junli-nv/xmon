import ctypes
import unittest
from unittest.mock import patch
from xmon.gpu import GPU


class FakeNVML:
    counter_offset = 0
    def nvmlInit_v2(self):
        return 0

    def nvmlShutdown(self):
        self.closed = True
        return 0

    def nvmlDeviceGetCount_v2(self, out):
        out._obj.value = 2
        return 0

    def nvmlDeviceGetHandleByIndex_v2(self, index, out):
        out._obj.value = index.value + 1
        return 0

    def nvmlDeviceGetUUID(self, handle, out, size):
        out.value = f"GPU-fixture-{handle.value}".encode()
        return 0

    def nvmlDeviceGetName(self, handle, out, size):
        out.value = b"Fixture GPU"
        return 0

    def nvmlDeviceGetUtilizationRates(self, handle, out):
        if handle.value == 2:
            return 3
        out._obj.gpu, out._obj.memory = 90, 30
        return 0

    def nvmlDeviceGetMemoryInfo(self, handle, out):
        out._obj.total, out._obj.used, out._obj.free = 1000, 700, 300
        return 0

    def nvmlDeviceGetPowerUsage(self, handle, out):
        out._obj.value = 450000
        return 0

    def nvmlDeviceGetPciInfo_v3(self, handle, out):
        if handle.value == 2:
            return 3
        out._obj.bus_id = b"00000000:42:00.0"
        return 0

    def nvmlDeviceGetFieldValues(self, handle, count, out):
        assert count.value == 3
        assert [(field.field_id, field.scope_id) for field in out] == [
            (82, 0), (141, 0xffffffff), (140, 0xffffffff)]
        for field, value in zip(out, (52, 2**40 + self.counter_offset, 2**41 + 2*self.counter_offset)):
            field.value_type = 3
            field.data.ullong = value
            field.status = 0 if handle.value == 1 else 3
        return 0

    def nvmlDeviceGetTotalEccErrors(self, handle, kind, scope, out):
        out._obj.value = 2**40
        return 0

    def __getattr__(self, name):
        return lambda *args: 3


class GPUTests(unittest.TestCase):
    def test_units_uuid_and_unsupported_fields(self):
        lib = FakeNVML()
        gpu = GPU(loader=lambda name: lib)
        rows, issues = gpu.collect(1, "boot")
        values = {(r["entity"], r["name"]): r for r in rows}
        self.assertFalse(issues)
        self.assertEqual(values["GPU-fixture-1", "power"]["value"], 450)
        self.assertEqual(values["GPU-fixture-1", "gpu_busy"]["value"], 90)
        self.assertEqual(values["GPU-fixture-1", "memory_busy"]["value"], 30)
        self.assertEqual(values["GPU-fixture-1", "ecc_corrected"]["value"], 2**40)
        self.assertIsNone(values["GPU-fixture-2", "gpu_busy"]["value"])
        self.assertIsNone(values["GPU-fixture-1", "temperature"]["value"])
        self.assertEqual(gpu.devices["GPU-fixture-1"]["pci_busid"], "00000000:42:00.0")
        self.assertIsNone(gpu.devices["GPU-fixture-2"]["pci_busid"])
        self.assertEqual(values["GPU-fixture-1", "memory_temp"]["value"], 52)
        self.assertEqual(values["GPU-fixture-1", "memory_temp"]["unit"], "C")
        self.assertIsNone(values["GPU-fixture-2", "memory_temp"]["value"])
        self.assertEqual(values["GPU-fixture-2", "memory_temp"]["status"], "unavailable")
        gpu.close()
        self.assertTrue(lib.closed)

    def test_field_buffer_reused_without_stale_values(self):
        lib = FakeNVML()
        gpu = GPU(loader=lambda _: lib)
        requests = [(82, 0), (141, 0xffffffff)]
        addresses = []

        def query(handle, count, fields):
            self.assertEqual(count.value, len(requests))
            self.assertEqual([(f.field_id, f.scope_id) for f in fields], requests)
            addresses.append(ctypes.addressof(fields))
            for field in fields[:2 if len(addresses) == 1 else 1]:
                field.value_type = 3
                field.data.ullong = 2**40 + len(addresses)
                field.status = 0
            return 0

        lib.nvmlDeviceGetFieldValues = query
        first = gpu.field_values(ctypes.c_void_p(1), requests)
        second = gpu.field_values(ctypes.c_void_p(2), requests)
        self.assertEqual(first, [2**40 + 1, 2**40 + 1])
        self.assertEqual(second, [2**40 + 2, None])
        self.assertEqual(*addresses)
        self.assertEqual(gpu.field_values(ctypes.c_void_p(1), []), [])
        gpu.close()

    def test_no_driver_is_explicit(self):
        def missing(name):
            raise OSError("fixture driver missing")
        rows, issues = GPU(loader=missing).collect(1, "boot")
        self.assertEqual(rows, [])
        self.assertIn("fixture driver missing", issues[0])

    def test_nvlink_wire_counters_warm_up_rate_and_reset(self):
        lib = FakeNVML()
        gpu = GPU(loader=lambda _: lib)
        with patch("xmon.gpu.time.monotonic", side_effect=(1, 1, 3, 3, 4, 4)):
            rows, _ = gpu.collect(1, "boot")
            rx = next(row for row in rows if row["name"] == "nvlink_rx")
            self.assertEqual(rx["status"], "warmup")
            lib.counter_offset = 5
            rows, _ = gpu.collect(3, "boot")
            rates = {row["name"]: row["value"] for row in rows if row["name"] in ("nvlink_rx", "nvlink_tx")}
            self.assertEqual(rates, {"nvlink_rx": 2560, "nvlink_tx": 5120})
            lib.counter_offset = 0
            rows, _ = gpu.collect(4, "boot")
            rx = next(row for row in rows if row["name"] == "nvlink_rx")
            self.assertEqual(rx["status"], "reset")
            self.assertIsNone(rx["value"])

    def test_xid_event_codes_are_counted_once_by_gpu(self):
        from xmon.xid import XidEvents
        import ctypes as C

        class Library:
            pending = [48, 79]

            def nvmlEventSetCreate(self, out):
                out._obj.value = 1
                return 0

            def nvmlDeviceRegisterEvents(self, handle, mask, event_set):
                return 0 if handle.value == 2 and mask.value == 8 else 3

            def nvmlEventSetWait_v2(self, event_set, out, timeout):
                if not self.pending:
                    return 10
                self.assert_nonblocking = timeout.value
                out._obj.device, out._obj.event_type, out._obj.code = 2, 8, self.pending.pop(0)
                return 0

            def nvmlEventSetFree(self, event_set):
                self.closed = True
                return 0

        lib = Library()
        events = XidEvents(lib)
        events.register(C.c_void_p(2), "GPU-1")
        events.register(C.c_void_p(3), "GPU-2")
        self.assertEqual(events.read(), [{"uuid": "GPU-1", "code": 48}, {"uuid": "GPU-1", "code": 79}])
        self.assertEqual(events.read(), [])
        self.assertEqual(events.total("GPU-1"), 2)
        self.assertIsNone(events.total("GPU-2"))
        self.assertEqual(lib.assert_nonblocking, 0)
        events.close()
        self.assertTrue(lib.closed)
