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
Gb/s, OS networking to GB/s and disk throughput to MiB/s. Native metric
units and values remain unchanged.

[GPU coverage / 覆盖清单](GPU-COVERAGE.en.md): DCGM units, explicit profiling, node totals and remaining fields.

IB/RoCE curves show separate five-second rolling averages for RX and TX in Gb/s. Legends and plain summaries show the final point of each curve to one decimal place. Zoom changes the visible time span. Missing samples leave a gap and show `-` in the legend. Averaging starts fresh after a gap. Recordings and exports use the original samples. The logical view prioritizes active ports by reported link speed. Recordings retain all ports.

The Ethernet overview uses sysfs to select active hardware-backed Ethernet ports including RoCE-capable ports. The `Ethernet/OS` overview uses Linux netdev counters. Logical RDMA rates come from RDMA counters, and the physical view uses whole-port counters. These scopes may overlap, so xmon does not sum the views. The curve, legend and summary use the same five-second rolling averages for RX and TX, with one decimal place in GB/s. Older recordings without link metadata can still be replayed and report port status as unavailable.

The IB/RoCE chart and plain summary hide confirmed NVSwitch management bridge ports. Topology uses the PCI VPD `SW_MNG` marker or the device/subsystem tuple `15b3:1021/15b3:1113`, verified on two HGX B300 models. Interface names, link speed, and the ConnectX model alone do not identify the bridge. Ports without evidence remain visible. Topology and raw recordings retain the management devices and counters.

CPU collection preserves total and per-logical-CPU busy_pct/wait_pct. The CPU chart prefers per-logical-CPU busy_pct, each with its own 100% saturation scale. Values are not summed across cores; logical CPUs are not physical-core identities. Aggregate-only older recordings show CPU total.

Memory preserves /proc/meminfo semantics: Cache is Cached; SReclaimable is separate. Available differs from Free and overlapping fields must not be summed. Used remains MemTotal - MemAvailable. Activity includes Active/Inactive, Dirty/Writeback, Anon, Mapped, Shared, Slab, Reclaimable, SwapCached, and Committed/CommitLimit. Swap used is SwapTotal - SwapFree. pswpin/pswpout use the real system page size; pgpgin/pgpgout use KiB, converted to B before interval rates. pgfault/pgmajfault are events/s. Warmup, resets, and missing data do not become zero. Reference: [Linux proc](https://www.kernel.org/doc/html/v6.12/filesystems/proc.html).

CPU busy sums the non-idle/non-iowait components directly to avoid negative cancellation. Five-second means use stable summation over the current window without expired-sample residuals. True zero remains distinct from missing data.

See [background collection](COLLECTION.en.md) for optional sources, states, units, and formulas. Fields are additive under xmon/1. CPU time, I/O bytes, syscall bytes, and namespace scopes remain distinct. cgroup CPU 100% means one logical CPU and may exceed 100%.
