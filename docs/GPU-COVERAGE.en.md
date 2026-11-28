# GPU metric coverage and acceptance

[中文（默认）](GPU-COVERAGE.md) · [Usage](../README.en.md)

This compares the original gpumon. Implemented means software and fixture
coverage, not GB300 hardware certification. The headnode has no GPU driver.

| gpumon metric | Source / xmon metric | Status |
|---|---|---|
| name | NVML name in source | Implemented |
| pci_busid | Explicit GPU PCI identity | Pending |
| sm_clock / memory_clock | NVML, MHz | Recorded/exported |
| gpu_temp | NVML temperature, C; h panel | Implemented |
| memory_temp | Never substitute core temperature | Pending |
| enforced_power_limit / power_usage | NVML, W; w panel plots power | Implemented |
| gpu_utilization | gpu_busy, %; g panel | Implemented |
| mem_copy_utilization | memory_busy, %, not capacity percentage | Implemented |
| fb_total / free / used | NVML, B; v panel plots used GiB | Implemented |
| Total Tensor activity | DCGM 1004 tensor_active, %; e panel | Explicit advanced mode |
| tensor_imma_active / tensor_hmma_active | DCGM 1013 / 1014, % | Explicit advanced mode |
| fp64_active / fp32_active | DCGM 1006 / 1007, % | Explicit advanced mode |
| NVLink bandwidth | DCGM 1011 / 1012 nvlink_tx / rx, B/s; l panel | Explicit advanced mode |
| Legacy nvlink_bandwidth_total / throughput_total | Do not guess units or alias to 1011/1012 | Not reused |
| NVLink error counters | Must validate generation and scope | Pending |
| ECC volatile SBE / DBE | NVML ecc_corrected / uncorrected, cumulative events | Implemented |
| ECC aggregate SBE / DBE | NVML corresponding _aggregate metrics | Implemented |
| xid_errors | Event source and semantics | Pending |

Existing dcgmi and host engine are required. Three persistent clients isolate
Tensor total, NVLink, and optional Tensor/FP watch failures. Optional failures
must not remove basic NVML data or primary charts. No service, engine,
diagnostic or workload is started. Only owned clients are terminated on exit.

Discovery maps full GPU UUIDs, never assumes DCGM IDs equal NVML indices.
Activity fractions become percent; NVLink 1011/1012 already report B/s and
must not be differentiated again. N/A cannot identify the exact cause
(permission, warmup or unsupported). Samples expire after three seconds.
Profiling is off by default; visibility toggles are not collection consent.

Per-GPU values and separate node RX/TX totals are recorded. Missing devices or
failed enumeration make affected totals null; disappearing GPUs cannot silently
reduce the node total. Never add TX and RX. Plot GB/s rather than inventing a
percentage without verified effective link capacity.

## Official references

- [DCGM dmon](https://docs.nvidia.com/datacenter/dcgm/latest/reference/command-line-reference/dcgmi/dcgmi-dmon.html)
- [Field definitions](https://docs.nvidia.com/datacenter/dcgm/latest/dcgm-api/dcgm-api-field-ids.html)
- [Semantics](https://docs.nvidia.com/datacenter/dcgm/latest/user-guide/feature-overview.html)
- [GPU identity](https://docs.nvidia.com/datacenter/dcgm/latest/learn/core-services/entities-and-groups.html)
