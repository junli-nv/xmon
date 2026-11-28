"""Observed associations, not interface-name or GPU-model guesses."""
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
import re
import subprocess
from .core import read

PCI = re.compile(r"^[0-9a-fA-F]{4}:[0-9a-fA-F]{2}:[0-9a-fA-F]{2}\.[0-7]$")


# Verified on Supermicro and Aivres/KAYTUS HGX B300.
_NVSWITCH_BRIDGE = ("0x15b3", "0x1021", "0x15b3", "0x1113")


@lru_cache(maxsize=128)
def _switch_management_vpd(path, inode):
    try:
        # Fabric Manager uses SW_MNG to identify the management bridge.
        with path.open("rb") as stream:
            return b"SW_MNG" in stream.read(32768)
    except OSError:
        return False


def rdma_role(device, identity):
    if identity == _NVSWITCH_BRIDGE:
        return "nvswitch-management"
    if identity[0] == "0x15b3":
        vpd = device / "vpd"
        try:
            if _switch_management_vpd(vpd, vpd.stat().st_ino):
                return "nvswitch-management"
        except OSError:
            pass
    return "unknown"


def current_config(text):
    """Require Default / Current / Next Boot; never mistake pending for active."""
    result, enabled = {}, False
    for line in text.splitlines():
        if "Configurations:" in line:
            enabled = bool(re.search(r"Default\s+Current\s+Next\s+Boot", line))
            continue
        parts = line.lstrip(" *").split()
        if enabled and len(parts) == 4 and parts[0] in ("NUM_OF_PLANES_P1", "LAG_RESOURCE_ALLOCATION", "NUM_OF_PF"):
            value = re.fullmatch(r"(?:[A-Za-z_]+\()?(\d+)\)?", parts[2])
            if value:
                result[parts[0]] = int(value[1])
    planes, lag = result.get("NUM_OF_PLANES_P1"), result.get("LAG_RESOURCE_ALLOCATION")
    mode = "hwplb" if planes in (2, 4, 8) and lag == 1 else "unknown"
    return dict(mode=mode, current=result,
                note="current hardware plane configuration" if mode == "hwplb" else
                "insufficient evidence; PF/VF count alone cannot distinguish SWMP, uniplane or SR-IOV")


def discover(sys="/sys", probe=False, runner=subprocess.run):
    root = Path(sys)
    entries = []
    for dev in sorted((root / "class/infiniband").glob("*")):
        resolved = (dev / "device").resolve()
        pci = next((p for p in reversed(resolved.parts) if PCI.fullmatch(p)), None)
        parent = (dev / "device/physfn").resolve()
        pf = next((p for p in reversed(parent.parts) if PCI.fullmatch(p)), None) if (dev / "device/physfn").exists() else pci
        nets = set(p.name for p in (dev / "device/net").glob("*"))
        ports = []
        for port in sorted((dev / "ports").glob("*")):
            gids = sorted(set(filter(None, (read(p) for p in (port / "gid_attrs/ndevs").glob("*")))))
            nets.update(gids)
            ports.append(dict(port=port.name, link_layer=read(port / "link_layer"),
                              state=read(port / "state"), rate=read(port / "rate"), gid_netdevs=gids))
        interfaces = []
        for name in sorted(nets):
            path = root / "class/net" / name
            interfaces.append(dict(name=name, ifindex=read(path / "ifindex"),
                phys_port_name=read(path / "phys_port_name"),
                phys_switch_id=read(path / "phys_switch_id"),
                device_path=str((path / "device").resolve())))
        identity = tuple(read(resolved / field) for field in
                         ("vendor", "device", "subsystem_vendor", "subsystem_device"))
        entries.append(dict(rdma=dev.name, pci=pci, parent_pf=pf,
            function="VF" if pf != pci else "PF-or-auxiliary",
            vendor_id=identity[0], device_id=identity[1],
            subsystem_vendor_id=identity[2], subsystem_device_id=identity[3],
            role=rdma_role(resolved, identity), node_guid=read(dev / "node_guid"),
            ports=ports, netdevs=interfaces))
    links = physical_links(sys)
    configs = {}
    if probe:
        targets = sorted({e["parent_pf"] for e in entries if e["parent_pf"]
            and e["device_id"] in ("0x1023", "0x1025")
            and any(p["link_layer"] == "Ethernet" for p in e["ports"])})
        targets = sorted(set(targets) | {p["pci"] for p in links
            if p["pci"] and p["device_id"] in ("0x1023", "0x1025")})
        def query(pci):
            try:
                result = runner(["mlxconfig", "-d", pci, "-e", "q"],
                                capture_output=True, text=True, timeout=3, check=False)
                data = current_config(result.stdout) if not result.returncode else {}
                return pci, data or dict(mode="unknown", note="current configuration query failed")
            except (OSError, subprocess.TimeoutExpired):
                return pci, dict(mode="unknown", note="mlxconfig unavailable or timed out")
        with ThreadPoolExecutor(max_workers=4) as pool:
            configs = dict(pool.map(query, targets))
    return dict(schema="xmon-topology/1", devices=entries, physical_ports=links, firmware=configs,
                note="No inferred plane numbers or summed PF/VF/physical totals")


def physical_links(sys="/sys"):
    result = []
    for net in sorted((Path(sys) / "class/net").glob("*")):
        device = net / "device"
        if (device / "driver").resolve().name != "mlx5_core" or (device / "physfn").exists():
            continue
        if read(net / "type") not in (None, "1"):
            continue
        port = read(net / "phys_port_name")
        if port and not re.fullmatch(r"p\d+", port):
            continue
        pci = next((p for p in reversed(device.resolve().parts) if PCI.fullmatch(p)), None)
        result.append(dict(netdev=net.name, pci=pci, phys_port_name=port,
                           ifindex=read(net / "ifindex"), device_id=read(device / "device"),
                           driver="mlx5_core", scope="physical-port"))
    return result
