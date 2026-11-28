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
