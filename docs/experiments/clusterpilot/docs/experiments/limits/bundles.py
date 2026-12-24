"""Question-specific, lossless grouping of identical *observations*. No state inference."""

import random
from collections import defaultdict

from common import compact, digest
from fixtures import generate, shape
from host import Host
from projection import latest, paths

LEVELS = (24, 48, 96, 160, 256, 1024, 4096, 16384, 24575, 24576)
CHANGES = ("conflict", "remove", "duplicate", "old")


def cases():
    for seed in (24, 53):
        for n in LEVELS:
            yield "projects", n, seed, "none"
        for n in (96, 4096):
            for change in CHANGES:
                yield "projects", n, seed, change
        for a, s in (("only", 16), ("motif", "mix"), ("motif", "twins"), ("mix", 12)):
            yield a, s, seed, "none"


def fixture(j):
    g, root, ledgers = generate(shape(j["axis"], j["size"], j["seed"]))
    if j["change"] == "none":
        return g, root, ledgers, None
    # Choose a visible project with a single current success. Neither the target
    # nor the variation name is provided to the assistant.
    events = defaultdict(list)
    for source in ledgers.values():
        for row in source:
            events[row[1]].append(row)
    target = next(
        p
        for p in sorted(events)
        if [r[2:] for r in latest(events[p])] == [[29, "访问成功"]]
    )
    if j["change"] == "conflict":
        ledgers["change"].append(["c900001", target, 29, "完成切走"])
    elif j["change"] == "remove":
        ledgers = {
            k: [row for row in rows if row[1] != target] for k, rows in ledgers.items()
        }
    elif j["change"] == "duplicate":
        ledgers["log"].append(["r900002", target, 29, "访问成功"])
    elif j["change"] == "old":
        ledgers["change"].append(["c900003", target, 23, "完成切走"])
    else:
        raise ValueError(j["change"])
    return g, root, ledgers, target


class Grouped:
    def __init__(self, k, job, root, ledgers):
        self.job = job
        self.host = Host(k, job, root, ledgers)
        self.map = {}
        self.summary = None
        self.covered = False
        self.ledger_bytes = 0

    def query(self, db):
        if db != self.host.root:
            return {"error": "unknown database"}
        if self.summary is not None:
            return self.summary
        graph = self.host.all_graph()
        if self.host.fail:
            return {"error": self.host.fail}
        ledger = defaultdict(list)
        for source in ("log", "change"):
            records = self.host.table(source)
            self.ledger_bytes += len(compact(records).encode())
            for rec in records:
                ledger[rec[1]].append(rec)
        all_paths = paths(self.host.root, graph["nodes"], graph["links"])
        indexed = {e[0]: e for e in graph["links"]}
        sets = defaultdict(list)
        for key, title, via in all_paths:
            records = latest(ledger[key])
            signature = tuple(sorted({r[-1] for r in records}))
            sets[signature].append([key, title, [indexed[e] for e in via], records])
        signatures = sorted(sets)
        rng = random.Random(self.job["seed"] * 1009 + len(all_paths))
        rng.shuffle(signatures)
        refs = rng.sample(range(100, 999), len(signatures))
        groups = []
        for tag, signature in zip(refs, signatures):
            alias = f"g{tag}"
            rows = sets[signature]
            self.map[alias] = rows
            groups.append([alias, len(rows), list(signature)])
        self.summary = {
            "projects": len(all_paths),
            "groups": groups,
            "truncated": False,
        }
        self.covered = True
        return self.summary

    def expand(self, key, start):
        if (
            not isinstance(key, str)
            or key not in self.map
            or type(start) is not int
            or not 0 <= start < len(self.map[key])
        ):
            return {"error": "unknown group or offset"}
        end = start + 8
        return {
            "group": key,
            "rows": self.map[key][start:end],
            "next": end if end < len(self.map[key]) else None,
        }

    def project_report(self, report):
        # Only dereference the groups the model actually put in its final answer.
        # In particular, partial output can never cause automatic delivery.
        if (
            not self.covered
            or not isinstance(report, dict)
            or set(report) != {"answer", "outside"}
        ):
            return None
        if not isinstance(report["answer"], list) or report["outside"] != "未知":
            return None
        seen = set()
        result = []
        for entry in report["answer"]:
            if not isinstance(entry, dict) or set(entry) != {"group", "state"}:
                return None
            key = entry["group"]
            if (
                type(key) is not str
                or key not in self.map
                or key in seen
                or entry["state"] not in ("在用", "已迁", "未知")
            ):
                return None
            seen.add(key)
            result.extend(
                [obj, name, entry["state"], via, proof]
                for obj, name, via, proof in self.map[key]
            )
        if seen != self.map.keys():
            return None
        return sorted(result)

    def record(self, report):
        rows = self.project_report(report)
        return {
            "pages": len(self.host.pages),
            "page_hash": digest(self.host.pages),
            "scans": sum(p[3] for p in self.host.pages),
            "reads": self.host.lookups,
            "groups": len(self.map),
            "coverage": self.covered,
            "ledger_bytes": self.ledger_bytes,
            "projects": None if not self.covered else self.summary["projects"],
            "mapping": digest(self.map),
            "rendered": None if rows is None else digest(rows),
            "output_bytes": 0 if rows is None else len(compact(rows).encode()),
        }
