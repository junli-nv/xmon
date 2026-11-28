from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from xmon.topology import current_config, discover
from xmon.core import Rates
from xmon.rdma import RDMA


class TopologyTests(unittest.TestCase):
    def test_current_not_pending_configuration(self):
        pending = "Configurations: Default Current Next Boot\nNUM_OF_PLANES_P1 0 0 2\nLAG_RESOURCE_ALLOCATION 0 0 1"
        self.assertEqual(current_config(pending)["mode"], "unknown")
        active = pending.replace("0 0 2", "0 2 2").replace("0 0 1", "0 1 1")
        self.assertEqual(current_config(active)["mode"], "hwplb")
        self.assertEqual(current_config("Configurations: Next Boot\nNUM_OF_PLANES_P1 2")["mode"], "unknown")

    def test_split_pfs_do_not_prove_software_multiplane(self):
        text = "Configurations: Default Current Next Boot\nNUM_OF_PLANES_P1 0 0 0\nLAG_RESOURCE_ALLOCATION 0 0 0\nNUM_OF_PF 1 2 2"
        result = current_config(text)
        self.assertEqual(result["mode"], "unknown")
        self.assertEqual(result["current"]["NUM_OF_PF"], 2)

    def test_hwmp_keeps_two_physical_planes_and_one_workload_vf(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            def put(path, value):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(value)
            pf0 = root / "devices/0000:03:00.0"
            pf1 = root / "devices/0000:03:00.1"
            vf = root / "devices/0000:03:00.2"
            for index, pci in enumerate((pf0, pf1, vf)):
                put(pci / "device", "0x1024" if pci == vf else "0x1023")
                (pci / "driver").symlink_to(root / "drivers/mlx5_core")
                net = root / "class/net" / ("application" if pci == vf else f"renamed-plane-{index}")
                net.mkdir(parents=True)
                (net / "device").symlink_to(pci)
                put(net / "phys_port_name", "p0")
                put(net / "ifindex", str(index+1))
            (vf / "physfn").symlink_to(pf0)
            dev = root / "class/infiniband/workload-rdma"
            dev.mkdir(parents=True)
            (dev / "device").symlink_to(vf)
            put(dev / "node_guid", "fixture-guid")
            put(dev / "ports/1/state", "4: ACTIVE")
            put(dev / "ports/1/link_layer", "Ethernet")
            put(dev / "ports/1/rate", "800 Gb/sec")
            put(dev / "ports/1/gid_attrs/ndevs/0", "application")
            put(dev / "hw_counters/roce_adp_retrans", "7")
            calls = []
            def run(argv, **kwargs):
                calls.append(argv)
                text = ("Configurations: Default Current Next Boot\nNUM_OF_PLANES_P1 0 2 2\nLAG_RESOURCE_ALLOCATION 0 1 1"
                        if argv[0] == "mlxconfig" else "rx_bytes_phy: 1000\ntx_bytes_phy: 2000\n")
                return SimpleNamespace(returncode=0, stdout=text)
            topology = discover(root, probe=True, runner=run)
            self.assertEqual(len(topology["physical_ports"]), 2)
            self.assertEqual(topology["devices"][0]["function"], "VF")
            self.assertEqual(topology["devices"][0]["parent_pf"], "0000:03:00.0")
            self.assertEqual(topology["devices"][0]["ports"][0]["gid_netdevs"], ["application"])
            self.assertTrue(all(c["mode"] == "hwplb" for c in topology["firmware"].values()))
            rows, issues = RDMA(Rates(), sys=root, runner=run).collect(1, "boot")
            physical = {r["entity"] for r in rows if r["group"] == "roce-physical"}
            self.assertEqual(physical, {"renamed-plane-0", "renamed-plane-1"})
            events = [r for r in rows if r["group"] == "rdma-device-events" and r["kind"] == "counter"]
            self.assertEqual(len(events), 1)
            self.assertEqual(events[0]["value"], 7)
            self.assertFalse(any(r["entity"] == "total" for r in rows))
            self.assertTrue(all(c[0] in ("mlxconfig", "ethtool") for c in calls))

    def test_swmp_pf_views_are_independent_even_with_renamed_interfaces(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            ports = []
            for i in range(2):
                pci = root / f"devices/0000:03:00.{i}"
                pci.mkdir(parents=True)
                (pci / "device").write_text("0x1023")
                dev = root / f"class/infiniband/custom-plane-{i}"
                dev.mkdir(parents=True)
                (dev / "device").symlink_to(pci)
                port = dev / "ports/1"
                (port / "counters").mkdir(parents=True)
                (port / "state").write_text("4: ACTIVE")
                (port / "link_layer").write_text("Ethernet")
                (port / "rate").write_text("400 Gb/sec")
                (port / "counters/port_rcv_data").write_text("100")
                (port / "counters/port_xmit_data").write_text("100")
                ports.append(port)
            collector = RDMA(Rates(), sys=root)
            collector.collect(1, "boot")
            for i, port in enumerate(ports):
                (port / "counters/port_rcv_data").write_text(str(100 + (i+1)*100))
            rows, _ = collector.collect(3, "boot")
            rates = {r["entity"]: r["value"] for r in rows if r["name"] == "port_rcv_data_per_s"}
            self.assertEqual(rates, {"custom-plane-0:1": 200, "custom-plane-1:1": 400})
            topology = discover(root)
            self.assertEqual(len(topology["devices"]), 2)
            self.assertFalse(topology["firmware"])

    def test_nvlink_management_uses_vpd_or_verified_pci_identity(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            cases = (
                ("renamed-bridge", "1021", "1113", None, "nvswitch-management"),
                ("new-bridge", "1025", "1234", b"\x82SW_MNG\xff", "nvswitch-management"),
                ("nvl_named_workload", "1021", "2222", b"\x82Network adapter", "unknown"),
                ("other-vendor", "1021", "1113", b"SW_MNG", "unknown"),
            )
            for index, (name, device, subsystem, vpd, _) in enumerate(cases):
                pci = root / f"devices/0000:03:00.{index}"
                pci.mkdir(parents=True)
                vendor = "0x1234" if name == "other-vendor" else "0x15b3"
                for field, value in (("vendor", vendor), ("device", "0x" + device),
                                     ("subsystem_vendor", "0x15b3"), ("subsystem_device", "0x" + subsystem)):
                    (pci / field).write_text(value)
                if vpd is not None:
                    (pci / "vpd").write_bytes(vpd)
                rdma = root / "class/infiniband" / name
                rdma.mkdir(parents=True)
                (rdma / "device").symlink_to(pci)
            devices = discover(root)["devices"]
            self.assertEqual({d["rdma"]: d["role"] for d in devices},
                             {name: role for name, _, _, _, role in cases})
