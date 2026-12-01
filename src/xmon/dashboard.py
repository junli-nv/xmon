"""Composable nmon-style visibility and btm-style time plots."""
from collections import defaultdict
from .canvas import Canvas
from .charts import chart, legend
from .history import (DETAIL_SPECS, DEFAULT, DEFAULT_WINDOW, METRIC_VIEWS, HISTORY_SECONDS, KEYS,
                      MIN_WINDOW, PANELS, TREND_AVERAGE_SECONDS, History, is_count_view, layout,
                      page_capacity, panel_groups)
from .processes import process_panel


class Dashboard:
    def __init__(self, panels=None, *, window=DEFAULT_WINDOW):
        self.enabled = set(DEFAULT if panels is None else panels)
        self.history = History()
        self.sample = None
        self.page, self.focus, self.expanded = 0, "gpu", None
        self._assigned_pages = None
        self.device_page = defaultdict(int)
        self.metric_views = {}
        self.window, self.scope = window, "logical"
        self.nvlink_mode = "node"
        self.frozen_end, self.help = None, False
        self.sort, self.process_offset = "cpu", 0
        self.width, self.height = 120, 40

    def update(self, sample):
        self.history.update(sample)
        if self.frozen_end is None:
            self.sample = sample

    def _show_network_summary(self):
        return self.expanded is None and "network" in self.enabled and (self.width < 80 or self.height < 23)

    def _chart_height(self):
        return self.height - int(self._show_network_summary())

    def _network_overview(self, width=None):
        sample = self.sample or {}
        links = {row["entity"]: row["value"] for row in sample.get("metrics", [])
                 if row["group"] == "netdev" and row["name"] == "physical_ethernet_up"}
        groups = {name: [] for name, up in sorted(links.items()) if up == 1}
        for series in self.history.series("network", self.window, self.frozen_end):
            if series["entity"] in groups:
                groups[series["entity"]].append(series)
        line = f" Ethernet/OS {TREND_AVERAGE_SECONDS}s avg GB/s"
        if not groups:
            return line + (" | no active ports" if links else " | port status unavailable")
        for index, (name, group) in enumerate(groups.items()):
            item = " | " + (legend(group, PANELS["network"][1]) if group else f"{name} RX - TX -")
            remaining = len(groups) - index - 1
            more = f" | +{remaining} more" if remaining else ""
            if width is not None and len(line) + len(item) + len(more) > width:
                return line + f" | +{remaining+1} more"
            line += item
        return line

    def panels(self):
        return layout(self.enabled, self.width, self._chart_height(), self.page, self.expanded,
                      assigned=self._assigned_pages)

    def _groups(self):
        return panel_groups(self.enabled, self.width, self._chart_height(), self._assigned_pages)

    def reveal(self):
        self.expanded = None
        for page, group in enumerate(self._groups()):
            if self.focus in group:
                self.page = page
                break

    def _toggle_panel(self, panel):
        if self.expanded:
            self.reveal()
        groups = self._groups()
        self._assigned_pages = groups
        self.page %= len(groups)
        if panel in self.enabled:
            self.enabled.remove(panel)
            index = next(i for i, group in enumerate(groups) if panel in group)
            groups[index].remove(panel)
            if not groups[index] and len(groups) > 1:
                del groups[index]
                self.page = min(self.page - int(index < self.page), len(groups) - 1)
            if self.focus == panel:
                self.focus = next(iter(groups[self.page]), None)
            return

        self.enabled.add(panel)
        height = self._chart_height()
        if len(groups[self.page]) >= page_capacity(self.width, height, first=self.page == 0):
            self.page += 1
            if self.page >= len(groups) or len(groups[self.page]) >= page_capacity(self.width, height):
                groups.insert(self.page, [])
        groups[self.page].append(panel)
        self.focus = panel
        self.reveal()

    def key(self, key):
        if key == "q":
            return False
        if key in KEYS:
            self._toggle_panel(KEYS[key])
        elif key == "a":
            self.enabled, self.focus, self.page, self.expanded = set(DEFAULT), "gpu", 0, None
            self._assigned_pages = None
            self.metric_views.clear()
            self.device_page.clear()
            self.nvlink_mode = "node"
        elif key in ("TAB", "SHIFT_TAB"):
            visible = ([panel for group in self._groups() for panel in group] if self.expanded
                       else [panel for panel, _ in self.panels()[0]])
            if visible:
                step = 1 if key == "TAB" else -1
                self.focus = visible[(visible.index(self.focus)+step) % len(visible)] if self.focus in visible else visible[0 if step == 1 else -1]
                if self.expanded:
                    self.expanded = self.focus
        elif key == "ENTER":
            if self.expanded:
                self.reveal()
            elif self.focus in self.enabled:
                self.expanded = self.focus
        elif key in ("PGDN", "PGUP"):
            self.expanded = None
            self.page += 1 if key == "PGDN" else -1
            visible, _, self.page = self.panels()
            self.focus = visible[0][0] if visible else None
        elif key in ("[", "]"):
            self.device_page[self.focus] += 1 if key == "]" else -1
        elif key in ("+", "="):
            self.window = max(MIN_WINDOW, self.window//2)
        elif key == "-":
            self.window = min(HISTORY_SECONDS, self.window*2)
        elif key == "s" and self.focus in METRIC_VIEWS:
            choices = [None, *(view for view, _ in METRIC_VIEWS[self.focus])]
            current = self.metric_views.get(self.focus)
            self.metric_views[self.focus] = choices[(choices.index(current)+1) % len(choices)]
            self.device_page[self.focus] = 0
        elif key == "b":
            modes = ("node", "gpu", "link", "errors")
            self.nvlink_mode = modes[(modes.index(self.nvlink_mode)+1) % len(modes)]
            self.device_page["nvlink"] = 0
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
        resized = (width, height) != (self.width, self.height)
        self.width, self.height = width, height
        if resized and self._assigned_pages is not None and self.expanded is None:
            self.reveal()
        canvas = Canvas(width, height)
        sample = self.sample or {}
        stamp = sample.get("timestamp", "waiting")
        host = sample.get("hostname", "localhost")
        mode = "FROZEN (recording continues)" if self.frozen_end is not None else "LIVE / REPLAY"
        canvas.put(0, 0, f" xmon  {host}  |  {stamp}  |  {mode}", 1, width-1)
        x = 1
        for key, panel in KEYS.items():
            text = f"{key}:{dict(temperature='TEMP', memory='RAM', network='NET', power='W', clock='CLK', tensor='TEN', nvlink='NVL', errors='ERR').get(panel, panel.upper())} "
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
                      self.device_page[panel], self.focus == panel, self.scope, self.nvlink_mode,
                      self.metric_views.get(panel))
        if not visible:
            canvas.put(3, 5, "All panels hidden. Press g v i w h f e l c m n d t j to enable.", limit=width-6)
        if self._show_network_summary():
            canvas.put(0, height-4, self._network_overview(width-1), 8, width-1)
        canvas.put(0, height-3, " Tab/S-Tab focus  Enter expand  PgUp/Dn pages  [] devices  +/- zoom  p RDMA  b NVLink", 8, width-1)
        canvas.put(0, height-2, f" space freeze  a defaults  ? help  q quit  |  page {self.page+1}/{pages}  window {self.window}s", 8, width-1)
        issues = sample.get("issues", [])
        canvas.put(0, height-1, " ! " + "; ".join(issues) if issues else
                   " Gaps = missing data | RX/R solid; TX/W dashed | logical and physical traffic are never summed", 8, width-1)
        if self.help:
            rect = 2, 3, width-4, max(3, height-7)
            canvas.box(rect, "Keys (press ? to close)", 1)
            lines = [
                "g GPU utilization    v GPU memory       i IB / RoCE bandwidth",
                "w power   h temperature   f GPU SM clock   e Tensor",
                "c CPU   m system memory   n OS network   l NVLink",
                "d disk I/O  t process table  j GPU errors  s next metric (focused)",
                "Tab / Shift+Tab selects next / previous; Enter expands/restores.",
                "Memory: s cycles capacity/activity/swap/paging/fault views.",
                "PgUp/PgDn changes dashboard page; [ ] changes device page.",
                f"+ / - zooms the shared time window, from {MIN_WINDOW} to {HISTORY_SECONDS}s."
                " Set the initial window with --window 5m.",
                "p switches RDMA scope. b cycles NVLink node/GPU/link/errors.",
                "C / M sorts process table by CPU / RSS; arrows scroll.",
                "Space freezes display only; collection/recording continue.",
                "a restores the six default panels; q quits.",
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
            view = self.metric_views.get(panel)
            series = self.history.series(view or panel, self.window, self.frozen_end, self.scope, self.nvlink_mode)
            count = is_count_view(view or panel, self.nvlink_mode)
            unit = "events" if count else DETAIL_SPECS.get(view, PANELS[panel])[1]
            grouped = {}
            for item in series:
                grouped.setdefault(item["entity"], []).append(item)
            title = dict(METRIC_VIEWS.get(panel, ())).get(view, PANELS[panel][0])
            if panel == "nvlink":
                title += f" [{self.nvlink_mode}]"
            if panel == "rdma":
                title += f" [{self.scope}]"
            if not count:
                title += f" ({unit}, {TREND_AVERAGE_SECONDS}s avg)"
            lines.append(title + ":")
            lines.extend("  " + legend(group, unit, count=count)
                         for group in grouped.values())
            if not grouped:
                lines.append("  N/A (no telemetry)")
        if self._show_network_summary():
            lines.append(self._network_overview().lstrip())
        lines.extend("! " + issue for issue in sample.get("issues", []))
        return "\n".join(lines)
