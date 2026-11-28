"""Streaming JSONL, optionally gzip. Never overwrite an existing recording."""
from contextlib import contextmanager, nullcontext
from datetime import datetime
import gzip
import io
import json
import math
import os
import warnings


@contextmanager
def private_output(path):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as raw:
        encoded = gzip.GzipFile(fileobj=raw, mode="wb") if str(path).endswith(".gz") else nullcontext(raw)
        with encoded as binary:
            with io.TextIOWrapper(binary, encoding="utf-8") as stream:
                yield stream
                stream.flush()


def write_sample(stream, sample):
    stream.write(json.dumps(sample, ensure_ascii=True, allow_nan=False, separators=(",", ":")) + "\n")
    stream.flush()


def validate(sample):
    if sample.get("schema") != "xmon/1" or sample.get("type") != "sample":
        raise ValueError("unsupported xmon recording schema")
    if not isinstance(sample.get("hostname"), str) or not isinstance(sample.get("metrics"), list):
        raise ValueError("invalid sample metadata")
    if datetime.fromisoformat(sample["timestamp"]).tzinfo is None:
        raise ValueError("timestamp must include timezone")
    keys = set()
    for row in sample["metrics"]:
        key = tuple(row[k] for k in ("group", "entity", "name", "unit"))
        if not all(isinstance(k, str) for k in key) or key in keys:
            raise ValueError("invalid or duplicate metric identity")
        keys.add(key)
        value = row["value"]
        if value is not None and (type(value) not in (int, float) or not math.isfinite(value)):
            raise ValueError("non-finite or non-numeric metric")
        if not isinstance(row.get("status"), str):
            raise ValueError("missing metric status")
    return sample


def samples(path):
    opener = gzip.open if str(path).endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            try:
                sample = json.loads(line)
            except json.JSONDecodeError as exc:
                if not line.endswith("\n"):
                    warnings.warn(f"ignored incomplete final record at line {line_number}")
                    break
                raise ValueError(f"invalid JSON at line {line_number}") from exc
            if not isinstance(sample, dict):
                raise ValueError(f"invalid sample at line {line_number}")
            yield validate(sample)
