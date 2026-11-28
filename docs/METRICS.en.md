[中文（默认）](METRICS.md)

# Metric semantics

Native `xmon/1` samples contain UTC wall time, monotonic collection start,
boot ID, sequence, duration, metrics, issues and observed topology.
A metric has group/entity/name/unit, value, status, kind and source.
Zero is valid; missing values are JSON null. Integer counters retain their
precision before subtraction, including values above 2^53.

Rates use actual monotonic elapsed time. Decreases, identity changes,
missing readings and device disappearance invalidate baselines.
Statuses distinguish ok, warmup, reset, inactive and unavailable.
No guessed wrap correction is applied. Extended counters are preferred;
switching a counter source also invalidates that field's baseline.

CPU busy excludes idle and iowait; guest time is not counted twice.
RAM used is MemTotal minus MemAvailable. Disk sectors are 512 bytes.
OS netdev traffic includes IP, bonds and virtual interfaces, not just RDMA.

NVML gpu_busy means time with kernels executing, not SM occupancy, Tensor
utilization or achieved FLOPS. memory_busy is memory access activity,
not capacity used. Power converts mW to W; PCIe retains NVML KB/s units.
ECC values are volatile cumulative totals, not newly detected errors.
Unsupported fields remain unavailable. MIG-instance enumeration is not
implemented; unsupported MIG queries do not become zero.

RDMA data counters count groups of four octets. Rates multiply by four.
RX/TX percentages use each direction's speed, not their sum. Port traffic
is not necessarily RDMA-exclusive application bytes. port_xmit_wait remains
ticks/ticks per second, not an invented percentage.
Physical ethtool traffic is separately labeled. mlx5 priority pause duration
uses microseconds: duration/s / 10000 gives that priority/direction's percent.
Do not sum these percentages. Other drivers' duration units are not assumed.
Nonzero lifetime errors, PFC, ECN or CNP do not prove a current hardware fault.

## Multiplane observations

Logical endpoints, VF/PF PCI relationships, GID netdevs and physical PF links
are separate views. Physical PFs are enumerated even without an RDMA-device
entry. Device-level hw_counters are collected once at device scope.
VFs and representors are not physical views. PF/VF/physical observations
are never automatically added. Physical utilization uses physical netdev
speed, not a logical VF's aggregate speed. Physical link speed/state changes
invalidate baselines.

mlxconfig detection requires explicit Default/Current/Next Boot columns.
Positive current NUM_OF_PLANES_P1 plus active LAG_RESOURCE_ALLOCATION provide
HWPLB evidence. Pending values alone do not. Split PFs alone do not prove
SWMP versus uniplane or ordinary SR-IOV. No rail/plane index is guessed from
names or PCI function ordering. Cabling-qualified topology, configuration
changes and live per-plane hardware validation remain separate acceptance.

## References

- [NVML utilization](https://docs.nvidia.com/deploy/nvml-api/latest/api/structnvmlUtilization__t.html)
- [DOCA counters](https://networking-docs.nvidia.com/doca/archive/2-8-0/nvidia-doca-telemetry-service-guide)
- [Spectrum-X modes](https://docs.nvidia.com/networking/display/kubernetes26100/spectrum-x/spectrum-x-configuration.html)
- [mlxconfig current values](https://networking-docs.nvidia.com/mftswum/4.38.0/mlxconfig-changing-device-configuration-tool)
- [NMONVisualizer JSON](https://nmonvisualizer.github.io/nmonvisualizer/json.html)

Optional process snapshots identify PID and start time and preserve interval
CPU percentage and RSS without process arguments. CPU 100% means one core;
warmup and PID reuse are missing values. Charts convert VRAM to GiB, RDMA to
Gb/s, OS networking to Mb/s and disk throughput to MiB/s. Native metric
units and values remain unchanged.

[GPU coverage / 覆盖清单](GPU-COVERAGE.en.md): DCGM units, explicit profiling, node totals and remaining fields.

IB/RoCE axes and all port legends consistently use Gb/s with one shared window scale across ports and RX/TX. Small nonzero rates use plain decimals such as 0.00002, never scientific notation or misleading 0.0. Logical/physical views, paging, freeze and replay agree; native rates remain B/s.
