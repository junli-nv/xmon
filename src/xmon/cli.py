"""xmon command line: local live collection, replay and offline exports."""
import argparse
from contextlib import ExitStack
import math
import re
import sys
import signal
import threading
import time
from . import __version__
from .selection import BASE, COLLECTIONS, collection_list
from .recording import private_output, samples, write_sample
from .ui import Display, HeadlessDisplay
from .history import DEFAULT, DEFAULT_WINDOW, HISTORY_SECONDS, MIN_WINDOW, PANELS


def positive(value):
    result = float(value)
    if not math.isfinite(result) or result <= 0:
        raise argparse.ArgumentTypeError("must be finite and positive")
    return result


def time_window(value):
    match = re.fullmatch(r"([0-9]{1,3})([sm]?)", value)
    if match:
        amount, unit = match.groups()
        seconds = int(amount) * (60 if unit == "m" else 1)
        if MIN_WINDOW <= seconds <= HISTORY_SECONDS:
            return seconds
    raise argparse.ArgumentTypeError(
        f"expected a window of {MIN_WINDOW}s to {HISTORY_SECONDS}s (e.g. 90s or 5m)")


def panel_list(value):
    names = [name.strip() for name in value.split(",") if name.strip()]
    unknown = set(names) - PANELS.keys()
    if unknown:
        raise argparse.ArgumentTypeError("unknown panels: " + ", ".join(sorted(unknown)))
    return names


def debug_flag(parser):
    parser.add_argument("-x", "--debug", action="store_true", default=argparse.SUPPRESS,
                        help="show execution diagnostics on stderr")


def parser():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Examples\n  xmon\n  xmon --window 5m\n  xmon --save run.jsonl.gz\n  xmon --gpu-advanced --panels gpu,vram,rdma,power,temperature,tensor,nvlink\n  xmon --panels gpu,vram,rdma,top\n  xmon --panels gpu,clock\n  xmon -x --interval 2 --count 300 --save run.jsonl\n  xmon --list-collectors\n  xmon --headless --collect all,-gpu,-rdma --interval 2 --count 300 --save host.jsonl.gz\n  xmon replay run.jsonl\n  xmon export run.jsonl -o report.html")
    debug_flag(p)
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument("--interval", type=positive, default=1, help="seconds between samples (default 1)")
    p.add_argument("--window", type=time_window, default=DEFAULT_WINDOW,
                   help=f"initial trend window (e.g. 5m; default {DEFAULT_WINDOW}s)")
    p.add_argument("--count", type=int, help="stop after this many samples")
    p.add_argument("--save", help="record JSONL or .jsonl.gz; refuse overwrite")
    p.add_argument("--plain", action="store_true", help="plain text instead of interactive screen")
    p.add_argument("--panels", type=panel_list, default=list(DEFAULT),
                   help="visible panels: gpu,vram,rdma,power,temperature,clock,tensor,nvlink,cpu,memory,network,disk,top,errors")
    p.add_argument("--collect", type=collection_list,
                   help="comma-separated collectors; default/all and -name exclusions supported")
    p.add_argument("--list-collectors", action="store_true", help="list selectable collectors without hardware access")
    p.add_argument("--cgroup", action="append", default=[], help="selected cgroup v2 path; repeatable")
    p.add_argument("--pid", action="append", type=int, default=[], help="record selected PID; repeatable, requires processes")
    p.add_argument("--headless", action="store_true", help="record without display; requires --save")
    p.add_argument("--nvlink-details", action="store_true",
                   help="collect per-link throughput and error counters even when the detail views are hidden")
    p.add_argument("--gpu-advanced", action="store_true",
                   help="opt in to DCGM Tensor/NVLink profiling; requires existing host engine")
    sub = p.add_subparsers(dest="action")
    replay = sub.add_parser("replay", description="Replay a recording without accessing hardware.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Examples\n  xmon replay run.jsonl\n  xmon replay run.jsonl.gz --speed 10 -x\n  xmon replay run.jsonl --window 5m --plain")
    debug_flag(replay)
    replay.add_argument("file")
    replay.add_argument("--panels", type=panel_list, default=argparse.SUPPRESS,
                        help="initial visible panels; same names as live mode")
    replay.add_argument("--window", type=time_window, default=argparse.SUPPRESS,
                        help="initial trend window (e.g. 5m)")
    replay.add_argument("--speed", type=positive, default=1, help="playback speed multiplier")
    replay.add_argument("--plain", action="store_true", default=argparse.SUPPRESS)
    export = sub.add_parser("export", description="Create a self-contained HTML report or NMON Visualizer JSON.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Examples\n  xmon export run.jsonl -o report.html\n  xmon export run.jsonl.gz --format nmon -o report.json -x")
    debug_flag(export)
    export.add_argument("file")
    export.add_argument("-o", "--output", required=True)
    export.add_argument("--format", choices=("html", "nmon"), default="html")
    topology = sub.add_parser("topology", description="Inspect observed PCI/PF/VF/GID associations.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Examples\n  xmon topology\n  xmon topology --probe -x")
    debug_flag(topology)
    topology.add_argument("--probe", action="store_true", help="also read current firmware configuration with mlxconfig")
    return p


