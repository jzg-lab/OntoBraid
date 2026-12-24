"""Only synthetic graph and two ledgers. No stored paths or expected answers."""

import random
from typing import NamedTuple


class Shape(NamedTuple):
    depth: int = 3
    width: int = 0
    projects: int = 3
    noise: int = 0
    motif: str = "plain"
    seed: int = 17


def shape(axis, size, seed=17):
    if axis == "depth":
        return Shape(depth=size, projects=2, seed=seed)
    if axis == "width":
        return Shape(width=size, seed=seed)
    if axis == "projects":
        return Shape(projects=size, seed=seed)
    if axis == "noise":
        return Shape(noise=size, seed=seed)
    if axis == "mesh":
        return Shape(width=size, projects=4, motif="mesh", seed=seed)
    if axis == "mix":
        return Shape(
            depth=size, width=3 * size, projects=6, noise=size, motif="mix", seed=seed
        )
    if axis == "motif":
        return Shape(motif=size, projects=4, seed=seed)
    if axis == "only":
        return Shape(width=size, projects=0, seed=seed)
    if axis == "hidden":
        return Shape(width=size, projects=2, motif="hidden", seed=seed)
    raise ValueError(axis)


def generate(spec, mapped=False):
    graph = {
        "nodes": [],
        "edges": [],
        "visible": None,
        "allowed": None,
        "mapped": mapped,
    }
    private = set()
    blocked = set()
    logs = []
    changes = []
    old = []
    plans = []

    def node(kind, title, hidden=False):
        key = len(graph["nodes"]) + 1
        graph["nodes"].append([key, kind, title])
        if hidden:
            private.add(key)
        return key

    def link(source, target, kind="requires", until=None, hidden=False):
        key = len(graph["edges"]) + 1
        graph["edges"].append([key, source, kind, target, until])
        if hidden:
            blocked.add(key)
        return key

    root = node("database", "图册库")
    other = node("database", "图册库备份")
    spare = node("project", "外部对账")
    link(spare, other)
    shared = root
    for k in range(max(0, spec.depth - 2)):
        service = node("service", f"中转{k + 1}")
        link(service, shared)
        shared = service
    for i in range(spec.projects):
        title = ("采编", "分发", "校对", "裁切", "客服", "招贴")[i % 6] + str(
            i // 6 + 1
        )
        if spec.motif in ("twins", "mix") and i in (0, 2):
            title = "同名刊物"
        p = node("project", title)
        if i % 3 == 0 or spec.depth < 2:
            link(p, root)
        elif i % 3 == 1:
            copy = node("replica", f"工作副本{i}")
            link(p, copy, "has_copy")
            link(copy, shared)
            if spec.motif in ("diamond", "mix"):
                second = node("replica", f"对照副本{i}")
                link(p, second, "has_copy")
                link(second, shared)
        else:
            link(p, shared)
        if spec.motif in ("parallel", "mix") and i == 0:
            link(p, root)
        idx = (i + spec.seed - 17) % 7
        if idx == 0:
            logs.append([p, 29, "访问成功"])
            changes.append([p, 25, "完成切走"])
        elif idx == 1:
            changes.append([p, 30, "完成切走"])
            logs.append([p, 27, "访问成功"])
        elif idx == 2:
            logs.append([p, 29, "访问成功"])
            changes.append([p, 29, "完成切走"])
        elif idx == 3:
            changes.append([p, 30, "计划切走"])
            logs.append([p, 21, "访问成功"])
        elif idx == 4:
            changes.extend([[p, 29, "完成回切"], [p, 30, "切走失败"]])
        elif idx == 5:
            changes.append([p, 30, "完成回切"])
            logs.append([p, 30, "访问成功"])
        for j in range(spec.noise):
            if j % 2:
                plans.append([p, 30 - j % 7, "计划切走" if j % 4 == 1 else "切走失败"])
            else:
                old.append([p, 20 - j % 12, "访问成功"])
    if spec.motif in ("cycle", "mix", "mesh"):
        cycle = node("service", "双向同步")
        link(shared, cycle)
        link(cycle, shared)
    if spec.motif in ("wrong", "mix"):
        decoy = node("project", "中继项目")
        link(decoy, root, "relay")
        link(root, spare)
        logs.extend([[decoy, 30, "访问成功"], [spare, 30, "访问成功"]])
    if spec.motif in ("nested", "mix"):
        # A project can itself be an upstream dependency. A visible device
        # can also require this database. Neither is a traversal boundary.
        first = next(
            n for n, kind, _ in graph["nodes"] if kind == "project" and n != spare
        )
        parent = node("project", "协作排期")
        link(parent, first)
        device = node("device", "渲染机")
        link(device, root)
        link(node("project", "预览站点"), device, "hosted_on")
        changes.append([parent, 28, "完成回切"])
    if spec.motif in ("scope", "mix"):
        hidden = node("project", "不可见样本", True)
        link(hidden, root)
        edge_hidden = node("project", "不可见连线")
        link(edge_hidden, root, hidden=True)
        expired = node("project", "到期登记")
        link(expired, root, until=100)
        link(node("service", "将到期支路"), root, until=150)
    dead = []
    for k in range(spec.width):
        n = node("service", f"独立服务{k + 1}", spec.motif == "hidden")
        link(n, root)
        dead.append(n)
    if spec.motif == "mesh":
        for a in dead:
            for b in dead:
                if a != b:
                    link(a, b)

    # Use permuted identities and listing orders. Unrelated growth must not
    # renumber the core projects or change the event ID for a given row.
    def ids(length, seed):
        items = list(range(1, length + 1))
        random.Random(seed).shuffle(items)
        return iter(items)

    base = len(graph["nodes"]) - len(dead) + 1
    all_nodes = list(ids(base - 1, spec.seed)) + list(
        range(base, len(graph["nodes"]) + 1)
    )
    mapping = {i + 1: v for i, v in enumerate(all_nodes)}
    for n in graph["nodes"]:
        n[0] = mapping[n[0]]
    noise_edges = spec.width * spec.width if spec.motif == "mesh" else spec.width
    edge_base = len(graph["edges"]) - noise_edges
    all_edges = list(ids(edge_base, spec.seed + 1)) + list(
        range(edge_base + 1, len(graph["edges"]) + 1)
    )
    for e in graph["edges"]:
        e[0], e[1], e[3] = all_edges[e[0] - 1], mapping[e[1]], mapping[e[3]]
    if private:
        graph["visible"] = [mapping[i] for i in mapping if i not in private]
    if blocked:
        graph["allowed"] = [v for i, v in enumerate(all_edges, 1) if i not in blocked]

    def ledger(rows, extra, code):
        rng = random.Random(spec.seed + ord(code))
        order = [
            (rng.random(), [f"{code}{n + 1}", f"n{mapping[p]}", day, what])
            for n, (p, day, what) in enumerate(rows + extra)
        ]
        return [row for _, row in sorted(order)]

    return (
        graph,
        mapping[root],
        {"log": ledger(logs, old, "r"), "change": ledger(changes, plans, "c")},
    )
