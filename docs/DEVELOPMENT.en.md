[中文（默认）](DEVELOPMENT.md)

# Development and acceptance

Runtime is Python 3.10+ standard library. Linux collectors are separate
from schema, recording, UI and export. Reuse measurement concepts from the
author's original gpumon, ibmon and spxmon-snapshot; this implementation
does not vendor dool, bottom or their source. nmon/bottom inform interaction
design. Optional driver tools supply readings, not system configuration.

Run:
```
PYTHONPATH=src python3 -m unittest discover -s tests -v
node tests/report_runtime.cjs examples/demo.html
git diff --check
```

Tests cover integer precision, actual elapsed time, reset/identity/gaps,
port 2, current-vs-pending firmware values, renamed HWMP PF/VF and independent
SWMP PF views, per-device counters, priority-5 PFC, NVML unsupported fields,
CPU/disk units, recording permissions, interrupted JSONL, export schemas,
HTML script safety, CLI help/debug, replay timing and real curses PTY cleanup.
Browser acceptance is opt-in via XMON_BROWSER_TEST=1 and Playwright; CI runs
this separately. Development dependencies are not runtime dependencies.

Live acceptance initially covers the development headnode's Linux resources,
ordinary mlx5 RDMA/RoCE counters, recording and offline paths. It has no GPU
driver. NVML and HWMP/SWMP are fixture-tested, not live-certified on GB300.
The headnode cannot resolve Chromium's download domain; local HTML JS logic
checks are not a substitute for the separate CI browser job.
NMON JSON contract tests do not certify every release of the external GUI.
Keep site recordings private; publish only explicitly synthetic examples.

Pending: live GPU and HWMP/SWMP workload validation, live DCGM Tensor/NVLink qualification, MIG instances, qualified rail/plane mapping,
remote orchestration and long-duration soak/performance acceptance.

UI acceptance additionally covers all fourteen independent visibility toggles,
GPU/VRAM/RDMA/power/Tensor/NVLink defaults, 80x24/120x30/160x48 pagination, plot bounds, fixed
GPU scales, eight colors, actual time windows, gaps and frozen chart endpoints.
Synthetic 8-GPU/8-port recordings and terminal-renderer SVG previews are in
examples/dashboard.jsonl.gz and docs/previews. Processes are opt-in and
tested for interval CPU, PID reuse, RSS units and memory sorting.

## Keep changes small and focused

- Limit each change to the user request and the work necessary to implement it.
  Discuss separate features, options, or interactions on their own.
- Reuse existing code and command entry points. Choose the simplest
  implementation that fully solves the reported problem.
- Before committing, check how each change serves the request and remove
  unrelated additions. For example, the pagination fix places a newly opened
  panel on the current page when possible. `--panels` only selects which panels to show.

## Architecture and extension workflow

Collectors (linux.py, gpu.py, rdma.py and topology.py) feed sampler.py.
core.py owns finite-value validation and identity-aware counter rates.
Optional processes.py reads interval CPU and RSS without process arguments.
recording.py persists the same snapshot shown by the UI. Replay must never
query live hardware. history.py owns time windows and visible-series models;
canvas.py/charts.py draw terminal cells and axes, dashboard.py owns independent
toggles/focus/pagination and ui.py handles curses. export.py/report.html produce
analysis views; they never replace native status/source/topology records.

When adding a metric, establish source, unit, scope, cumulative/gauge semantics
and unsupported behavior first. Keep device differences in collectors, not UI.
Subtract integer counters before converting units. Cover warmup, missing
fields/devices, identity changes, resets and reboot. Add fixture contracts and
separate live evidence when hardware is available. Update both language
versions and version the schema when meaning changes.

UI visibility normally does not change recorded data; optional process
collection follows its panel by default; explicit --collect processes enables independent background collection. Default GPU/VRAM/RDMA/power/Tensor/NVLink
plots and all fourteen independent toggles are required. Do not revert to a
flat metric dump or relative per-row sparklines. Test 8 GPUs/8 ports at
80x24, 120x40 and 160x48, all panels hidden, pagination, expansion, freeze,
zoom, gaps, scales and legends. Generate previews with
`PYTHONPATH=src python3 examples/gallery.py`; these use real terminal cells,
not a separate design mockup.

Help acceptance covers every parser's debug option, final Examples section
and parseable examples. CI tests Python 3.10, 3.12 and 3.14 and a separate
opt-in browser job. Development/browser dependencies stay outside runtime.

Every change updates bilingual docs, regression tests and evidence.
Distinguish implemented, fixture-tested, live-tested and long-duration /
performance accepted. Never mark unfinished acceptance complete. Keep site
captures private and publish only synthetic examples. See ROADMAP.en.md for
current priorities and hardware acceptance still required.

Advanced GPU contract: read [GPU coverage](GPU-COVERAGE.en.md). GPU collection reads profiling counters from an existing DCGM host engine by default. --no-gpu-advanced disables it. Visibility toggles are independent of collection. Test per-GPU identity, separate TX/RX totals, missing inventory, stale data, owned-process cleanup and all fourteen toggles.

Wide layouts show at most six panels per page. The default top row is GPU utilization, used VRAM and power. The bottom row is IB/RoCE, Tensor activity and NVLink. Opening a panel fills the active page when there is room and advances to the next page when full. Hiding a panel leaves other pages intact. Use Enter to expand explicitly. Test keyboard-driven models and rendered frames.

Initial code `5862446`: [CI](https://github.com/junli-nv/xmon/actions/runs/46154524948) passed Python 3.10/3.12/3.14 and real Chromium. Wheel, synthetic exports and two final headnode samples passed. The six-tile follow-up passed 44 local tests with one browser skip. Live GPU/HWMP/SWMP workload qualification remains pending.

Hardware recheck on 2026-11-28 covered HGX390, HGX391, HGX410, HGX531, and HGX582.
HGX390 live samples populated the discovered GPU charts and all GPU metric subviews. Inactive links had no rates.
The four sampled systems each reported 8 GPUs and 144 NVLinks. Both models returned payload and raw directional rates.
Per-GPU error totals contain only complete sums of the same error type.
Xid subscription succeeded, with no live events observed. Synthetic events cover counting and code recording.
A native Python crash on HGX390 surfaced during a ctypes allocation in default mode. Another crash on HGX474 with DCGM enabled
pointed to NVML field array construction in the Python stack. Field queries now reuse a cleared buffer for each batch size and treat unwritten outputs as missing.
The revised version completed five PTY starts and 28 samples per host on HGX390, HGX474, HGX531 and HGX600 without a crash.
HGX390 and HGX531 used default mode. HGX474 and HGX600 used DCGM. Short comparison runs passed with both versions, so the native crash root cause remains open.
