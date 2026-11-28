"""Metric semantics and counter baselines shared by all consumers."""
import math
from pathlib import Path


def read(path):
    try:
        return Path(path).read_text().strip()
    except (OSError, UnicodeError):
        return None


def number(value):
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (ValueError, TypeError, OverflowError):
        return None


def metric(group, entity, name, value, unit, *, status=None, kind="gauge", source=""):
    if isinstance(value, bool) or (value is not None and number(value) is None):
        value = None
    return dict(group=group, entity=str(entity), name=name, value=value, unit=unit,
                status=status or ("ok" if value is not None else "unavailable"),
                kind=kind, source=source)


class Rates:
    """No guessed wraparound; a reset or identity change starts a new baseline."""
    def __init__(self):
        self.previous = {}
        self.seen = set()

    def rate(self, key, value, at, identity):
        self.seen.add(key)
        old = self.previous.pop(key, None)
        if value is None or value < 0:
            return None, "unavailable"
        self.previous[key] = (value, at, identity)
        if old is None:
            return None, "warmup"
        before, stamp, device = old
        if identity != device or value < before or at <= stamp:
            return None, "reset"
        return (value - before) / (at - stamp), "ok"

    def retain(self, keys):
        self.previous = {k: v for k, v in self.previous.items() if k in keys}


def counter(rows, rates, group, entity, name, value, at, identity,
            unit="events", factor=1, source=""):
    rows.append(metric(group, entity, name, value, unit, kind="counter", source=source))
    result, status = rates.rate((group, entity, name), value, at, identity)
    rows.append(metric(group, entity, name + "_per_s",
                       None if result is None else result * factor,
                       "B/s" if unit in ("words4", "B") else unit + "/s",
                       kind="rate", status=status, source=source))
