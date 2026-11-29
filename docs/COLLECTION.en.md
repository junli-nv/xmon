# Selectable background collection

[中文](COLLECTION.md) · [Usage](../README.en.md) · [Metric semantics](METRICS.en.md)

Collection is independent of visible panels. New metrics enter recordings and exports without new panels.
Omitting `--collect` preserves legacy behavior; explicit selections enable detailed metrics.

```bash
./xmon --list-collectors
./xmon --headless --collect cpu,memory,system,disk,network,filesystem,pressure --interval 2 --count 300 --save host.jsonl.gz
./xmon --headless --collect system,processes --pid 1234 --pid 5678 --interval 2 --save tasks.jsonl.gz
./xmon --headless --collect all,-gpu,-rdma --pid 1234 --interval 2 --save detailed.jsonl.gz
./xmon --headless --collect cgroup --cgroup /sys/fs/cgroup/example.slice --save cgroup.jsonl.gz
```

`default` expands to the six base groups, `all` selects every group, and `-name` removes a group in order.
`--headless` requires `--save`, creates no display/history, and does not daemonize.
Graceful SIGINT/SIGTERM closes the recording. Files remain private and refuse overwrite.
Repeat `--pid` with explicit `processes` selection; without it, all visible processes are collected.

| Group | Data |
|---|---|
| cpu | Aggregate/per-logical-CPU busy, iowait, user/nice/system/idle/irq/softirq/steal, raw ticks |
| memory | Capacity/cache/activity, swap, paging/faults, HugePages/THP, page tables, kernel stacks |
| system | Load, running/blocked queues, tasks, context switches, interrupts, forks, uptime, host metadata |
| disk | Bytes, IOPS, merges, completion latency, request size, in-flight, queue, busy, optional discard/flush |
| network | RX/TX, packets, errors/drops, capacity/directional utilization, MTU/duplex, TCP/UDP |
| filesystem | Mount identity, total/used/free/available/reserved, utilization, inodes, read-only status |
| processes | Identity/state, CPU/RSS/VIRT/swap/memory percent, threads, CPU time, I/O |
| sensors | CPU frequency, temperatures/critical limits, fans, voltage, power |
| pressure | CPU/memory/I/O PSI some/full, avg10/60/300, cumulative/interval stalls |
| cgroup | v2 usage/local limits, throttling, OOM/PID events, I/O; v1 own-membership subset |
| nfs | Client/server RPC, retransmits and kernel protocol operation indices |
| numa | Per-node memory/huge pages, hits/misses and local/remote allocation |
| gpu / rdma | Existing GPU and IB/RoCE collection; all never enables profiling implicitly |

JSONL preserves collection_profile, collection_metadata, integer counters, and source states.
Processes also produce generic process metrics, available to HTML/NMON JSON export.
Missing or inaccessible values never become zero. Warmup, reset, and unlimited have distinct states; available describes source coverage.

## States, formulas, and boundaries

- Slow sensors start an asynchronous batch about every five seconds. Cached/stale values retain observed_monotonic. Filesystem queries are isolated and bounded; incomplete mounts are reported in issues.
- Per-collector duration is in collection_metadata.collector_seconds. Rates use actual elapsed time.
- All-process detail can be large; select PIDs/groups. HTML retains its decoded 32 MiB/25,000-sample limit. Use JSONL or streaming NMON JSON for large recordings.
- Busy is not NVMe saturation. Await is completion-time delta/completion count; request size is byte delta/completion count. No completed I/O means missing latency.
- Filesystem used_pct=used/(used+available); reserved space is separate. Mounts, RAID/member devices, and interfaces/bonds are not automatically summed.
- System CPU PSI full is undefined and omitted; some/full are not summed.
- cgroup v2 quotas are local, not the strictest ancestor limits. v1 is an own-membership subset; explicit paths require v2.
- NFS keeps raw operation indices; cross-kernel name mapping and per-mount RPC latency remain unimplemented.
- Per-field selection expressions, recording rotation/indexing, and long-run resource-bound validation remain open.

References: [disk counters](https://docs.kernel.org/admin-guide/iostats.html), [PSI](https://docs.kernel.org/accounting/psi.html), [cgroup v2](https://docs.kernel.org/admin-guide/cgroup-v2.html).

## Visualizing recordings

Headless mode writes the same standard JSONL/gzip recordings:

```bash
./xmon replay host.jsonl.gz --panels cpu,memory,disk,network
./xmon export host.jsonl.gz -o host-report.html
```

Replay uses existing terminal panels. Open the exported HTML in a browser to select metrics, entities and time ranges, including recorded IOPS, PSI and cgroup fields without dedicated terminal panels. The HTML size limits above still apply; NMON JSON supports external analysis.
