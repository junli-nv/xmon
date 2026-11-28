"""Offline exports. Native JSONL remains the authoritative recording."""
from collections import OrderedDict
from datetime import datetime, timezone
import json
from .recording import private_output, samples

HTML_MAX_BYTES = 32 * 1024 * 1024


def scan(path):
    groups, host, count = OrderedDict(), None, 0
    for sample in samples(path):
        if host is not None and host != sample["hostname"]:
            raise ValueError("one export must contain exactly one host")
        host = sample["hostname"]
        count += 1
        for row in sample["metrics"]:
            key = row["group"], row["entity"]
            fields = groups.setdefault(key, [])
            field = row["name"], row["unit"]
            if field not in fields:
                fields.append(field)
    if not count:
        raise ValueError("recording has no complete samples")
    return host, groups, count


def timestamp(value):
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        raise ValueError("timestamp must include timezone")
    return dt.astimezone(timezone.utc).isoformat(timespec="milliseconds")


def nmon(path, output):
    host, groups, count = scan(path)
    types = [dict(id=f"t{i}", name=f"{key[0]} / {key[1]}",
                  fields=[f"{name} [{unit}]" for name, unit in fields])
             for i, (key, fields) in enumerate(groups.items())]
    header = dict(hostname=host, whenPattern="yyyy-MM-dd'T'HH:mm:ss.SSSXXX",
                  timezone="UTC", metadata={"source": "xmon/1"}, types=types)
    with private_output(output) as stream:
        stream.write(json.dumps(header, allow_nan=False)[:-1] + ',"data":[')
        for index, sample in enumerate(samples(path)):
            values = {(r["group"], r["entity"], r["name"], r["unit"]): r["value"]
                      for r in sample["metrics"]}
            record = {"when": timestamp(sample["timestamp"])}
            for i, (key, fields) in enumerate(groups.items()):
                record[f"t{i}"] = [values.get((*key, *field)) for field in fields]
            if index:
                stream.write(",")
            stream.write(json.dumps(record, allow_nan=False))
        stream.write("]}\n")
    return count


def html(path, output):
    host, groups, count = scan(path)
    if count > 25000:
        raise ValueError("HTML limit is 25000 samples; use replay or NMON JSON for larger recordings")
    records, size = [], 0
    for sample in samples(path):
        size += len(json.dumps(sample, ensure_ascii=True))
        if size > HTML_MAX_BYTES:
            raise ValueError("HTML input limit is 32 MiB decoded; use replay or NMON JSON")
        records.append(sample)
    payload = json.dumps(dict(hostname=host, samples=records), ensure_ascii=True, allow_nan=False)
    payload = payload.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    from importlib.resources import files
    template = files("xmon").joinpath("report.html").read_text(encoding="utf-8")
    with private_output(output) as stream:
        stream.write(template.replace("/*XMON_DATA*/null", payload))
    return count