def main(argv=None):
    p = parser()
    args = p.parse_args(argv)
    debug = getattr(args, "debug", False)
    if args.count is not None and args.count < 1:
        p.error("--count must be positive")
    if args.action and args.save:
        p.error("--save is only valid for live collection")
    if args.action and (args.collect is not None or args.headless or args.cgroup or args.pid or args.list_collectors):
        p.error("collection options are only valid in live mode")
    if args.list_collectors:
        print("\n".join(name + (" (default)" if name in BASE else "") for name in COLLECTIONS))
        return 0
    if args.headless and not args.save:
        p.error("--headless requires --save")
    selected = set(BASE if args.collect is None else args.collect)
    if args.pid and ("processes" not in selected or any(pid <= 0 for pid in args.pid)):
        p.error("--pid requires positive PIDs and the processes collector")
    if args.cgroup and "cgroup" not in selected:
        p.error("--cgroup requires selecting the cgroup collector")
    if (args.gpu_advanced or args.nvlink_details) and "gpu" not in selected:
        p.error("GPU options require selecting the gpu collector")
    try:
        if args.action == "topology":
            import json
            from .topology import discover
            result = discover(probe=args.probe)
            print(json.dumps(result, indent=2))
            if debug:
                print(f"[xmon:topology] devices={len(result['devices'])} probe={args.probe}", file=sys.stderr)
            return 0
        if args.action == "export":
            from . import export
            count = getattr(export, args.format)(args.file, args.output)
            print(f"Exported {count} samples to {args.output}")
            if debug:
                print(f"[xmon:export] format={args.format} samples={count}", file=sys.stderr)
            return 0
        with ExitStack() as stack:
            output = stack.enter_context(private_output(args.save)) if args.save else None
            if args.headless and threading.current_thread() is threading.main_thread():
                def stop_recording(signum, frame):
                    raise KeyboardInterrupt
                previous_handler = signal.signal(signal.SIGTERM, stop_recording)
                stack.callback(signal.signal, signal.SIGTERM, previous_handler)
            display = HeadlessDisplay() if args.headless else Display(args.plain, panels=args.panels, window=args.window)
            stack.callback(display.close)
            if args.action == "replay":
                iterator = iter(samples(args.file))
                sampler = None
            else:
                from .sampler import Sampler
                sampler = Sampler(debug=debug, collect=args.collect, cgroup_paths=args.cgroup, process_ids=args.pid)
                sampler.gpu_advanced = args.gpu_advanced
                stack.callback(sampler.close)
                def collect():
                    sampler.processes_enabled = display.wants_processes
                    if sampler.gpu is not None:
                        sampler.gpu.nvlink_details = args.nvlink_details or display.wants_nvlink_details
                    return sampler.sample()
                iterator = iter(collect, None)
            due, shown, previous = time.monotonic(), 0, None
            for sample in iterator:
                if sampler is None:
                    from datetime import datetime
                    stamp = datetime.fromisoformat(sample["timestamp"]).timestamp()
                    if previous is not None and not display.wait(max(0, stamp - previous) / args.speed):
                        break
                    previous = stamp
                if sampler and sample["collection_seconds"] > args.interval:
                    sample["issues"].append("collection exceeded requested interval; rates use actual elapsed time")
                if output is not None:
                    write_sample(output, sample)
                display.show(sample)
                shown += 1
                if debug:
                    print(f"[xmon:{args.action or 'live'}] sample={shown} metrics={len(sample['metrics'])} issues={len(sample.get('issues', []))}", file=sys.stderr, flush=True)
                if args.count and shown >= args.count:
                    break
                if sampler:
                    due = max(due + args.interval, time.monotonic())
                    delay = due - time.monotonic()
                else:
                    continue
                if not display.wait(delay):
                    break
            if not shown:
                raise ValueError("recording has no complete samples")
        return 0
    except KeyboardInterrupt:
        return 0
    except BrokenPipeError:
        return 0
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        print(f"xmon: {exc}", file=sys.stderr)
        return 2
