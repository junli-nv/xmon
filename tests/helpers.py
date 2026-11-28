from xmon.core import metric


def sample(index=1, value=0, hostname="example-host"):
    return dict(type="sample", schema="xmon/1", hostname=hostname, sequence=index,
                timestamp=f"2026-01-01T00:00:{index:02d}.000+00:00",
                monotonic=float(index), boot_id="fixture-boot", collection_seconds=.01,
                metrics=[metric("gpu", "GPU-example", "gpu_busy", value, "%")],
                issues=[])
