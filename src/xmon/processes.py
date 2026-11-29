"""Optional /proc process snapshots; never read command-line arguments."""
import os
from pathlib import Path
import pwd
from .core import Rates, metric, read


class Processes:
    def __init__(self, proc="/proc", hz=None, page_size=None, details=False, pids=()):
        self.proc = Path(proc)
        self.hz = hz or os.sysconf("SC_CLK_TCK")
        self.page_size = page_size or os.sysconf("SC_PAGE_SIZE")
        self.previous = {}
        self.details, self.io_rates = details, Rates()
        self.pids = set(pids) if pids else None

    def reset(self):
        self.previous.clear()
        self.io_rates = Rates()

    def collect(self, at):
        rows, current = [], {}
        self.io_rates.seen = set()
        total_memory = next((int(line.split()[1])*1024 for line in
            (read(self.proc / "meminfo") or "").splitlines() if line.startswith("MemTotal:")), None) if self.details else None
        for path in self.proc.glob("[0-9]*"):
            if self.pids is not None and int(path.name) not in self.pids:
                continue
            text = read(path / "stat")
            if not text:
                continue
            try:
                end = text.rindex(")")
                command = text[text.index("(")+1:end]
                fields = text[end+2:].split()
                pid, start = int(path.name), int(fields[19])
                ticks = int(fields[11]) + int(fields[12])
                rss = max(0, int(fields[21])) * self.page_size
                uid = path.stat().st_uid
                try:
                    user = pwd.getpwuid(uid).pw_name
                except KeyError:
                    user = str(uid)
            except (OSError, ValueError, IndexError):
                continue
            key = pid, start
            old = self.previous.get(key)
            cpu = None
            if old is not None and at > old[1] and ticks >= old[0]:
                cpu = (ticks-old[0])/self.hz/(at-old[1])*100
            current[key] = ticks, at
            row = dict(pid=pid, start_ticks=start, name=command, user=user,
                       cpu_pct=cpu, rss_bytes=rss, state=fields[0])
            if self.details:
                row.update(ppid=int(fields[1]), threads=int(fields[17]),
                           virtual_bytes=int(fields[20]), cpu_seconds=ticks/self.hz,
                           priority=int(fields[15]), nice=int(fields[16]),
                           memory_pct=rss/total_memory*100 if total_memory else None,
                           cpu_status="ok" if cpu is not None else "warmup" if old is None else "reset")
                status = {}
                for line in (read(path / "status") or "").splitlines():
                    parts = line.replace(":", "").split()
                    if len(parts) >= 2:
                        status[parts[0]] = parts[1]
                row["swap_bytes"] = int(status["VmSwap"])*1024 if "VmSwap" in status else None
                io = {}
                for line in (read(path / "io") or "").splitlines():
                    parts = line.replace(":", "").split()
                    if len(parts) == 2:
                        io[parts[0]] = int(parts[1])
                for name in ("read_bytes", "write_bytes", "rchar", "wchar", "syscr", "syscw"):
                    value = io.get(name)
                    rate, state = self.io_rates.rate((pid, start, name), value, at, key)
                    row[name], row[name + "_per_s"] = value, rate
                    row[name + "_status"] = state
                check = read(path / "stat")
                if not check or check[check.rindex(")")+2:].split()[19] != str(start):
                    continue
            rows.append(row)
        self.previous = current
        self.io_rates.retain(self.io_rates.seen)
        return rows


def process_panel(canvas, rect, sample, sort="cpu", offset=0, focus=False):
    x, y, width, height = rect
    canvas.box(rect, "Processes | C CPU / M memory", 1 if focus else 8)
    rows = sample.get("processes")
    if rows is None:
        canvas.put(x+2, y+2, "Not collected in this sample; enable t for live collection.", limit=max(0, width-4))
        return
    key = "cpu_pct" if sort == "cpu" else "rss_bytes"
    rows = sorted(rows, key=lambda row: (row.get(key) is not None, row.get(key) or 0), reverse=True)
    page = max(0, height-4)
    offset = max(0, min(offset, max(0, len(rows)-page)))
    canvas.put(x+2, y+1, f"{'PID':>7} {'USER':10} {'CPU%':>7} {'MiB':>9}  COMMAND", 8, max(0, width-4))
    for i, row in enumerate(rows[offset:offset+page], y+2):
        cpu = "-" if row["cpu_pct"] is None else f"{row['cpu_pct']:.1f}"
        text = f"{row['pid']:7d} {row['user'][:10]:10} {cpu:>7} {row['rss_bytes']/1024**2:9.1f}  {row['name']}"
        canvas.put(x+2, i, text, 0, max(0, width-4))
    canvas.put(x+2, y+height-2, f"{len(rows)} processes | 100% CPU = one core | arrows scroll", 8, max(0, width-4))


def process_metrics(rows):
    result = []
    fields = {
        "cpu_pct": "%", "rss_bytes": "B", "memory_pct": "%", "virtual_bytes": "B",
        "swap_bytes": "B", "threads": "threads", "cpu_seconds": "s",
        "ppid": "pid", "priority": "priority", "nice": "nice",
    }
    for process in rows:
        entity = f"{process['pid']}:{process['start_ticks']}"
        for name, unit in fields.items():
            row = metric("process", entity, name, process.get(name), unit,
                         status=process.get("cpu_status") if name == "cpu_pct" else None,
                         source="procfs process; 100% CPU = one logical CPU")
            row.update(process_name=process["name"], user=process["user"], process_state=process["state"])
            result.append(row)
        for state in ("R", "S", "D", "Z", "T"):
            result.append(metric("process", entity, "state_" + state,
                                 int(process["state"] == state), "bool", source="procfs process state"))
        for name in ("read_bytes", "write_bytes", "rchar", "wchar", "syscr", "syscw"):
            unit = "operations" if name in ("syscr", "syscw") else "B"
            result.append(metric("process", entity, name, process.get(name), unit,
                                 kind="counter", source="procfs io"))
            result.append(metric("process", entity, name + "_per_s", process.get(name + "_per_s"),
                                 unit + "/s", kind="rate", status=process.get(name + "_status"),
                                 source="procfs io; bytes and syscall bytes remain separate"))
    return result
