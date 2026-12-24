"""Paired cells. For each job, the model sees only the prompt and tools."""

from common import REMOTE, schedule
from menu import DEFAULT_LIMIT, MAX_BATCH, MAX_TOOLS, MODES

MAIN = (
    ("depth", 3),
    ("depth", 12),
    ("depth", 32),
    ("depth", 128),
    ("width", 32),
    ("width", 128),
    ("projects", 8),
    ("projects", 24),
    ("noise", 16),
    ("noise", 128),
    ("motif", "mix"),
    ("mix", 12),
    ("only", 32),
)
SHAPES = ("diamond", "parallel", "cycle", "wrong", "scope", "twins", "nested")
EXPAND = (
    ("projects", 16),
    ("projects", 24),
    ("projects", 33),
    ("projects", 64),
    ("width", 4096),
    ("mesh", 96),
    ("noise", 1500),
)


def cell(
    axis, size, method, seed=17, cap=MAX_TOOLS, batch=MAX_BATCH, limit=DEFAULT_LIMIT
):
    assert method in MODES and cap > 0 and batch in (1, 3)
    return {
        "axis": axis,
        "size": size,
        "method": method,
        "seed": seed,
        "cap": cap,
        "batch": batch,
        "limit": limit,
    }


def cells(plan):
    if plan == "pressure":
        for a, s in MAIN:
            for method in ("split", "bulk", "group", "short", "choice"):
                yield cell(a, s, method)
        for s in SHAPES:
            for method in ("bulk", "short"):
                yield cell("motif", s, method)
    elif plan == "walk":
        for a, s in (
            ("depth", 3),
            ("depth", 11),
            ("depth", 12),
            ("depth", 13),
            ("motif", "mix"),
            ("only", 4),
        ):
            yield cell(a, s, "step")
        for a, s in (("depth", 3), ("depth", 11), ("only", 4)):
            yield cell(a, s, "step", batch=1)
        for a, s in (
            ("depth", 12),
            ("depth", 32),
            ("width", 32),
            ("width", 106),
            ("width", 107),
            ("width", 108),
            ("motif", "mix"),
        ):
            for method in ("page", "grow"):
                yield cell(a, s, method)
        # At 12 hops plus the other project, 14 reached nodes and 2 ledgers.
        for cap in (15, 17):
            yield cell("depth", 12, "step", cap=cap)
        for cap in (15, 17):
            yield cell("width", 107, "page", cap=cap)
    elif plan == "extreme":
        for a, levels in (
            ("depth", (256, 512, 1024)),
            ("width", (512, 1300)),
            ("mesh", (48,)),
            ("noise", (512, 900)),
            ("projects", (48, 96, 160)),
            ("mix", (32, 64, 128)),
        ):
            for s in levels:
                for method in ("bulk", "group", "short"):
                    yield cell(a, s, method)
        for a, s in (("depth", 512), ("noise", 900), ("mix", 64), ("projects", 96)):
            for method in ("paths", "recent", "index", "choice"):
                yield cell(a, s, method)
    elif plan == "output":
        for n in (24, 48, 96, 160, 256):
            for method in ("short", "lists"):
                for seed in (24, 53):
                    yield cell("projects", n, method, seed=seed)
        for a, s in (("projects", 24), ("depth", 128)):
            for method in ("group", "short"):
                for limit in (96, 1200, 4096):
                    yield cell(a, s, method, limit=limit, seed=24)
    elif plan == "drill":
        for a, s in (
            ("projects", 3),
            ("projects", 15),
            ("projects", 16),
            ("projects", 24),
            ("motif", "mix"),
            ("noise", 128),
        ):
            for method in ("short", "plus", "choice", "bulk"):
                for ask in ("one", "all"):
                    yield {**cell(a, s, method), "expand": ask}
    elif plan == "expand":
        for axis, size in EXPAND:
            for method in ("plus", "many", "group"):
                yield {**cell(axis, size, method, seed=97), "expand": "all"}
    elif plan == "explicit":
        for seed in (211, 317):
            for axis, size in (*EXPAND, ("mix", 64)):
                for method in ("recent", "many"):
                    for ask in ("all", "one") if size == 64 else ("all",):
                        yield {**cell(axis, size, method, seed=seed), "expand": ask}
    elif plan == "latency":
        for n in (160, 192, 224, 256, 384):
            for method in ("short", "lists"):
                for delay in (65, 180) if n in (160, 256, 384) else (65,):
                    yield {
                        **cell("projects", n, method, seed=71),
                        "read_timeout": delay,
                    }
    elif plan == "edge":
        for a, levels in (
            ("depth", (32767, 32768)),
            ("width", (32763, 32764)),
            ("mesh", (180, 181)),
            ("noise", (4096,)),
        ):
            for size in levels:
                yield cell(a, size, "short")
        for size in (1479, 1480):
            yield cell("depth", size, "bulk")
    else:
        raise ValueError(plan)


def jobs(plan, with_panel=False):
    inputs = list(cells(plan))
    if with_panel:
        # In output, 24 projects / seed 24 / short / 1200 appears once in
        # each of two designs. Preserve the original shuffled slot assignment.
        panels = (
            ["volume" if i < 20 else "request" for i in range(len(inputs))]
            if plan == "output"
            else [plan] * len(inputs)
        )
        inputs = [dict(j, panel=panel) for j, panel in zip(inputs, panels)]
    return schedule(inputs, REMOTE, 1, 41053)
