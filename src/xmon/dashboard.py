"""Composable nmon-style visibility and btm-style time plots."""
from collections import defaultdict
from .canvas import Canvas
from .charts import chart, legend
from .history import DEFAULT, KEYS, PANELS, History, layout
from .processes import process_panel


class Dashboard:
    def __init__(self, panels=None):
        self.enabled = set(DEFAULT if panels is None else panels)
        self.history = History()
        self.sample = None
        self.page, self.focus, self.expanded = 0, "gpu", None
        self.device_page = defaultdict(int)
        self.window, self.scope = 60, "logical"
        self.nvlink_mode = "node"
        self.frozen_end, self.help = None, False
        self.sort, self.process_offset = "cpu", 0
        self.width, self.height = 120, 40

    def update(self, sample):
        self.history.update(sample)
        if self.frozen_end is None:
            self.sample = sample

    def panels(self):
        return layout(self.enabled, self.width, self.height, self.page, self.expanded)

    def reveal(self):
        self.expanded = None
        _, pages, _ = self.panels()
        for page in range(pages):
            visible, _, _ = layout(self.enabled, self.width, self.height, page)
            if self.focus in [panel for panel, _ in visible]:
                self.page = page
                break

    def key(self, key):
        if key == "q":
            return False
        if key in KEYS:
            panel = KEYS[key]
            if panel in self.enabled:
                self.enabled.remove(panel)
                if self.focus == panel:
                    self.focus = next((p for p in PANELS if p in self.enabled), None)
            else:
                self.enabled.add(panel)
                self.focus = panel
            self.reveal()
        elif key == "a":
            self.enabled, self.focus, self.page, self.expanded = set(DEFAULT), "gpu", 0, None
        elif key == "TAB":
            visible = [p for p in PANELS if p in self.enabled] if self.expanded else [p for p, _ in self.panels()[0]]
            if visible:
                self.focus = visible[(visible.index(self.focus)+1) % len(visible)] if self.focus in visible else visible[0]
                if self.expanded:
                    self.expanded = self.focus
        elif key == "ENTER":
            if self.focus in self.enabled:
                self.expanded = None if self.expanded else self.focus
        elif key in ("PGDN", "PGUP"):
            self.expanded = None
            self.page += 1 if key == "PGDN" else -1
            visible, _, self.page = self.panels()
            self.focus = visible[0][0] if visible else None
        elif key in ("[", "]"):
            self.device_page[self.focus] += 1 if key == "]" else -1
        elif key in ("+", "="):
            self.window = max(10, self.window//2)
        elif key == "-":
            self.window = min(600, self.window*2)
        elif key == "b":
            self.nvlink_mode = "gpu" if self.nvlink_mode == "node" else "node"
        elif key == "p":
            self.scope = "physical" if self.scope == "logical" else "logical"
        elif key == " ":
            self.frozen_end = self.history.end if self.frozen_end is None else None
        elif key == "?":
            self.help = not self.help
        elif key in ("C", "M"):
            self.sort, self.process_offset = ("cpu" if key == "C" else "memory"), 0
        elif key in ("UP", "DOWN"):
            self.process_offset = max(0, self.process_offset + (1 if key == "DOWN" else -1))
        return True

    def frame(self, width=120, height=40):
        self.width, self.height = width, height
        canvas = Canvas(width, height)
        sample = self.sample or {}
        stamp = sample.get("timestamp", "waiting")
        host = sample.get("hostname", "localhost")
        mode = "FROZEN (recording continues)" if self.frozen_end is not None else "LIVE / REPLAY"
        canvas.put(0, 0, f" xmon  {host}  |  {stamp}  |  {mode}", 1, width-1)
        x = 1
        for key, panel in KEYS.items():
            text = f"{key}:{dict(temperature='TEMP', memory='RAM', network='NET', power='W', tensor='TEN', nvlink='NVL').get(panel, panel.upper())} "
            canvas.put(x, 1, text, 1 if panel in self.enabled else 8, max(0, width-x))
            x += len(text)
        visible, pages, self.page = self.panels()
        if self.focus not in [panel for panel, _ in visible]:
            self.focus = visible[0][0] if visible else None
        if width < 40 or height < 12:
            canvas.put(1, 3, "Terminal too small; use at least 80x24.", limit=max(0, width-2))
            return canvas
        for panel, rect in visible:
            if panel == "top":
                process_panel(canvas, rect, sample, self.sort, self.process_offset, self.focus == panel)
            else:
                chart(canvas, panel, rect, self.history, self.window, self.frozen_end,
                      self.device_page[panel], self.focus == panel, self.scope, self.nvlink_mode)
        if not visible:
            canvas.put(3, 5, "All panels hidden. Press g v i w h e l c m n d t to enable.", limit=width-6)
        canvas.put(0, height-3, " Tab focus  Enter expand  PgUp/Dn pages  [] devices  +/- zoom  p RDMA  b NVLink", 8, width-1)
        canvas.put(0, height-2, f" space freeze  a defaults  ? help  q quit  |  page {self.page+1}/{pages}  window {self.window}s", 8, width-1)
        issues = sample.get("issues", [])
        canvas.put(0, height-1, " ! " + "; ".join(issues) if issues else
                   " Gaps = missing data | RX solid / TX dashed | logical and physical traffic are never summed", 8, width-1)
        if self.help:
            rect = 2, 3, width-4, max(3, height-7)
            canvas.box(rect, "Keys (press ? to close)", 1)
            lines = [
                "g GPU utilization    v GPU memory       i IB / RoCE bandwidth",
                "w power   h temperature   e Tensor   l NVLink   b node/per-GPU",
                "c CPU                m system memory    n OS network",
                "d disk I/O           t process table    (every key toggles visibility)",
                "Tab selects a panel; Enter expands/restores only that panel.",
                "PgUp/PgDn changes dashboard page; [ ] changes device page.",
                "+ / - zooms the shared time window, from 10 to 600 seconds.",
                "p switches logical RDMA / physical PF bandwidth views.",
                "C / M sorts process table by CPU / RSS; arrows scroll.",
                "Space freezes display only; collection/recording continue.",
                "a restores GPU + VRAM + RDMA + power defaults; q quits.",
            ]
            for i, line in enumerate(lines[:max(0, height-10)], 5):
                canvas.put(4, i, " "*(width-8), limit=width-8)
                canvas.put(4, i, line, 0, width-8)
        return canvas

    def summary(self):
        sample = self.sample
        lines = [f"xmon {sample['hostname']} {sample['timestamp']} #{sample['sequence']}"]
        for panel in PANELS:
            if panel not in self.enabled:
                continue
            if panel == "top":
                rows = sample.get("processes")
                lines.append("Processes: " + ("not collected" if rows is None else str(len(rows))))
                continue
            series = self.history.series(panel, self.window, self.frozen_end, self.scope, self.nvlink_mode)
            grouped = {}
            for item in series:
                grouped.setdefault(item["entity"], []).append(item)
            lines.append(PANELS[panel][0] + (" ["+self.scope+"]" if panel == "rdma" else "") + (" (Gb/s)" if panel == "rdma" else "") + ":")
            lines.extend("  " + legend(group, PANELS[panel][1]) for group in grouped.values())
            if not grouped:
                lines.append("  N/A (no telemetry)")
        lines.extend("! " + issue for issue in sample.get("issues", []))
        return "\n".join(lines)
