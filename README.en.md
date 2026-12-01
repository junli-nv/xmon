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

Default panels are **GPU utilization, GPU memory, GPU power, IB/RoCE bandwidth, Tensor activity, and NVLink**.
They are time plots with shared numeric scales, axes and colored per-device
legends showing the last point of a five-second rolling average. GPU utilization always uses 0–100%.
Xid, ECC, and NVLink errors are shown as integer counts.
VRAM uses capacity in GiB. RX is solid and TX dashed; bandwidth is Gb/s.

![Synthetic eight-GPU dashboard](docs/previews/default-160x48.svg)

This preview is generated from the real terminal-cell renderer with explicitly
synthetic data. Try the same data without GPU hardware:

```bash
./xmon replay examples/dashboard.jsonl.gz --speed 10
```

Every panel can be independently shown or hidden by pressing its key again:

The OS network chart prioritizes active physical ports and shows RX/TX in GB/s. When the chart is enabled, smaller terminals also offer an Ethernet/OS summary. The chart and summary use the same five-second rolling average. The `Ethernet/OS` footer uses Linux netdev counters for all active physical Ethernet ports, including RoCE-capable ports. IB/RoCE shows the RDMA or physical port counters separately. Press `n` to toggle the per-interface network chart.

All charts derive device capacity from panel space and legend length, without fixed device-count or four-row legend caps. Devices paginate only when they do not fit. Focus a panel with Tab, use `[` / `]` for device pages, or Enter to expand. The dashboard retains at most six chart panels per page.

| Key | Panel | Default |
| --- | --- | --- |
| g | GPU utilization | On |
| v | GPU memory | On |
| i | IB/RoCE bandwidth | On |
| w | GPU power (W) | On |
| h | GPU temperature (C) | Off |
| f | GPU SM clock (MHz) | Off |
| e | Tensor activity | On |
| l | NVLink bandwidth | On |
| c | CPU utilization | Off |
| m | System memory | Off |
| n | OS network | Off |
| d | Disk I/O | Off |
| t | Process table | Off |
| j | GPU Xid / ECC errors | Off |

Use `Tab` to focus a GPU panel and `s` to cycle through its metrics. For NVLink, `b` cycles node, GPU, per-link throughput and per-link RX errors. Each panel shows its shortcuts along its bottom border, including `s metric` for Tensor, `b view` for NVLink, and `p scope` for IB/RoCE. `[ ] devices` appears when the chart has multiple device pages. To record link details while viewing other panels, use `--nvlink-details --save run.jsonl.gz`.

Opening a panel uses a free slot on the current page. If that page is full,
the dashboard advances to the next page. Hiding a panel leaves other pages intact.

Tab selects a panel; Enter expands/restores it. PgUp/PgDn changes dashboard
page when all enabled panels do not fit. At 80x24, GPU utilization, IB/RoCE and Tensor activity
appear on page one; GPU memory remains enabled on the next page.
120x40 or larger is recommended. `[` / `]` pages devices within the focused
chart. The logical IB/RoCE view shows active ports first, ordered by reported link speed. Page capacity depends on chart dimensions and legend length. Use `[` / `]` to see additional ports.
The shared trend window starts at 60 seconds. Press `-` to see more history or `+` to zoom in.
The range is 10 seconds to 10 minutes. To start with five minutes, run `./xmon --window 5m`
or `./xmon replay run.jsonl.gz --window 5m`.
`p` switches logical RDMA and physical PF views; they are never summed.
`a` restores default panels, `?` shows keys, `q` quits.

Space freezes display only; collection and recording continue.
History fills as samples arrive and retains at most 2048 points per trace within the last 10 minutes.
Use `--save run.jsonl.gz` to record a longer run.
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
NVML and DCGM metrics are implemented; see [GPU coverage](docs/GPU-COVERAGE.en.md).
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
./xmon --panels tensor
./xmon --panels gpu,vram,power,temperature,tensor,nvlink
./xmon --no-gpu-advanced
```

GPU collection enables DCGM profiling by default when supported. It needs
`dcgmi`, an existing host engine and permission to read its counters.
Profiling can contend with **Nsight Systems, Nsight Compute** and other tools
using the same GPU hardware counters. Start xmon with `--no-gpu-advanced`
while profiling to keep regular NVML monitoring and disable xmon's DCGM
collection. The `l` panel uses NVML NVLink counters after a baseline sample.
DCGM provides Tensor/FP activity and fallback for unavailable NVLink data.
Disabled, warmup, unsupported and stale data remain missing; GPU busy is never
used as a substitute for Tensor activity.

NVLink defaults to node totals; `b` switches to per-GPU RX/TX. Charts and text summaries use Gb/s (gigabits per second). Axis ticks and legends use decimal notation, such as 50,000.0.
RX uses a solid line and TX uses a dashed line. Sum TX and sum RX separately, never add them as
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

On wide terminals the three GPU charts sit above IB/RoCE, Tensor activity, and NVLink. Use `PgDn` and `PgUp` to view additional panels. Each page holds up to six charts, and each chart appears on only one page. At 80×24, the first page shows GPU utilization, IB/RoCE and Tensor activity. Tab/Enter expands a panel. Compact VRAM legends use whole GiB and expanded legends use one decimal.

IB/RoCE curves show separate five-second rolling averages for RX and TX in Gb/s. Legends and plain summaries show the final point of each curve to one decimal place. Zoom changes the visible time span. Missing samples leave a gap and show `-` in the legend. Averaging starts fresh after a gap. Recordings and exports use the original samples.

[低流量预览 / Low-traffic preview](docs/previews/low-bandwidth.svg)

## License

This project is licensed under the [Apache License 2.0](LICENSE).

The CPU panel shows each logical CPU from `/proc/stat` (CPU0, CPU1, ...) in numeric order, each on a 0–100% scale. There is no fixed core-count cap; page devices or expand when space runs out. Older recordings containing only the aggregate fall back to CPU total.

Numeric displays use ordinary decimal notation, never scientific notation. Terminal and HTML axes group large numbers and adapt their width to the labels. Raw recorded values are unchanged.

Tab / Shift+Tab cycles forward/backward through panels, including expanded views. Memory defaults to Total, Used, Available, Free, Cache, and Buffers. Focus memory and press s to cycle activity, swap capacity, paging/swap I/O (MiB/s), and page faults (events/s). Missing data stays N/A. Disk reads are solid and writes are dashed along the curve path, with three decimal places in MiB/s.

## Optional background collection

Use `./xmon --list-collectors` to list groups, `--collect` to select them, `--headless --save` to record without rendering, and `--pid` to restrict processes. See [background collection](docs/COLLECTION.en.md).
