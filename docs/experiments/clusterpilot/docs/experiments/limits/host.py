"""Read-only host. It knows what tools saw, never what answer will pass."""

from collections import defaultdict

from common import compact, digest
from menu import MODES, PARAMS
from projection import latest, paths
from shared_paths import SharedPaths

PAGE_CAP = 256
BYTE_CAP = 96 * 1024
INTERNAL_WIDTH = 128


def node(x):
    return "n" + str(x)


def convert(a):
    return (
        [[node(n), kind["entity"], title] for n, kind, title in a["nodes"]],
        [["e" + str(e), node(s), kind, node(t)] for e, s, kind, t in a["links"]],
    )


class Host:
    def __init__(self, k, job, root, ledgers):
        self.k = k
        self.job = job
        self.root = node(root)
        self.ledgers = ledgers
        self.seen = {self.root: root}
        self.exposed = {self.root}
        self.pending = {}
        self.refs = {}
        self.pages = []
        self.calls = 0
        self.bytes = 0
        self.full = False
        self.expanded = set()
        self.tables = set()
        self.lookups = 0
        self.inspects = 0
        self.fail = None
        self.seq = 0

    def fetch(self, key, per, cursor=None, hop=False):
        if len(self.pages) >= PAGE_CAP:
            self.fail = "page_cap"
            return None
        response, _ = self.k.query(self.seen[key], per, cursor=cursor, hop=hop)
        if "error" in response:
            self.fail = response["error"]
            return None
        for n, _, _ in response["nodes"]:
            self.seen[node(n)] = n
        self.pages.append(
            [
                key,
                "step" if hop else "deep",
                per,
                response["scans"],
                response["until"],
                response["truncated"],
                digest({k: v for k, v in response.items() if k != "cursor"}),
            ]
        )
        return response

    def single(self, key, per, hop=False, cursor=None):
        response = self.fetch(key, per, cursor, hop)
        if response is None:
            return {"error": self.fail}
        nodes, links = convert(response)
        value = {"nodes": nodes, "links": links, "truncated": response["truncated"]}
        if response["cursor"]:
            self.seq += 1
            value["next"] = f"q{self.seq}"
            width = min(per * 2, 512) if self.job["method"] == "grow" else per
            self.pending[value["next"]] = (key, width, hop, response["cursor"])
        elif hop:
            self.expanded.add(key)
        else:
            self.full = True
        return value

    def all_graph(self):
        nodes = []
        links = []
        cursor = None
        while True:
            a = self.fetch(self.root, INTERNAL_WIDTH, cursor)
            if a is None:
                return {"error": self.fail}
            objs, edges = convert(a)
            nodes += objs
            links += edges
            cursor = a["cursor"]
            if cursor is None:
                self.full = True
                return {"nodes": nodes, "links": links, "truncated": False}

    def table(self, name):
        self.tables.add(name)
        self.lookups += 1
        return self.ledgers[name]

    def collect(self, name):
        graph = self.all_graph()
        if self.fail or name == "graph":
            return graph
        if name == "short" and self.job.get("shared_paths"):
            self.refs = SharedPaths(self.root, graph)
            return self.refs.short(self.table("log"), self.table("change"))
        tables = {t: self.table(t) for t in ("log", "change")}
        if name == "bulk":
            return {**graph, **tables}
        routes = paths(self.root, graph["nodes"], graph["links"])
        if name == "paths":
            return {"paths": routes, **tables}
        rows = []
        grouped = defaultdict(list)
        for table in tables.values():
            for record in table:
                grouped[record[1]].append(record)
        index = {v[0]: v for v in graph["links"]}
        objects = {v[0]: v for v in graph["nodes"]}
        for n, (key, title, path) in enumerate(routes, 1):
            records = grouped[key]
            if name in ("recent", "short"):
                records = latest(records)
            if name in ("index", "short"):
                ref = f"p{n}"
                edges = [index[e] for e in path]
                self.refs[ref] = {
                    "links": edges,
                    "nodes": [objects[key]] + [objects[e[3]] for e in edges],
                }
                rows.append([key, title, ref, len(path), records])
            else:
                rows.append([key, title, path, records])
        return {"rows": rows}

    def call(self, action, available):
        self.calls += 1
        name, args = action
        if name == "inspect_many" and name in MODES[self.job["method"]]:
            refs = args.get("paths")
            if (
                set(args) != {"paths"}
                or not isinstance(refs, list)
                or not 1 <= len(refs) <= 32
                or not all(isinstance(v, str) and v in available[2] for v in refs)
                or len(set(refs)) != len(refs)
            ):
                return {"error": "expected 1 to 32 distinct known paths"}
            self.inspects += len(refs)
            expanded = []
            for ref in refs:
                path = self.refs[ref]
                expanded.append(
                    [path["nodes"][0][0], ref, [e[0] for e in path["links"]]]
                )
            return {"paths": expanded}
        param = PARAMS.get(name, "database")
        if (
            name not in MODES[self.job["method"]]
            or set(args) != {param}
            or not isinstance(args[param], str)
        ):
            return {"error": "invalid arguments"}
        key = args[param]
        if name == "step":
            if key not in available[0]:
                return {"error": "unknown node"}
            return self.single(key, 128, True)
        if name == "more":
            if key not in available[1] or key not in self.pending:
                return {"error": "unknown page"}
            return self.single(*self.pending.pop(key))
        if name == "inspect":
            if key not in available[2]:
                return {"error": "unknown path"}
            self.inspects += 1
            return self.refs[key]
        if key != self.root:
            return {"error": "unknown database"}
        if name == "page":
            return self.single(key, 8)
        if name in ("log", "change"):
            return {name: self.table(name)}
        return self.collect(name)

    def batch(self, actions):
        available = (self.exposed.copy(), set(self.pending), set(self.refs))
        results = []
        for action in actions:
            result = self.call(action, available)
            size = len(compact(result).encode())
            if self.bytes + size > BYTE_CAP:
                self.fail = "byte_cap"
                result = {"error": "byte_cap", "required": size}
            else:
                self.bytes += size
                for field in ("nodes", "paths", "rows"):
                    self.exposed.update(row[0] for row in result.get(field, []))
            results.append(result)
            if self.fail:
                break
        return results

    def record(self):
        return {
            "calls": self.calls,
            "bytes": self.bytes,
            "reads": self.lookups,
            "inspects": self.inspects,
            "full": self.full,
            "expanded": sorted(self.expanded),
            "tables": sorted(self.tables),
            "pages": self.pages,
            "paths": self.refs.record()
            if isinstance(self.refs, SharedPaths)
            else {k: [e[0] for e in a["links"]] for k, a in self.refs.items()},
        }
