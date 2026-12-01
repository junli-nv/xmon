"""Reproduce chart previews using explicitly synthetic data."""
from pathlib import Path
import runpy
import sys
import gzip
import json
from xmon.dashboard import Dashboard
from xmon.recording import private_output, write_sample

root = Path(__file__).resolve().parents[1]
generator = runpy.run_path(str(root / "tests/demo_data.py"))["demo_samples"]
recording = root / "examples/dashboard.jsonl.gz"
if "--refresh" in sys.argv:
    recording.write_bytes(gzip.compress("".join(json.dumps(s, allow_nan=False)+"\n" for s in generator()).encode(), mtime=0))
    recording.chmod(0o600)
dashboard = Dashboard()
if not recording.exists():
    with private_output(recording) as stream:
        for sample in generator():
            dashboard.update(sample)
            write_sample(stream, sample)
else:
    for sample in generator():
        dashboard.update(sample)
target = root / "docs/previews"
target.mkdir(parents=True, exist_ok=True)
for width, height in ((80, 24), (120, 40), (160, 48)):
    (target / f"default-{width}x{height}.svg").write_text(dashboard.frame(width, height).svg())
dashboard.key("t")
dashboard.key("ENTER")
(target / "processes.svg").write_text(dashboard.frame(120, 40).svg())
print("Synthetic recording:", recording)
print("Terminal-renderer previews:", target)

for panel in ("power", "temperature", "tensor", "nvlink"):
    view = Dashboard([panel])
    for sample in generator():
        view.update(sample)
    (target / (panel+".svg")).write_text(view.frame(120, 30).svg())
    if panel == "nvlink":
        view.key("b")
        (target / "nvlink-gpu.svg").write_text(view.frame(120, 40).svg())

combined = Dashboard()
for sample in generator():
    combined.update(sample)
combined.frame(160, 48)
(target / "default-with-nvlink.svg").write_text(combined.frame(160, 48).svg())
for key in ("h", "f", "n", "c", "m", "d"):
    combined.key(key)
(target / "six-panels.svg").write_text(combined.frame(160, 48).svg())

low = Dashboard(["rdma"])
for sample in generator():
    for row in sample["metrics"]:
        if row["group"] in ("rdma-port", "roce-physical") and row["value"] is not None:
            row["value"] /= 1e7
    low.update(sample)
(target / "low-bandwidth.svg").write_text(low.frame(120, 30).svg())
