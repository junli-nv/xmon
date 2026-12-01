# GPU metric coverage and acceptance

[中文（默认）](GPU-COVERAGE.md) · [Usage](../README.en.md)

This compares the original gpumon. Implemented means software and fixture
coverage, not GB300 hardware certification. The headnode has no GPU driver.

| gpumon metric | Source / xmon metric | Status |
|---|---|---|
| name | NVML name in source | Implemented |
| pci_busid | NVML PCI BDF, recorded in `gpu_devices` by GPU UUID | Collected |
| sm_clock / memory_clock | NVML, MHz | Press `f` for per-GPU SM clock charts; both are recorded and exported |
| gpu_temp | NVML temperature, C; h panel | Implemented |
| memory_temp | NVML memory temperature field 82, °C | Recorded and exported |
| enforced_power_limit / power_usage | NVML, W; w panel plots power | Implemented |
| gpu_utilization | gpu_busy, %; g panel | Implemented |
| mem_copy_utilization | memory_busy, %, not capacity percentage | Implemented |
| fb_total / free / used | NVML, B; v panel plots used GiB | Implemented |
| Total Tensor activity | DCGM 1004 tensor_active, %; e panel | Advanced collection by default |
| tensor_imma_active / tensor_hmma_active | DCGM 1013 / 1014, % | Advanced collection by default |
| fp64_active / fp32_active | DCGM 1006 / 1007, % | Advanced collection by default |
| NVLink bandwidth | NVML 141 / 140 raw aggregate counter deltas with optional DCGM 1011 / 1012 fallback | Collected by default; l panel |
| Legacy NVLink total fields | Explicit payload and raw RX/TX counters and rates with separate names | Use `--nvlink-details` |
| NVLink error counters | NVML per-link counters; complete per-GPU sums per error type; `b` plots per-link RX errors | Verified on HGX B300 |
| ECC volatile SBE / DBE | NVML ecc_corrected / uncorrected, cumulative events | Implemented |
| ECC aggregate SBE / DBE | NVML corresponding _aggregate metrics | Implemented |
| xid_errors | NVML session events and per-GPU counts; `j` panel | Subscription verified; no live Xid observed |

Existing dcgmi and host engine are required. Three persistent clients isolate
Tensor total, NVLink, and optional Tensor/FP watch failures. Optional failures
must not remove basic NVML data or primary charts. No service, engine,
diagnostic or workload is started. Only owned clients are terminated on exit.

Discovery maps full GPU UUIDs, never assumes DCGM IDs equal NVML indices.
Activity fractions become percent; NVLink 1011/1012 already report B/s and
must not be differentiated again. N/A cannot identify the exact cause
(permission, warmup or unsupported). Samples expire after three seconds.
GPU collection enables profiling by default. Use `--no-gpu-advanced` to disable it.
Panel visibility is independent of the collection setting.

Per-GPU values and separate node RX/TX totals are recorded. Missing devices or
failed enumeration make affected totals null; disappearing GPUs cannot silently
reduce the node total. Never add TX and RX. Plot GB/s rather than inventing a
percentage without verified effective link capacity.

## Official references

- [DCGM dmon](https://docs.nvidia.com/datacenter/dcgm/latest/reference/command-line-reference/dcgmi/dcgmi-dmon.html)
- [Field definitions](https://docs.nvidia.com/datacenter/dcgm/latest/dcgm-api/dcgm-api-field-ids.html)
- [Semantics](https://docs.nvidia.com/datacenter/dcgm/latest/user-guide/feature-overview.html)
- [GPU identity](https://docs.nvidia.com/datacenter/dcgm/latest/learn/core-services/entities-and-groups.html)

NVML 141/140 are cumulative raw KiB counters, including protocol overhead. Rates are computed from deltas and elapsed monotonic time. Baseline and reset samples are missing rather than zero.
