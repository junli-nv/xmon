from pathlib import Path
import tempfile
import unittest
from xmon.core import Rates
from xmon.general import General


class GeneralTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.proc, self.sys = self.root / "proc", self.root / "sys"

    def put(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def collect(self, collector, at):
        rows, issues = collector.collect(at, "boot")
        self.assertTrue(all(r["source"] for r in rows))
        self.assertEqual(len(rows), len({(r["group"], r["entity"], r["name"]) for r in rows}))
        return {(r["group"], r["entity"], r["name"]): r for r in rows}

    def test_cpu_states_and_scheduler_interval_rates(self):
        c = General(Rates(), ["cpu", "system"], self.proc, self.sys)
        self.put(self.proc / "stat", "cpu0 0 0 0 100 100 0 0 0 999 0\nctxt 10\nintr 20\nprocesses 30\nprocs_blocked 2\n")
        self.put(self.proc / "loadavg", "1.0 2.0 3.0 2/40 42\n")
        self.put(self.proc / "uptime", "50.5 20\n")
        self.assertIsNone(self.collect(c, 1)["cpu", "cpu0", "user_pct"]["value"])
        self.put(self.proc / "stat", "cpu0 2 0 1 104 102 0 0 1 9999 0\nctxt 20\n")
        rows = self.collect(c, 3)
        self.assertEqual(rows["cpu", "cpu0", "user_pct"]["value"], 20)
        self.assertEqual(rows["cpu", "cpu0", "steal_pct"]["value"], 10)
        self.assertEqual(rows["system", "host", "ctxt_per_s"]["value"], 5)
        self.assertEqual(rows["system", "host", "load15"]["value"], 3)

    def test_disk_iops_latency_queue_and_reset(self):
        c = General(Rates(), ["disk"], self.proc, self.sys)
        (self.sys / "block/sda").mkdir(parents=True)
        self.put(self.proc / "diskstats", "8 0 sda 10 0 100 20 20 0 200 40 2 30 50\n")
        self.collect(c, 1)
        self.put(self.proc / "diskstats", "8 0 sda 12 0 104 26 24 0 208 52 3 40 80\n")
        rows = self.collect(c, 3)
        for key, value in (("read_ios_per_s", 1), ("read_await_ms", 3),
                           ("read_request_bytes", 1024), ("busy_pct", .5),
                           ("queue_average", .015), ("in_flight", 3)):
            self.assertAlmostEqual(rows["disk", "sda", key]["value"], value)
        rows = self.collect(c, 5)
        self.assertIsNone(rows["disk", "sda", "read_await_ms"]["value"])
        self.assertEqual(rows["disk", "sda", "read_await_ms"]["status"], "inactive")
        self.put(self.proc / "diskstats", "8 0 sda 0 0 0 0 0 0 0 0 0 0 0\n")
        self.assertEqual(self.collect(c, 7)["disk", "sda", "read_await_ms"]["status"], "reset")

    def test_network_packets_capacity_and_tcp_scope(self):
        c = General(Rates(), ["network"], self.proc, self.sys)
        def network(value):
            data = [value, value, 2, 3, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
            self.put(self.proc / "net/dev", "h\nh\neth0: " + " ".join(map(str, data)))
            self.put(self.proc / "net/snmp",
                     "Tcp: CurrEstab RetransSegs\nTcp: 4 " + str(value) + "\n")
        self.put(self.sys / "class/net/eth0/speed", "10")
        self.put(self.sys / "class/net/eth0/ifindex", "5")
        network(100)
        self.collect(c, 1)
        network(500100)
        rows = self.collect(c, 3)
        self.assertEqual(rows["netdev", "eth0", "rx_util_pct"]["value"], 20)
        self.assertEqual(rows["netdev", "eth0", "rx_dropped"]["value"], 3)
        self.assertEqual(rows["network_protocol", "Tcp", "CurrEstab"]["value"], 4)
        self.assertEqual(rows["network_protocol", "Tcp", "RetransSegs_per_s"]["value"], 250000)
        self.put(self.sys / "class/net/eth0/speed", "-1")
        self.assertIsNone(self.collect(c, 5)["netdev", "eth0", "rx_util_pct"]["value"])

    def test_pressure_sensors_hugepages_and_missing_source(self):
        c = General(Rates(), ["pressure", "sensors", "memory"], self.proc, self.sys)
        self.put(self.proc / "pressure/cpu", "some avg10=2.5 avg60=1 avg300=0 total=100\nfull avg10=0 total=0")
        self.put(self.proc / "cpuinfo", "processor : 0\ncpu MHz : 2200.5\n")
        self.put(self.sys / "class/hwmon/hwmon0/name", "SYNTHETIC")
        self.put(self.sys / "class/hwmon/hwmon0/temp1_input", "45000")
        self.put(self.proc / "meminfo", "HugePages_Total: 4\nHugepagesize: 2048 kB\n")
        self.collect(c, 1)
        self.put(self.proc / "pressure/cpu", "some avg10=3 avg60=1 avg300=0 total=200100")
        rows = self.collect(c, 3)
        self.assertEqual(rows["pressure", "cpu:some", "stall_pct"]["value"], 10)
        self.assertFalse(any(k[1] == "cpu:full" for k in rows))
        self.assertEqual(rows["sensor", "hwmon0/temp1", "temperature"]["value"], 45)
        self.assertEqual(rows["host_cpu", "cpu0", "frequency"]["value"], 2200.5)
        self.assertEqual(rows["memory", "RAM", "HugePages_Total"]["value"], 4)
        self.assertEqual(rows["memory", "RAM", "Hugepagesize"]["value"], 2097152)
        missing = General(Rates(), ["pressure"], self.root / "missing", self.sys)
        self.assertEqual(self.collect(missing, 1)["collector", "pressure", "available"]["value"], 0)

    def test_numa_large_integer_and_nfs_operation_indices(self):
        c = General(Rates(), ["numa", "nfs"], self.proc, self.sys)
        base = 2**53 + 1
        def write(value):
            self.put(self.sys / "devices/system/node/node0/meminfo", "Node 0 MemTotal: 100 kB")
            self.put(self.sys / "devices/system/node/node0/numastat", "numa_hit " + str(value))
            self.put(self.proc / "net/rpc/nfs", f"rpc {value} 2 0\nproc3 2 0 {value}\n")
        write(base)
        self.collect(c, 1)
        write(base + 2)
        rows = self.collect(c, 3)
        self.assertEqual(rows["numa", "node0", "numa_hit"]["value"], base + 2)
        self.assertEqual(rows["numa", "node0", "numa_hit_per_s"]["value"], 1)
        self.assertEqual(rows["numa_memory", "node0", "MemTotal"]["value"], 102400)
        self.assertEqual(rows["nfs", "client", "proc3_op_1_per_s"]["value"], 1)

    def test_cgroup_v2_unlimited_quota_events_and_io(self):
        path = self.sys / "fs/cgroup/job"
        self.put(self.proc / "self/cgroup", "0::/job")
        for file, text in (("memory.current", "1024"), ("memory.max", "max"),
                           ("cpu.max", "100000 200000"), ("cpu.stat", "usage_usec 1000\n"),
                           ("memory.events", "oom 0\noom_kill 0\n"),
                           ("io.stat", "8:0 rbytes=100 wbytes=200 rios=1 wios=2\n")):
            self.put(path / file, text)
        c = General(Rates(), ["cgroup"], self.proc, self.sys)
        self.collect(c, 1)
        self.put(path / "cpu.stat", "usage_usec 201000\n")
        self.put(path / "memory.events", "oom 2\noom_kill 1\n")
        self.put(path / "io.stat", "8:0 rbytes=1124 wbytes=200 rios=2 wios=2\n")
        rows = self.collect(c, 3)
        entity = str(path.resolve())
        self.assertIsNone(rows["cgroup", entity, "memory_limit"]["value"])
        self.assertEqual(rows["cgroup", entity, "memory_limit"]["status"], "unlimited")
        self.assertEqual(rows["cgroup", entity, "cpu_quota_cores"]["value"], .5)
        self.assertEqual(rows["cgroup", entity, "cpu_util_pct"]["value"], 10)
        self.assertEqual(rows["cgroup", entity, "memory_event_oom_per_s"]["value"], 1)
        self.assertEqual(rows["cgroup_io", entity + "|8:0", "rbytes_per_s"]["value"], 512)

    def test_cgroup_v1_own_membership_deduplicates_controller_aliases(self):
        root = self.sys / "fs/cgroup"
        path = root / "cpu,cpuacct/job"
        self.put(self.proc / "self/cgroup", "1:cpu,cpuacct:/job")
        self.put(path / "cpu.cfs_quota_us", "-1")
        self.put(path / "cpuacct.usage", "1000")
        (root / "cpu").symlink_to(root / "cpu,cpuacct", target_is_directory=True)
        c = General(Rates(), ["cgroup"], self.proc, self.sys)
        rows = self.collect(c, 1)
        entity = str(path.resolve())
        self.assertEqual(rows["cgroup", entity, "cpu_quota_us"]["status"], "unlimited")
        self.assertEqual(len(c.metadata["cgroups"]), 1)
