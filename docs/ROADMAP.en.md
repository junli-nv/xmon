# Roadmap

[中文（默认）](ROADMAP.md) · [Development](DEVELOPMENT.en.md)

## Implemented

- Standalone Python collection: system, basic NVML GPU, IB/RoCE and PFC.
- GPU/VRAM/power/RDMA/OS network default plots; fourteen independent panel toggles, zoom, paging,
  freeze and single-panel expansion.
- Read-only interval CPU/RSS process view, sorting and PID reuse handling.
- JSONL/gzip recording/replay, offline HTML and NMONVisualizer JSON export.
- Chinese-default bilingual docs, tests, synthetic replay and terminal-cell previews.

## P0: live correctness and readability

- [ ] Validate NVML readings and driver compatibility on actual GB300 hosts.
- [ ] Independently validate logical/PF/VF/physical coverage on confirmed HWMP
  and SWMP hosts.
- [ ] Compare byte deltas, actual sample intervals, throughput, PFC and ECN/CNP
  attribution against a known workload.
- [ ] Review real terminals with multiple GPUs/ports: legends, colors, gaps,
  zoom and small-screen controls.
- [x] [Real Chromium CI acceptance](https://github.com/junli-nv/xmon/actions/runs/46154524948) passed.
- [ ] Import with a named NMONVisualizer release and record version/screenshots.

Fixtures prove behavior for supplied layouts, not these live qualifications.
Keep site captures, host identities, configurations and credentials private.

## P1: long recording and performance

- [ ] Measure collector CPU, memory, latency and workload interference.
- [ ] Soak-test recording, gzip interruption, disk-full, hotplug and driver reload.
- [ ] Segment/index large files, range replay and chart downsampling.
- [ ] Persist panel/device preferences while retaining simple defaults.

## P2: extensions

- [x] Opt-in DCGM Tensor/FP activity, NVLink throughput and node/per-GPU views (fixtures).
- [x] Per-link NVLink throughput and error counters, session Xid events, and GPU metric subviews.
- [ ] Reproduce and root-cause the intermittent native segmentation fault in longer runs.
- [ ] Live advanced GPU qualification, MIG instances and additional GPU vendors.
- [ ] Site-qualified rail/plane labeling and richer congestion analysis.
- [ ] Stable remote sampling protocol for nodetools, keeping local xmon independent.
- [ ] Offline process analysis and cross-host reporting.

Close each item with implementation, regression tests, live evidence and
remaining limitations; update both languages together.

## 2026-11-29: general monitoring baseline audit

Compared against [nmon Linux](https://nmon.sourceforge.io/pmwiki.php),
[btm features](https://github.com/ClementTsang/bottom),
[btm disk columns](https://github.com/ClementTsang/bottom/blob/main/docs/content/configuration/config-file/disk-table.md),
and [btm process columns](https://github.com/ClementTsang/bottom/blob/main/docs/content/configuration/config-file/processes.md).
This is a source, view-mapping, and test audit, not a claim of full feature parity.
PSI and cgroups are additional modern Linux requirements, not features attributed to both comparators.

| Area | Current coverage | Outstanding | Priority |
|---|---|---|---|
| CPU | Per-logical-CPU busy; total and iowait collected; negative-zero root causes fixed | iowait not shown; separate user/system/nice/irq/softirq/steal not emitted; no aggregate/per-core switch | P0 |
| Scheduling | No dedicated collector | Load 1/5/15, running/blocked queues, context switches, forks, interrupts, uptime | P0 |
| Disk | Per-device read/write throughput and byte counters | Read/write IOPS, request size, completion latency, queue, busy; busy is not NVMe saturation | P0 |
| Filesystems | Not collected | Mount/device, total/used/available/percent, inodes; timeout isolation for remote mounts | P0 |
| OS network | Per-interface RX/TX bytes/rates and physical link status | Packets/errors/drops and packet rates; capacity/utilization; TCP retransmits must retain host scope | P0 |
| Processes | PID, name, user, CPU, RSS; state saved | State not displayed; missing memory percent, VIRT, swap, threads, CPU time, per-process I/O | P1 |
| Memory/paging | Capacity/cache/buffers, activity, swap, paging I/O and faults | Basic coverage completed; HugePages/THP and NUMA outstanding | Basic done; extensions P2 |
| Host resources | GPU clocks/temperatures do not cover host sensors | CPU frequency, CPU/board temperatures, host resource overview | P1 |
| Pressure/containers | Not collected | CPU/memory/I/O PSI, cgroup quotas/usage/OOM events | P1 |
| NFS | Not collected | Client/server operations and retransmits; enable for actual NFS use | P1 when used |

Process trees, search/filtering, and saved preferences are P2 interaction work.
Battery and AIX/POWER-specific data are outside the Linux server baseline.
Retain read-only process behavior; metric coverage does not require kill actions or full command-line reads.

Self-check: 85 Python tests (84 passed, one opt-in browser test skipped),
96 panel/subview canvas and decimal-format checks, and live CPU percentage-bound checks passed.
Short tests and CI do not replace soak recording, disk-full, hotplug/driver-reload,
known-load comparisons, or native crash root-cause validation.
The GPU/HWMP/SWMP, actual NMONVisualizer import, and long-term performance items above remain open.

## Background collection implementation status (supersedes collection gaps above)

- [x] Group selection, all/default/exclusions, headless recording, PID selection.
- [x] CPU states, scheduling, disk details, network packets/errors/drops/TCP/UDP.
- [x] Filesystem capacity/inodes, bounded queries and observation timestamps.
- [x] Generic process resource/state/I/O metrics independent of visible panels.
- [x] Asynchronous sensors/freshness, PSI, cgroup v2 and v1 own subset, NFS, NUMA/huge pages.
- [x] Selection/source/timing metadata, JSONL readback, HTML/NMON JSON export.
- [ ] Dedicated terminal views, filtering/search and saved preferences: deferred per user request.
- [ ] Effective ancestor cgroup limits/full v1 I/O; NFS operation names and per-mount RPC latency.
- [ ] Per-field expressions, rotation/indexing, large process-scale and soak validation.

See [background collection](COLLECTION.en.md). Existing GPU native-crash root-cause and HWMP/SWMP/soak qualifications remain open.
