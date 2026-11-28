# xmon

A Linux terminal monitor for GPU and RDMA hosts, with recording, replay and
offline reports. Python 3.10+, standard library only. No Java, database,
BCM, inventory, agent service or network connection is required to run xmon.

[中文（默认）](README.md) · [Metric semantics](docs/METRICS.en.md) ·
[Development and acceptance](docs/DEVELOPMENT.en.md)

## Run

```bash
git clone https://github.com/junli-nv/xmon.git
cd xmon
./xmon
./xmon --interval 2 --count 300 --save run.jsonl.gz
./xmon --plain --count 3 -x
```

Or install into your own environment:

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
xmon --help
```

GPU collection reads the installed NVIDIA driver's NVML library with ctypes.
No Python NVML package is required. RDMA reads sysfs; physical RoCE metrics
use `ethtool -S`. Optional `mlxconfig` queries distinguish current hardware
multiplane configuration from pending next-boot values. Missing tools or
unsupported metrics remain unavailable; xmon does not install or start them.

## Dashboard

Default panels are **GPU utilization, GPU memory, IB/RoCE bandwidth and GPU power**.
They are time plots with shared numeric scales, axes and colored per-device
legends showing current values. GPU utilization always uses 0–100%.
VRAM uses capacity in GiB. RX is solid and TX dashed; bandwidth is Gb/s.

![Synthetic eight-GPU dashboard](docs/previews/default-160x48.svg)

This preview is generated from the real terminal-cell renderer with explicitly
synthetic data. Try the same data without GPU hardware:

```bash
./xmon replay examples/dashboard.jsonl.gz --speed 10
```

Every panel can be independently shown or hidden by pressing its key again:

| Key | Panel | Default |
| --- | --- | --- |
| g | GPU utilization | On |
| v | GPU memory | On |
| i | IB/RoCE bandwidth | On |
| w | GPU power (W) | On |
| h | GPU temperature (C) | Off |
| e | Tensor activity | Off |
| l | NVLink bandwidth | Off |
| c | CPU utilization | Off |
| m | System memory | Off |
| n | OS network | Off |
| d | Disk I/O | Off |
| t | Process table | Off |

Tab selects a panel; Enter expands/restores it. PgUp/PgDn changes dashboard
page when all enabled panels do not fit. At 80x24, GPU utilization and RDMA
have priority on page one; GPU memory remains enabled on the next page.
120x40 or larger is recommended. `[` / `]` pages devices within the focused
chart; bandwidth charts show up to four devices at once for legibility.
`+` / `-` zooms the shared time window from 10 to 600 seconds.
`p` switches logical RDMA and physical PF views; they are never summed.
`a` restores default panels, `?` shows keys, `q` quits.

Space freezes display only; collection and recording continue.
History retains at most 2048 points per trace within the last 600 seconds.
Pipes and `--plain` use compact text summaries without control sequences.

`t` enables a top-like process panel: PID, name, user, interval CPU percentage
and RSS. `C` / `M` sorts CPU / memory; arrows scroll. CPU 100% is one core.
Only while this panel is enabled are process snapshots collected and recorded.
No process arguments are read. A replay without process samples explicitly
shows that they were not collected.

Choose a starting combination without a keyboard:
```bash
./xmon --panels gpu,vram,rdma,top
```

## Record and analyze

```bash
./xmon --save run.jsonl.gz
./xmon replay run.jsonl.gz --speed 10
./xmon export run.jsonl.gz -o report.html
./xmon export run.jsonl.gz --format nmon -o report.json
./xmon topology
./xmon topology --probe -x
```

HTML is a standalone file: open it in a modern browser, select metrics and
entities, filter the time range and hover for readings. There are no CDNs
or external assets. NMON JSON follows the NMONVisualizer custom JSON schema.
Open it with NMONVisualizer's File/Open; Java is only needed by that optional
third-party application, not by xmon or the HTML report.

Native JSONL is streamed and flushed after each sample; `.gz` enables gzip.
Files are created with mode 0600 and never overwritten. The native recording
preserves metric status, source, topology, boot identity and collection time.
Exports are analysis views, not a substitute for this native data.
HTML currently limits input to 25,000 samples and 32 MiB decoded sample JSON;
larger runs can use streaming replay or NMON JSON export.

## Version 0.1 boundaries

This is a first release, not hardware certification for every NIC/GPU.
NVML and opt-in DCGM metrics are implemented; see [GPU coverage](docs/GPU-COVERAGE.en.md).
MIG-instance telemetry, remote orchestration and rail/plane
assignment from site cabling are not implemented.
A split-PF layout does not by itself prove SWMP; ambiguous mode is `unknown`.
Firmware evidence is queried at monitor startup; restart after reconfiguration.
GPU absence is a coverage issue, not zero GPU utilization. A zero error
increment is not an end-to-end network health or performance certification.

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## Focused GPU views

VRAM plots used GiB, with used/total and percentage in the legend. Total capacity
is a reference ceiling, not another trace. Power and core temperature use NVML.

```bash
./xmon --gpu-advanced --panels gpu,vram,power,temperature,tensor,nvlink
./xmon --gpu-advanced --save run.jsonl.gz
```

`--gpu-advanced` explicitly opts in to DCGM profiling counters. It requires an
existing dcgmi, available host engine, permissions and supported hardware.
It can contend with other profilers and is off by default. Opening a panel
does not implicitly activate profiling. xmon never starts an engine or workload.
Disabled, warmup, unsupported and stale data remain missing; GPU busy is never
used as a substitute for Tensor activity.

NVLink defaults to node totals; `b` switches to per-GPU RX/TX. Units are decimal
GB/s, RX solid and TX dashed. Sum TX and sum RX separately, never add them as
one total: a transfer is counted at both sending and receiving GPUs.
Per-GPU and node metrics are recorded and available in offline exports
(node totals use group gpu-node). The expected GPU set persists for the run.
A failed enumeration or missing GPU makes its direction's total unavailable,
with a coverage count; missing never means zero. DCGM refreshes every second,
expires after three seconds, and totals approximate the latest device samples,
not synchronized link measurements. Capacity is not guessed; no percentage
is fabricated.

[Node preview](docs/previews/nvlink.svg) ·
[Per-GPU preview](docs/previews/nvlink-gpu.svg)

Wide default layout: GPU utilization, used VRAM and GPU power across the top; full-width IB/RoCE below. Extra panels share the lower row with IB: l splits it into IB/NVLink; one more panel makes three lower tiles, at most six per page. Additional companions page below while the GPU row and IB stay visible. Tab/Enter expands a chart; narrow screens paginate. Compact VRAM legends round to whole GiB; expanded legends show one decimal.

IB/RoCE axes and all port legends consistently use Gb/s with one shared window scale across ports and RX/TX. Small nonzero rates use plain decimals such as 0.00002, never scientific notation or misleading 0.0. Logical/physical views, paging, freeze and replay agree; native rates remain B/s.

[低流量预览 / Low-traffic preview](docs/previews/low-bandwidth.svg)
