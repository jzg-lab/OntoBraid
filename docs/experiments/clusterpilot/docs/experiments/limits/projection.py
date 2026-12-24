"""Pure projections over tool-visible records only. No expected outcomes."""

from collections import defaultdict, deque


def latest(rows):
    # Each row ends in day and event. Keep all same-day conflicts.
    best = 0
    picked = []
    for row in rows:
        day, event = row[-2:]
        if event not in ("访问成功", "完成切走", "完成回切") or day < 24 or day > 30:
            continue
        if day > best:
            picked = []
            best = day
        if day == best:
            picked.append(row)
    return picked


def paths(root, nodes, links):
    incoming = defaultdict(list)
    for edge, src, kind, dst in links:
        if kind in ("requires", "hosted_on", "has_copy"):
            incoming[dst].append((src, edge))
    queue = deque([root])
    parent = {root: None}
    while queue:
        end = queue.popleft()
        for obj, key in incoming[end]:
            if obj not in parent:
                parent[obj] = (end, key)
                queue.append(obj)
    found = []
    for obj, kind, name in nodes:
        if kind != "project" or obj not in parent:
            continue
        row = []
        current = obj
        while current != root:
            current, edge = parent[current]
            row.append(edge)
        found.append([obj, name, row])
    return found
