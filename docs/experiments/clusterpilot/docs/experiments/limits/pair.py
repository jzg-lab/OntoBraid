"""Synthetic two-point questions and permission-scoped partial exploration."""

import random
from collections import deque

from common import digest

LINKS = ("requires", "hosted_on", "has_copy")
METHODS = ("from_project", "from_database", "both")
LIMIT = 256


def pair_graph(depth, fan_out, fan_in, shape, seed):
    assert depth >= 3
    g = {
        "nodes": [[1, "project", "星禾"], [2, "database", "档案库"]],
        "edges": [],
        "visible": None,
        "allowed": None,
        "mapped": False,
    }

    def node(kind):
        n = len(g["nodes"]) + 1
        g["nodes"].append([n, kind, f"中间对象{n}"])
        return n

    def connect(a, b, kind="requires", until=None):
        n = len(g["edges"]) + 1
        g["edges"].append([n, a, kind, b, until])
        return n

    chain = [1, node("replica")] + [node("service") for _ in range(depth - 2)] + [2]
    mid = depth // 2
    restricted = None
    for i, (a, b) in enumerate(zip(chain, chain[1:])):
        role = "has_copy" if i == 0 else "requires"
        if i == mid:
            if shape == "gap":
                continue
            if shape == "reverse":
                a, b = b, a
            if shape == "relay":
                role = "relay"
        k = connect(a, b, role, 100 if i == mid and shape == "expired" else None)
        if i == mid and shape == "denied":
            restricted = k
    if shape in ("cycle", "duplicate", "hidden", "relay"):
        connect(chain[-2], chain[1])
        connect(2, 1)
        if shape == "duplicate":
            connect(1, chain[1], "has_copy")
            connect(chain[1], chain[2])
    for _ in range(fan_out):
        connect(1, node("service"))
    for _ in range(fan_in):
        connect(node("service"), 2)

    def shuffled(n):
        keys = list(range(1, n + 1))
        random.Random(seed + n).shuffle(keys)
        return dict(enumerate(keys, 1))

    ns = shuffled(len(g["nodes"]))
    es = shuffled(len(g["edges"]))
    for obj in g["nodes"]:
        obj[0] = ns[obj[0]]
    for e in g["edges"]:
        e[0], e[1], e[3] = es[e[0]], ns[e[1]], ns[e[3]]
    if shape == "hidden":
        g["visible"] = [v for key, v in ns.items() if key != chain[mid]]
    if restricted:
        g["allowed"] = [v for key, v in es.items() if key != restricted]
    return g, ns[1], ns[2]


def trace(left, right, meet):
    via = []
    pos = meet
    while left[pos] is not None:
        pos, edge = left[pos]
        via.append(edge)
    via.reverse()
    pos = meet
    while right[pos] is not None:
        pos, edge = right[pos]
        via.append(edge)
    return via


def verify(reader, src, dst, method, limit=LIMIT, width=128):
    """A positive needs a witness. A negative needs one exhausted side."""
    queues = [deque([(src, None)]), deque([(dst, None)])]
    paths = [{src: None}, {dst: None}]
    pages = []
    us = 0

    def result(status, via=None):
        return {
            "status": status,
            "via": via,
            "pages": len(pages),
            "scans": sum(p[2] for p in pages),
            "out_pages": sum(p[0] == 0 for p in pages),
            "us": us,
            "trace": digest(pages),
        }

    for i in range(limit):
        if method == "both":
            direction = min((0, 1), key=lambda side: (len(queues[side]), side != i % 2))
        else:
            direction = METHODS.index(method)
        queue = queues[direction]
        seen = paths[direction]
        obj, cursor = queue.popleft()
        page, t = reader.query(
            obj, width=width, hop=True, outgoing=direction == 0, cursor=cursor
        )
        us += t
        assert not page.get("error") and not page["unknown"]
        pages.append((direction, obj, page["scans"], page["truncated"], page["links"]))
        if page["cursor"]:
            queue.appendleft((obj, page["cursor"]))
        for key, start, kind, end in page["links"]:
            if kind not in LINKS:
                continue
            other = end if direction == 0 else start
            if other in seen:
                continue
            seen[other] = (obj, key)
            if other in paths[1 - direction]:
                return result("found", trace(*paths, other))
            queue.append((other, None))
        if not queue:
            return result("absent")
    return result("incomplete")


def paged(reader, src, dst, method, limit=LIMIT, width=128):
    """Interleave two native traversals. Inspect only returned edges."""
    paths = [{src: None}, {dst: None}]
    cursors = [None, None]
    opened = [set(), set()]
    pages = []
    us = 0

    def result(status, via=None):
        return {
            "status": status,
            "via": via,
            "pages": len(pages),
            "scans": sum(p[1] for p in pages),
            "out_pages": sum(p[0] == 0 for p in pages),
            "us": us,
            "trace": digest(pages),
        }

    for i in range(limit):
        if method == "frontier":
            direction = min(
                (0, 1), key=lambda d: (len(paths[d]) - len(opened[d]), d != i % 2)
            )
        else:
            direction = i % 2 if method == "both" else METHODS.index(method)
        seen = paths[direction]
        page, t = reader.query(
            (src, dst)[direction],
            width=width,
            outgoing=direction == 0,
            cursor=cursors[direction],
        )
        us += t
        assert not page.get("error") and not page["unknown"]
        pages.append((direction, page["scans"], page["truncated"], page["links"]))
        cursors[direction] = page["cursor"]
        for key, start, kind, end in page["links"]:
            assert kind in LINKS
            here, other = (start, end) if direction == 0 else (end, start)
            assert here in seen
            opened[direction].add(here)
            if other in seen:
                continue
            seen[other] = (here, key)
            if other in paths[1 - direction]:
                return result("found", trace(*paths, other))
        if not page["truncated"]:
            return result("absent")
    return result("incomplete")
