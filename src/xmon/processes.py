"""Optional /proc process snapshots; never read command-line arguments."""
import os
from pathlib import Path
import pwd
from .core import read


class Processes:
    def __init__(self, proc="/proc", hz=None, page_size=None):
        self.proc = Path(proc)
        self.hz = hz or os.sysconf("SC_CLK_TCK")
        self.page_size = page_size or os.sysconf("SC_PAGE_SIZE")
        self.previous = {}

    def reset(self):
        self.previous.clear()

    def collect(self, at):
        rows, current = [], {}
        for path in self.proc.glob("[0-9]*"):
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
            rows.append(dict(pid=pid, start_ticks=start, name=command, user=user,
                             cpu_pct=cpu, rss_bytes=rss, state=fields[0]))
        self.previous = current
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
