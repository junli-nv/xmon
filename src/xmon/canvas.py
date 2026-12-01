"""Terminal cells and braille curves, independent of curses."""
import unicodedata

COLORS = ("#c8d4e4", "#64d8ae", "#73baff", "#f1ca76", "#ca9af4",
          "#f18fab", "#6dd8e3", "#f19a71", "#45566c", "#9ca7ff")


def clean(text):
    return "".join(c if c.isprintable() and unicodedata.east_asian_width(c) not in ("W", "F")
                   else "?" for c in str(text))


class Canvas:
    def __init__(self, width, height):
        self.width, self.height = width, height
        self.cells = [[(" ", 0) for _ in range(width)] for _ in range(height)]

    def put(self, x, y, text, color=0, limit=None):
        if not 0 <= y < self.height:
            return
        for i, ch in enumerate(clean(text)[:limit]):
            if 0 <= x+i < self.width:
                self.cells[y][x+i] = ch, color

    def box(self, rect, title, color=0, *, hint=""):
        x, y, width, height = rect
        if width < 3 or height < 3:
            return
        self.put(x, y, "┌" + "─"*(width-2) + "┐", color)
        self.put(x, y+height-1, "└" + "─"*(width-2) + "┘", color)
        for row in range(y+1, y+height-1):
            self.put(x, row, "│", color)
            self.put(x+width-1, row, "│", color)
        self.put(x+2, y, " " + title + " ", color, width-4)
        if hint and len(hint) + 2 <= width - 4:
            self.put(x+width-len(hint)-4, y+height-1, " " + hint + " ", color)

    def dot(self, x, y, px, py, color):
        cx, cy = x + px//2, y + py//4
        if not (0 <= cx < self.width and 0 <= cy < self.height):
            return
        bit = ((1, 8), (2, 16), (4, 32), (64, 128))[py%4][px%2]
        old = ord(self.cells[cy][cx][0])
        bits = old-0x2800 if 0x2800 <= old <= 0x28ff else 0
        self.cells[cy][cx] = chr(0x2800 + (bits | bit)), color

    def curve(self, rect, points, start, end, maximum, color, dashed=False):
        x, y, width, height = rect
        previous, distance = None, 0
        for stamp, value in points:
            if value is None or stamp < start or stamp > end:
                previous, distance = None, 0
                continue
            px = round((stamp-start)/(end-start)*(width*2-1))
            py = round((1-max(0, min(1, value/maximum)))*(height*4-1))
            if previous is None:
                self.dot(x, y, px, py, color)
            else:
                ax, ay = previous
                steps = max(abs(px-ax), abs(py-ay), 1)
                for i in range(steps+1):
                    xx = round(ax+(px-ax)*i/steps)
                    yy = round(ay+(py-ay)*i/steps)
                    if not dashed or (distance+i) % 8 < 5:
                        self.dot(x, y, xx, yy, color)
                distance += steps
            previous = px, py

    def text(self):
        return "\n".join("".join(c for c, _ in row).rstrip() for row in self.cells)

    def svg(self):
        from xml.sax.saxutils import escape
        width, height = self.width*9+24, self.height*18+24
        output = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
                  '<rect width="100%" height="100%" fill="#101822"/>',
                  '<g font-family="DejaVu Sans Mono,monospace" font-size="15" xml:space="preserve">']
        for y, row in enumerate(self.cells):
            start = 0
            while start < len(row):
                color = row[start][1]
                stop = start+1
                while stop < len(row) and row[stop][1] == color:
                    stop += 1
                text = "".join(c for c, _ in row[start:stop])
                if text.strip():
                    output.append(f'<text x="{12+start*9}" y="{26+y*18}" fill="{COLORS[color]}">{escape(text)}</text>')
                start = stop
        return "\n".join(output + ["</g></svg>"])
