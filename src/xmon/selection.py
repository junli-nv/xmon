"""Collection profiles are independent of visible panels."""
BASE = ("cpu", "memory", "disk", "network", "gpu", "rdma")
EXTRA = ("system", "filesystem", "processes", "sensors", "pressure", "cgroup", "nfs", "numa")
COLLECTIONS = BASE + EXTRA


def collection_list(value):
    selected = set()
    for item in value.split(","):
        item = item.strip()
        if item == "default":
            selected.update(BASE)
        elif item == "all":
            selected.update(COLLECTIONS)
        elif item.startswith("-") and item[1:] in COLLECTIONS:
            selected.discard(item[1:])
        elif item in COLLECTIONS:
            selected.add(item)
        else:
            raise ValueError("unknown collector: " + item)
    if not selected:
        raise ValueError("select at least one collector")
    return sorted(selected)
