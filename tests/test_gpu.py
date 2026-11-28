import unittest
from xmon.gpu import GPU


class FakeNVML:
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
        gpu.close()
        self.assertTrue(lib.closed)

    def test_no_driver_is_explicit(self):
        def missing(name):
            raise OSError("fixture driver missing")
        rows, issues = GPU(loader=missing).collect(1, "boot")
        self.assertEqual(rows, [])
        self.assertIn("fixture driver missing", issues[0])
