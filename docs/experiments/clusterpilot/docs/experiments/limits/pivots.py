"""Try another known object inside one task. No label or hidden path is available here."""

import link_trial
from common import REMOTE, compact, fields, schedule
from host import convert
from menu import STRING, fn
from pair import pair_graph
from routes import ask
from verdict import project

ORIGINAL = (
    "plain",
    "host",
    "concept",
    "relay",
    "crowd_out",
    "crowd_in",
    "gap_out",
    "gap_in",
    "crowd_both",
)
EXTRA = (
    "copy_gap",
    "copy_denied",
    "copy_hidden",
    "copy_expired",
    "copy_relay",
    "middle",
    "device",
    "ordinary",
    "distractor",
    "two",
    "four",
    "nine",
    "cycle_busy",
    "direct",
    "different",
)
CASES = (*ORIGINAL, *EXTRA)
METHODS = ("route", "nearby", "explained")
MAX_NEIGHBORS = 4
NOTE = "项目经副本可达也算依赖。某个副本不通只排除这一支，不能排除整个项目。"


def workspace(case):
    if case in ORIGINAL:
        return link_trial.workspace(case)
    assert case in EXTRA
    mode = case.removeprefix("copy_") if case.startswith("copy_") else "plain"
    if case == "cycle_busy":
        mode = "cycle"
    seed = 319 + 3 * EXTRA.index(case)
    size = 512 if case != "direct" else 20
    graph, src, dst = pair_graph(9, size, size, mode, seed)
    edges = graph["edges"]
    atoms = {n[0]: n for n in graph["nodes"]}
    if case == "middle":
        head = edges[1][3]
        tail = next(e[1] for e in edges if e[3] == dst)
        for edge in edges[-2 * size :]:
            if edge[1] == src:
                edge[1] = head
            else:
                assert edge[3] == dst
                edge[3] = tail
    elif case == "device":
        edges[1][2] = "hosted_on"
        atoms[edges[1][3]][1] = "device"
    elif case in ("ordinary", "distractor"):
        edges[0][2] = "requires"
        atoms[edges[0][3]][1] = "service"
    if case == "direct":
        edges.append([len(edges) + 1, src, "requires", dst, None])
    n = {"distractor": 1, "two": 1, "four": 3, "nine": 8, "different": 8}.get(case, 0)
    for extra in edges[-2 * size :][:n]:
        assert extra[1] == src
        extra[2] = "has_copy"
        atoms[extra[3]][1] = "replica"
    return graph, src, dst


def nearby(reader, src, kind="has_copy", cap=link_trial.SCANS):
    req = {
        "op": "explore",
        "walk": {
            "root": {"at": reader.at, "id": src},
            "steps": [{"direction": "outgoing", "kind": kind}],
            "repeat": False,
        },
        "budget": {"scans": cap, "output": MAX_NEIGHBORS},
    }
    r = reader.line(compact(req))
    a = r["value"]
    assert "error" not in a and not a["unknown"] and len(a["links"]) <= MAX_NEIGHBORS
    assert all(s == src and (not kind or role == kind) for _, s, role, _ in a["links"])
    return a, r["us"]


def jobs(on_device=False):
    assert not on_device and len(CASES) == 24
    return schedule(
        [{"case": c, "method": m} for c in CASES for m in METHODS], REMOTE, 1, 77419
    )


def options(job):
    spec = link_trial.options(dict(job, method="route"))
    if job["method"] != "route":
        desc = (
            "只查所选项目最多四个可见副本。links 为 [关系号,项目,has_copy,副本]。"
            "副本号可用于 dependency_route 的 from。truncated 表示未列完。"
        )
        if job["method"] == "explained":
            desc += NOTE
        spec["tools"].insert(1, fn("copies", desc, fields({"project": STRING})))
    return spec


class Tools(link_trial.Tools):
    def __init__(self, k, src, dst, method):
        super().__init__(k, src, dst, "route")
        self.extra = method != "route"
        self.starts = {}

    def call(self, action):
        op, args = action
        if self.extra and op == "copies" and args == {"project": f"n{self.src}"}:
            a, _ = nearby(self.k, self.src)
            self.starts.update({f"n{v}": v for _, _, _, v in a["links"]})
            self.reads += 1
            self.scans += a["scans"]
            return {"links": convert(a)[1], "truncated": a["truncated"]}
        if (
            op == "dependency_route"
            and set(args) == {"from", "to", "reverse"}
            and isinstance(args["from"], str)
            and args["from"] in self.starts
            and args["to"] == f"n{self.dst}"
            and type(args["reverse"]) is bool
        ):
            start = self.starts[args["from"]]
            a, _ = ask(
                self.k,
                start,
                self.dst,
                args["reverse"],
                link_trial.SCANS,
                link_trial.WIDTH,
            )
            self.reads += 1
            self.scans += a["scans"]
            return project(a, start, self.dst, "ids")
        return super().call(action)


def run(job, send=None, saved=None):
    return link_trial.run(job, send, saved, sample=workspace, menu=options, tools=Tools)
