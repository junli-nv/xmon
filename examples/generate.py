"""Developer helper: generate synthetic demonstrations in an empty directory."""
from datetime import datetime, timezone, timedelta
from pathlib import Path
import math
import sys
from xmon.core import metric
from xmon.recording import private_output, write_sample
from xmon import export

target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent
target.mkdir(parents=True, exist_ok=True)
recording = target / "demo.jsonl"
with private_output(recording) as stream:
    for index in range(24):
        rows = []
        for gpu in range(2):
            busy = None if index in (8, 9) and gpu == 0 else round(55 + 35*math.sin(index/4+gpu), 2)
            rows += [metric("gpu", f"GPU-example-{gpu}", "gpu_busy", busy, "%", source="SYNTHETIC"),
                     metric("gpu", f"GPU-example-{gpu}", "power", 300+100*math.sin(index/4+gpu), "W", source="SYNTHETIC")]
        for plane in range(2):
            value = None if index == 0 else (12+8*math.sin(index/5+plane))*1e9
            rows += [metric("roce-physical", f"example-plane-{plane}", "rx_bytes_phy_per_s",
                            value, "B/s", kind="rate", source="SYNTHETIC"),
                     metric("roce-physical", f"example-plane-{plane}", "rx_prio5_pause_duration_pct",
                            max(0, 10*math.sin(index/3+plane)), "%", source="SYNTHETIC")]
        stamp = datetime(2026, 1, 1, tzinfo=timezone.utc)+timedelta(seconds=index)
        write_sample(stream, dict(type="sample", schema="xmon/1", hostname="SYNTHETIC-example-host",
            sequence=index+1, timestamp=stamp.isoformat(timespec="milliseconds"),
            monotonic=index, boot_id="SYNTHETIC", collection_seconds=.01,
            metrics=rows, issues=["Synthetic demonstration; not measurements from a real machine"]))
export.html(recording, target / "demo.html")
export.nmon(recording, target / "demo.nmonviz.json")
print("Generated synthetic recording, HTML and NMON Visualizer JSON in", target)
