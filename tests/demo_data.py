"""Synthetic eight-GPU/eight-port data for layout acceptance, never site data."""
from datetime import datetime, timezone, timedelta
import math
from xmon.core import metric
from xmon.dcgm import nvlink_totals


def demo_samples(count=90):
    for index in range(count):
        rows = []
        def add(group, entity, name, value, unit, source="SYNTHETIC"):
            rows.append(metric(group, entity, name, value, unit, source=source))
        for gpu in range(8):
            entity = f"GPU-example-{gpu}"
            busy = min(98, max(0, 65+18*math.sin(index/8+gpu*.4)+gpu))
            if gpu == 2 and 45 <= index <= 48:
                busy = None
            source = f"SYNTHETIC GPU{gpu}"
            add("gpu", entity, "gpu_busy", busy, "%", source)
            add("gpu", entity, "memory_total", 186*1024**3, "B", source)
            add("gpu", entity, "memory_used", (80+gpu*7+index*.25)*1024**3, "B", source)
            add("gpu", entity, "power", 600+gpu*20, "W", source)
            add("gpu", entity, "sm_clock", 1350 + 30*gpu + 60*math.sin(index/9), "MHz", source)
            add("gpu", entity, "temperature", 55+gpu+8*math.sin(index/16), "C", source)
            add("gpu", entity, "tensor_active", 35+gpu*3+20*math.sin(index/12+gpu*.3), "%", source)
            for direction in ("rx", "tx"):
                bandwidth = (70+gpu*8+35*math.sin(index/9+gpu*.4))*1e9
                if direction == "tx":
                    bandwidth *= .93
                if gpu == 2 and 45 <= index <= 48:
                    bandwidth = None
                add("gpu", entity, "nvlink_"+direction, bandwidth, "B/s", source)
            device = f"mlx5_{gpu}:1"
            for direction, field in (("RX", "port_rcv_data_per_s"), ("TX", "port_xmit_data_per_s")):
                rate = (210+50*math.sin(index/7+gpu*.5)+(15 if direction == "TX" else 0))*1e9/8
                add("rdma-port", device, field, rate, "B/s")
                add("roce-physical", f"example-plane-{gpu}", "rx_bytes_phy_per_s" if direction == "RX" else "tx_bytes_phy_per_s", rate/2, "B/s")
        add("cpu", "total", "busy_pct", 20+12*math.sin(index/10), "%")
        add("memory", "RAM", "total", 1024*1024**3, "B")
        add("memory", "RAM", "used", (300+index)*1024**3, "B")
        add("netdev", "eth-example", "physical_ethernet_up", 1, "bool")
        for field in ("rx_bytes_per_s", "tx_bytes_per_s"):
            add("netdev", "eth-example", field, (100+index)*1e6, "B/s")
        for field in ("read_bytes_per_s", "write_bytes_per_s"):
            add("disk", "nvme-example", field, (500+index*2)*1024**2, "B/s")
        rows.extend(nvlink_totals(rows, {f"GPU-example-{g}" for g in range(8)}))
        stamp = datetime(2026, 1, 1, tzinfo=timezone.utc)+timedelta(seconds=index)
        yield dict(type="sample", schema="xmon/1", hostname="SYNTHETIC-eight-GPU-host",
            sequence=index+1, timestamp=stamp.isoformat(timespec="milliseconds"),
            monotonic=index, boot_id="SYNTHETIC", collection_seconds=.01, metrics=rows,
            issues=["SYNTHETIC DEMONSTRATION — not hardware measurements"],
            processes=[dict(pid=1000+gpu, start_ticks=10, name="example-worker",
                user="example", cpu_pct=800-gpu*30, rss_bytes=(20+gpu)*1024**3, state="R")
                for gpu in range(8)])
