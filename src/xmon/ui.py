"""Curses presentation and plain-text fallback for the chart dashboard."""
import os
import sys
import time
from .canvas import clean
from .dashboard import Dashboard
from .history import DEFAULT_WINDOW


class Display:
    def __init__(self, plain=False, panels=None, *, window=DEFAULT_WINDOW):
        self.screen = None
        self.dashboard = Dashboard(panels, window=window)
        if not plain and sys.stdout.isatty() and sys.stdin.isatty() and os.getenv("TERM") != "dumb":
            import curses
            self.curses = curses
            self.screen = curses.initscr()
            curses.noecho()
            curses.cbreak()
            self.screen.keypad(True)
            self.screen.nodelay(True)
            self.colored = curses.has_colors()
            if self.colored:
                curses.start_color()
                curses.use_default_colors()
                colors = (curses.COLOR_GREEN, curses.COLOR_CYAN, curses.COLOR_YELLOW,
                          curses.COLOR_MAGENTA, curses.COLOR_RED, curses.COLOR_BLUE,
                          curses.COLOR_WHITE, curses.COLOR_WHITE, curses.COLOR_MAGENTA)
                for index, color in enumerate(colors, 1):
                    rich = (78, 75, 222, 141, 211, 80, 209, 245, 147)
                    curses.init_pair(index, rich[index-1] if curses.COLORS >= 256 else color, -1)
            try:
                curses.curs_set(0)
            except curses.error:
                pass

    @property
    def wants_processes(self):
        return "top" in self.dashboard.enabled

    @property
    def wants_nvlink_details(self):
        return ("nvlink" in self.dashboard.enabled
                and self.dashboard.nvlink_mode in ("link", "errors"))

    def close(self):
        if self.screen is not None:
            self.screen.keypad(False)
            self.curses.nocbreak()
            self.curses.echo()
            self.curses.endwin()

    def show(self, sample):
        self.dashboard.update(sample)
        if self.screen is None:
            print("\n".join(clean(line) for line in self.dashboard.summary().splitlines()), flush=True)
        else:
            self.draw()

    def draw(self):
        height, width = self.screen.getmaxyx()
        canvas = self.dashboard.frame(width, height)
        self.screen.erase()
        for y, row in enumerate(canvas.cells):
            start = 0
            while start < width:
                color = row[start][1]
                stop = start+1
                while stop < width and row[stop][1] == color:
                    stop += 1
                text = "".join(ch for ch, _ in row[start:stop])
                attr = self.curses.color_pair(color) if color and self.colored else 0
                if color == 8:
                    attr |= self.curses.A_DIM
                try:
                    self.screen.addnstr(y, start, text, stop-start, attr)
                except self.curses.error:
                    pass
                start = stop
        self.screen.refresh()

    def wait(self, seconds):
        if self.screen is None:
            time.sleep(max(0, seconds))
            return True
        deadline = time.monotonic() + max(0, seconds)
        special = {self.curses.KEY_DOWN: "DOWN", self.curses.KEY_UP: "UP",
                   self.curses.KEY_NPAGE: "PGDN", self.curses.KEY_PPAGE: "PGUP",
                   9: "TAB", getattr(self.curses, "KEY_BTAB", 353): "SHIFT_TAB",
                   10: "ENTER", 13: "ENTER"}
        while True:
            key = self.screen.getch()
            if key == 27:
                return False
            if key != -1:
                action = special.get(key, chr(key) if 0 <= key < 256 else "")
                if not self.dashboard.key(action):
                    return False
                self.draw()
            remaining = deadline-time.monotonic()
            if remaining <= 0:
                return True
            time.sleep(min(.05, remaining))


class HeadlessDisplay:
    """Recording only: no curses, summaries, or chart history."""
    wants_processes = False
    wants_nvlink_details = False

    def close(self):
        pass

    def show(self, sample):
        pass

    def wait(self, seconds):
        time.sleep(max(0, seconds))
        return True
