"""Independent expected results. Only offline validation imports this module."""

from collections import defaultdict, deque

VALID = {"has_copy", "requires", "hosted_on"}


def reachable(graph, root, now=100):
    nodes = {k: [k, {"entity": kind}, title] for k, kind, title in graph["nodes"]}
    visible = set(nodes if graph["visible"] is None else graph["visible"])
    allowed = None if graph["allowed"] is None else set(graph["allowed"])
    assert root in visible
    incoming = defaultdict(list)
    for k, src, kind, dst, until in graph["edges"]:
        if (
            (allowed is not None and k not in allowed)
            or not isinstance(kind, str)
            or kind not in VALID
        ):
            continue
        if (
            src not in visible
            or dst not in visible
            or (until is not None and now >= until)
        ):
            continue
        incoming[dst].append([k, src, kind, dst])
    objects = {root: nodes[root]}
    links = {}
    depth = {root: 0}
    queue = deque([root])
    while queue:
        end = queue.popleft()
        for edge in incoming[end]:
            k, src, _, _ = edge
            assert k not in links
            links[k] = edge
            if src not in objects:
                objects[src] = nodes[src]
                depth[src] = depth[end] + 1
                queue.append(src)
    return objects, links, depth


def claims(nodes, ledgers):
    projects = {
        "n" + str(n) for n, (_, kind, _) in nodes.items() if kind["entity"] == "project"
    }
    by = defaultdict(list)
    meanings = {"访问成功": "在用", "完成回切": "在用", "完成切走": "已迁"}
    for rows in ledgers.values():
        for key, project, day, what in rows:
            if project in projects and what in meanings and 24 <= day <= 30:
                by[project].append((day, key, meanings[what]))
    result = {}
    for p in projects:
        newest = max((day for day, _, _ in by[p]), default=None)
        states = {state for day, _, state in by[p] if day == newest}
        proof = sorted(key for day, key, _ in by[p] if day == newest)
        result[p] = (next(iter(states)) if len(states) == 1 else "未知", proof)
    return result
