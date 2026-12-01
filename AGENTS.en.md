[中文（默认）](AGENTS.md)

# xmon development rules

Use Bash. Keep runtime dependencies optional or standard-library only.
Do not couple collection to BCM, inventory, nodetools, a database or a service.
Read docs/METRICS.md before modifying collectors.
All default collection is read-only: no MST startup, configuration changes,
counter resets, generated traffic, process termination or launches of profiler workloads.
Separate collectors, rate calculations, recording, UI and exporters.
The UI and recording consume the same snapshot. Use monotonic time for rates.
Keep exact integer cumulative counters; distinguish reset, warmup, missing and zero.
Preserve stable GPU UUID and observed PCI/PF/VF/port/GID identities.
Never infer HWMP/SWMP from names, GPU models or VF presence. Never substitute
Next Boot for Current. Do not add PF/VF/physical or per-priority observations.
Every public parser supports -x/--debug and help ends with runnable Examples.
Debug goes to stderr. Test behavior, units, gaps, failure isolation and cleanup.
Native data is schema-versioned JSONL, optionally gzip; private and exclusive.
No credentials, inventory, site recordings or host identifiers in committed demos.
Use synthetic examples. Include provenance links and explicit validation limits.
Run PYTHONPATH=src python3 -m unittest discover -s tests -v and git diff --check.
Use junli-nv <junliz@nvidia.com> as the Git commit author.

The default UI is GPU utilization + GPU memory + IB/RoCE + GPU power + Tensor activity + NVLink time plots.
All fourteen panels, including GPU/VRAM/RDMA and processes, toggle independently.
Do not regress to a flat metric table or per-row relative sparklines.
Test small-screen layout, shared axes, units, time windows, gaps and legends.
Process display is read-only and opt-in; never inspect command-line arguments.

Advanced GPU contract: read [GPU coverage](docs/GPU-COVERAGE.en.md). GPU collection reads profiling counters from an existing DCGM host engine by default. --no-gpu-advanced disables it. Visibility toggles are independent of collection. Test per-GPU identity, separate TX/RX totals, missing inventory, stale data, owned-process cleanup and all fourteen toggles.

Wide layouts show at most six panels per page. The default top row is GPU utilization, used VRAM and power. The bottom row is IB/RoCE, Tensor activity and NVLink. Opening a panel fills the active page when there is room and advances to the next page when full. Hiding a panel leaves other pages intact. Use Enter to expand explicitly. Test keyboard-driven models and rendered frames.
