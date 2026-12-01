"""Readable chart panels with a shared scale for comparable devices."""
import math
from .history import DEFAULT_WINDOW, DETAIL_SPECS, GPU_VIEWS, METRIC_VIEWS, PANELS, TREND_AVERAGE_SECONDS, is_count_view


def nice(value):
    if value <= 0:
        return 1
    power = 10 ** math.floor(math.log10(value))
    return next(n*power for n in (1, 1.25, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10) if n*power >= value)


def short(name, width=15):
    return name if len(name) <= width else name[:width-7] + "~" + name[-6:]


def latest(series):
    return series["points"][-1][1] if series["points"] else None


def legend(group, unit, compact=False, *, count=False):
    first = group[0]
    name = short(first["label"])
    if first["direction"]:
        values = []
        number_format = ",.3f" if unit == "MiB/s" else ",.1f" if unit == "Gb/s" else ".1f"
        for series in group:
            value = latest(series)
            text = "-" if value is None else format(value, number_format)
            values.append(series["direction"] + " " + text)
        return name + " " + " ".join(values)
    value = latest(first)
    if value is None:
        return name + " N/A"
    if count:
        return f"{name} {int(value)} {unit.strip()}"
    cap = first["capacity"]
    if cap and compact:
        return f"{name} {value:.0f}/{cap:.0f} {value/cap*100:.0f}%"
    return (f"{name} {value:.1f}/{cap:.0f}G {value/cap*100:.0f}%"
            if cap else f"{name} {value:.1f}{unit}")


def chart(canvas, panel, rect, history, window=DEFAULT_WINDOW, end=None, device_page=0,
          focus=False, scope="logical", nvlink_mode="node", metric_view=None):
    x, y, width, height = rect
    title, unit, fixed = PANELS[panel]
    if metric_view in DETAIL_SPECS:
        title, unit, fixed = DETAIL_SPECS[metric_view]
    elif metric_view is not None:
        title = dict(GPU_VIEWS[panel])[metric_view]
    if panel == "rdma":
        title += " [" + scope + "]"
    if panel == "nvlink":
        if nvlink_mode == "errors":
            title, unit = "NVLink RX errors [link]", "events"
        else:
            title += " ["+nvlink_mode+"]"
    view = metric_view or panel
    count = is_count_view(view, nvlink_mode)
    series = history.series(view, window, end, scope, nvlink_mode)
    grouped = {}
    for item in series:
        grouped.setdefault(item["entity"], []).append(item)
    groups = list(grouped.values())
    labels = [legend(group, unit, compact=width < 60, count=count) for group in groups]
    column_width = min(max((len(t)+2 for t in labels), default=18), max(18, width-4))
    columns = max(1, (width-4)//column_width)
    # Derive device capacity from panel space while reserving plot room.
    available_rows = max(1, (height - 5) // (2 if panel == "network" else 3))
    per_page = columns * available_rows
    pages = max(1, (len(groups)+per_page-1)//per_page)
    device_page %= pages
    start = device_page * per_page
    groups, labels = groups[start:start+per_page], labels[start:start+per_page]
    legend_rows = max(1, (len(groups)+columns-1)//columns)
    suffix = f" {window}s"
    if pages > 1:
        page_label = f"{device_page+1}/{pages}"
        suffix += f" devices {page_label}" if len(title + suffix + page_label) + 9 <= width - 4 else f" {page_label}"
    hint = "s metric" if panel in METRIC_VIEWS else {"rdma": "p scope", "nvlink": "b view"}.get(panel, "")
    if pages > 1:
        with_devices = (hint + "  [ ] devices").strip()
        if len(with_devices) + 2 <= width - 4:
            hint = with_devices
    canvas.box(rect, title + suffix, 1 if focus else 8, hint=hint)
    if width < 24 or height < 7:
        canvas.put(x+2, y+2, "Enlarge terminal / Enter", limit=width-4)
        return pages
    plotted = [s for group in groups for s in group]
    maximum = fixed or max((s["capacity"] or 0 for s in series), default=0)
    if not maximum:
        maximum = nice(max((v for s in series for _, v in s["points"] if v is not None), default=0))
    if panel in ("rdma", "network", "nvlink") and not count:
        maximum = max(0.2, maximum)  # Keep all three one-decimal tick labels distinct.
    ticks = [maximum, maximum/2, 0]
    tick_places = max(1, 1-math.floor(math.log10(maximum/2))) if 0 < maximum < 1 else 1
    tick_format = f",.{tick_places}f"
    tick_labels = [format(value, tick_format) for value in ticks]
    axis_width = max(6, max(map(len, tick_labels)))
    px, py, pw, ph = x+axis_width+2, y+2, width-axis_width-4, height-legend_rows-5
    unit_label = unit + (" auto" if not fixed and not any(s["capacity"] for s in plotted) else "")
    if not count:
        unit_label += f" | {TREND_AVERAGE_SECONDS}s avg"
    canvas.put(x+2, y+1, unit_label, 8, width-4)
    for fraction, label in zip((0, .5, 1), tick_labels):
        row = py + round(fraction*(ph-1))
        canvas.put(x+1, row, label.rjust(axis_width), 8, axis_width)
        canvas.put(px, row, "┄"*pw, 8)
    edge = history.end if end is None else end
    edge = edge or 0
    for item in plotted:
        canvas.curve((px, py, pw, ph), item["points"], edge-window, edge,
                     maximum, item["color"], item["direction"] in ("TX", "W"))
    axis_y = py+ph
    canvas.put(px, axis_y, f"-{window}s", 8)
    canvas.put(px+pw//2-3, axis_y, f"-{window//2}s", 8)
    canvas.put(px+pw-3, axis_y, "now", 8)
    for i, (group, text) in enumerate(zip(groups, labels)):
        row, col = divmod(i, columns)
        canvas.put(x+2+col*column_width, y+height-1-legend_rows+row,
                   text, group[0]["color"], column_width-1)
    if not groups:
        canvas.put(px+1, py+max(0, ph//2), "No telemetry available", 0, pw-2)
    elif not any(v is not None for s in series for _, v in s["points"]):
        message = "Waiting / unavailable (N/A)"
        if panel == "nvlink":
            states = {s["status"] for s in series}
            if states == {"warmup"}:
                message = "Collecting NVLink baseline..."
            elif states == {"disabled"}:
                message = "NVML unavailable | DCGM disabled"
        canvas.put(px+1, py+max(0, ph//2), message, 0, pw-2)
    if any(s["direction"] for s in plotted) and len(unit_label) + 26 <= width:
        style = "R solid / W dashed" if panel == "disk" else "RX solid / TX dashed"
        canvas.put(x+width-24, y+1, style, 8, 22)
    return pages
