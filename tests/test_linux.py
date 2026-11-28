from pathlib import Path
import tempfile
import unittest
from xmon.core import Rates
from xmon.linux import Linux


class LinuxTests(unittest.TestCase):
    def test_cpu_does_not_double_count_guest_and_disk_sectors_are_512(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            proc, sys = root / "proc", root / "sys"
            proc.mkdir()
            (proc / "net").mkdir()
            (sys / "block/sda").mkdir(parents=True)
            def put(user, idle, sectors):
                (proc / "stat").write_text(f"cpu {user} 0 0 {idle} 0 0 0 0 100 0\n")
                (proc / "meminfo").write_text("MemTotal: 1024 kB\nMemAvailable: 256 kB\n")
                (proc / "net/dev").write_text("header\nheader\n")
                (proc / "diskstats").write_text(f"8 0 sda 1 0 {sectors} 0 1 0 0 0 0 0 0\n")
            put(100, 100, 1000)
            collector = Linux(Rates(), proc=proc, sys=sys)
            collector.collect(1, "boot")
            put(150, 150, 1002)
            rows, _ = collector.collect(3, "boot")
            values = {(r["group"], r["name"]): r["value"] for r in rows}
            self.assertEqual(values["cpu", "busy_pct"], 50)
            self.assertEqual(values["memory", "used"], 768*1024)
            self.assertEqual(values["disk", "read_bytes_per_s"], 512)
            self.assertEqual(values["disk", "write_bytes_per_s"], 0)

    def test_network_link_metadata_is_limited_to_physical_ethernet_ports(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            proc, sys = root / "proc", root / "sys"
            (proc / "net").mkdir(parents=True)
            names = ("eth-live", "eth-down", "vlan0", "vf0", "rep0", "ib0")
            text = "header\nheader\n" + "".join(f"{name}: " + "0 "*16 + "\n" for name in names)
            (proc / "net/dev").write_text(text)
            for name in names:
                path = sys / "class/net" / name
                path.mkdir(parents=True)
                if name != "vlan0":
                    (path / "device").mkdir()
                (path / "type").write_text("32" if name == "ib0" else "1")
                (path / "carrier").write_text("0" if name == "eth-down" else "1")
                if name == "vf0":
                    (path / "device/physfn").mkdir()
                if name == "rep0":
                    (path / "phys_port_name").write_text("pf0vf0")
            rows, _ = Linux(Rates(), proc=proc, sys=sys).collect(1, "boot")
            links = {row["entity"]: row["value"] for row in rows if row["name"] == "physical_ethernet_up"}
            self.assertEqual(links, {"eth-live": 1, "eth-down": 0})
            self.assertCountEqual([row["entity"] for row in rows if row["name"] == "rx_bytes"], names)
