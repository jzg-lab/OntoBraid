"""Offline cross-checks and paired outcomes. Requires only the standard library."""

import gzip
import hashlib
import json
import statistics
import sys
from collections import Counter
from pathlib import Path

import measurements

sys.path.insert(1, str(Path(__file__).resolve().parent.parent / "relations"))
from stability import paired

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "relations/results"

ARMS = (
    "after",
    "live",
    "literal",
    "shuffled",
    "length",
    "priority",
    "focused",
    "terminal",
    "closed",
    "loose",
    "ordered",
)
NATURAL = ("independent", "linked", "route", "residual", "senses")


def require(ok, where):
    if not ok:
        raise ValueError(where)


def verify_manifest(root):
    names = set()
    for entry in (root / "SHA256SUMS").read_text().splitlines():
        h, name = entry.split("  ")
        require(
            Path(name).name == name
            and name not in names
            and not (root / name).is_symlink(),
            "manifest",
        )
        require(hashlib.sha256((root / name).read_bytes()).hexdigest() == h, name)
        names.add(name)
    require(
        names | {"SHA256SUMS"} == {p.name for p in root.iterdir()}, "untracked result"
    )


def load(root, name):
    with gzip.open(root / (name + ".jsonl.gz")) as f:
        return list(map(json.loads, f))


def table(root, name):
    items = load(root, name)
    keyed = {r["key"]: r for r in items}
    require(len(keyed) == len(items), name + " duplicate key")
    return keyed


def total(items, field):
    return sum(x[field] for x in items)


def compare(items, before, after, metric):
    return paired(
        [r["out"][after][metric] - r["out"][before][metric] for r in items],
        [r["question"] for r in items],
    )


def questions(root, protocol):
    data = table(root, "questions")
    residual = table(root, "residual")
    walks = table(root, "walks")
    repeat = table(root, "recheck")
    ordered = table(root, "ordered")
    keys = {f"{i}.{j}" for i in range(8) for j in range(100)}
    require(
        data.keys()
        == residual.keys()
        == walks.keys()
        == repeat.keys()
        == ordered.keys()
        == keys,
        "incomplete MAB run",
    )
    require(len({x["question"] for x in data.values()}) == 760, "question clusters")
    require(
        Counter(x["audit"] for x in data.values())
        == {"match": 730, "different": 52, "missing_edge": 18},
        "audit",
    )
    for previous, arm in [("ordered", "live"), ("late_ordered", "after")]:
        prior = table(OLD, previous)
        require(set(prior) == keys, previous)
        for k, r in prior.items():
            current = data[k]
            require(
                all(current[z] == r[z] for z in ("group", "steps", "audit")),
                k + " drift",
            )
            require(
                all(
                    current["out"][arm][z] == r[z]
                    for z in (
                        "request",
                        "response",
                        "hit",
                        "strict",
                        "tokens",
                        "count",
                        "coverage",
                    )
                ),
                k + " replay",
            )
    calls = {}
    for k, r in data.items():
        out = r["out"]
        require(set(out) == set(ARMS[:-3]), k + " methods")
        require(
            out["shuffled"] == out["live"]
            and out["focused"]["count"] == out["length"]["count"],
            k + " controls",
        )
        c = residual[k]
        require(c["terms"] <= c["unused"], k + " vocabulary")
        require(
            bool(r["selected"]["focused"]) == (out["terminal"]["request"] is None),
            k + " selection",
        )
        for arm, field in [("closed", "unused"), ("loose", "terms")]:
            require(
                c[arm] == bool(r["selected"]["focused"] and not c[field]), k + " policy"
            )
            out[arm] = out["terminal" if c[arm] else "priority"]
            rerun = repeat[k]["out"][arm]
            require(
                set(rerun) == {"request", "response", "tokens", "hit", "strict"}
                and all(out[arm][z] == v for z, v in rerun.items()),
                k + " independent rerun",
            )
        item = ordered[k]
        require(item.pop("key") == k, "ordered key")
        if item["request"] is not None:
            require(
                all(out["priority"][z] == v for z, v in item.items()),
                k + " ordered fallback",
            )
        out["ordered"] = item
        require(("_mh_" in r["group"]) == (int(k.split(".")[0]) < 4), "question order")
        for a, x in out.items():
            require(
                0 <= x["strict"] <= x["hit"] <= 1 and 1 <= x["count"] <= 8, k + " score"
            )
            if x["request"] is None:
                require(
                    x["tokens"] == 0
                    and a in ("terminal", "loose", "closed", "ordered"),
                    k + " direct",
                )
            else:
                require(
                    x["tokens"] > 0
                    and calls.setdefault(x["request"], x["response"]) == x["response"],
                    k + " model",
                )
        m = walks[k]["modes"]
        for a in ("checked", "strict", "step"):
            require(
                m[a]["confirmed"] + m[a]["blocked"] == m[a]["scans"],
                k + " observations",
            )
        require(
            m["strict"]["confirmed"]
            == m["checked"]["confirmed"]
            >= walks[k]["paths"]
            == m["step"]["confirmed"],
            k + " walks",
        )
    require(protocol["qa"]["unique"] == len(calls) == 2039, "model requests")
    return list(data.values()), list(walks.values())


def project(root):
    before = load(root, "project")
    after = load(root, "published")
    require(
        [p["task"] for p in before]
        == [
            "old-unchecked",
            "old",
            "upgrade-seen",
            "upgrade",
            "rollback-seen",
            "rollback",
            "restored-unchecked",
            "restored",
        ],
        "switch order",
    )
    require(
        [p["task"] for p in after] == ["old", "upgrade", "rollback", "restored"],
        "publication order",
    )
    keys = {(i, d) for i in range(1, 151) for d in ("incoming", "outgoing")}
    expected = {}
    for p in before + after:
        require(
            set(p["modes"]) == {"registered", "checked", "strict"}, "query policies"
        )
        new = p["task"] in {"upgrade", "upgrade-seen", "restored", "restored-unchecked"}
        for queries in p["modes"].values():
            require(
                len(queries) == 300
                and {(x["root"], x["direction"]) for x in queries} == keys,
                "queries",
            )
            for x in queries:
                key = new, x["root"], x["direction"]
                require(
                    expected.setdefault(key, x["expected"]) == x["expected"],
                    "oracle changed",
                )
                require(
                    x["exact"]
                    == (x["result"] == x["expected"])
                    == (
                        sum(
                            x[k]
                            for k in (
                                "extra",
                                "missing",
                                "changed_distance",
                                "changed_edges",
                            )
                        )
                        == 0
                    ),
                    "topology",
                )
    for i, p in enumerate(after):
        require(
            p["revision"] == i + 1 and not p["partial"] and p["pending"] == 0,
            "published",
        )
        n = 64 if i else 401
        require(
            p["sync"]
            == {
                "keys": n,
                "withdrawn": 64 if i == 2 else 0,
                "operations": n,
                "actions": 2,
                "consistent": n,
            },
            "reviewed delta",
        )
        require(
            all(
                x["exact"] and not x["blocked"] for m in p["modes"].values() for x in m
            ),
            "post-reopen",
        )
    return before, after


def host(root, protocol, candidate="currentpaths", name="host"):
    old, new = (protocol["host"]["runs"][name] for name in ("initialpaths", candidate))
    require(
        all(
            old[k] == new[k]
            for k in [
                "schema",
                "variant",
                "model",
                "head",
                "profile",
                "repeat",
                "questions",
                "order",
                "environment",
            ]
        ),
        "host changed",
    )
    require(
        all(
            old["source"][s] == new["source"][s] for s in ("runner", "driver", "judge")
        ),
        "grading differences",
    )
    require(
        old["source"]["product"] != new["source"]["product"]
        and old["binary"] != new["binary"],
        "candidate not measured",
    )
    for side in [old, new]:
        require(
            side["finish"]["source_unchanged"] and side["finish"]["attempts"] == 408,
            "unfinished run",
        )
    comp = protocol["host"]["comparison"]
    require(
        comp["comparable"] == 408
        and not any(
            comp[s] for s in ("changed", "added", "removed", "incompatible", "errors")
        ),
        "incompatible host",
    )
    require(
        comp["base"] == "initialpaths" and comp["new"] == candidate,
        "host comparison ids",
    )
    require(
        comp["product_changed"] and comp["binaries_changed"], "host target unchanged"
    )
    require(
        old["model"]
        == json.loads((OLD / "host.json").read_text())["graphbaseline"]["model"],
        "model drift",
    )
    require(comp["gate"] == 1 and len(comp["critical"]) == 12, "risk gate")
    require(
        all(
            not ids
            for group, ids in comp["groups"].items()
            if group not in ("stable_pass", "stable_fail")
        ),
        "case movement",
    )
    checks = table(root, name)
    require(
        len(checks) == 408
        and set(checks)
        == set(comp["groups"]["stable_pass"] + comp["groups"]["stable_fail"]),
        "host case set",
    )
    for tag in ("initialpaths", candidate):
        results = [r[tag] for r in checks.values()]
        require(
            all(
                r["status"] == ("pass" if r["passed"] else "fail") and not r["errors"]
                for r in results
            ),
            "case status",
        )
        suites = list(protocol["host"]["runs"][tag]["suites"].values())
        for field in (
            "passed",
            "errors",
            "critical",
            "calls",
            "tokens",
            "pi_tokens",
            "pi_calls",
            "tools",
            "reads",
            "edits",
        ):
            require(
                total(results, field) == total(suites, field), "host total " + field
            )
        require(
            {k for k, r in checks.items() if r[tag]["passed"]}
            == set(comp["groups"]["stable_pass"]),
            "pass/fail shift",
        )
        require(
            {k for k, r in checks.items() if r[tag]["critical"]}
            == set(comp["critical"]),
            "critical change",
        )
    selected = json.loads((OLD / "selection.json").read_text())
    sha = hashlib.sha256(
        json.dumps(
            selected, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode()
    ).hexdigest()
    require(len(selected) == 200 and sha == protocol["host"]["selection"], "CL-Bench")
    return comp


def natural(root):
    rows = table(root, "passages")
    require(
        len(rows) == len({r["question"] for r in rows.values()}) == 1000,
        "natural count",
    )
    require(
        not set(rows) & {str(r["index"]) for r in load(OLD, "passage")}, "prior cases"
    )
    seen = {}
    for r in rows.values():
        require(set(r["out"]) == set(NATURAL), "paragraph arms")
        for v in r["out"].values():
            require(
                0 <= v["em"] <= 1 and 0 <= v["f1"] <= 1 and v["tokens"] > 0,
                "natural score",
            )
            require(
                seen.setdefault(v["request"], v["response"]) == v["response"],
                "inconsistent prediction",
            )
    require(len(seen) == 1351, "unique paragraph requests")
    return list(rows.values())


def semantic(root):
    rows = table(root, "meaning")
    names = {r["family"] for r in rows.values()}
    require(
        len(names) == 32
        and set(rows) == {f"{n}.{f}" for n in range(16) for f in names},
        "intent keys",
    )
    for item in rows.values():
        require(set(item["out"]) == {"closed", "loose", "ordered"}, "intent methods")
        for value in item["out"].values():
            require(
                value
                in (
                    ("right", "wrong", "miss") if item["single"] else ("defer", "wrong")
                ),
                "single-value classification",
            )
    return {
        k: Counter(r["out"][k] for r in rows.values())
        for k in ("closed", "loose", "ordered")
    }


def topology(root):
    records = table(root, "topology")
    require(
        len(records) == 776 and len({r["input"] for r in records.values()}) == 33,
        "graph samples",
    )
    shapes = Counter()
    for key, r in records.items():
        workspace, node, direction, mode = key.split(".")
        require(
            r["mode"] == mode and direction in ("outgoing", "incoming"), "walk identity"
        )
        require(
            0 <= r["registered"] + r["blocked"] <= r["scans"]
            and (
                mode == "when_observed"
                or mode == "require_observed"
                and not r["registered"]
            ),
            "scope",
        )
        require(
            r["expected"] == r["actual"]
            and r["small_calls"] == max(1, (r["scans"] + r["page"] - 1) // r["page"]),
            "closure",
        )
        require(0 <= r["connected"] + r["unknown"] <= r["routes"], "route outcomes")
        shapes[(workspace, node)] += 1
    require(all(n == 4 for n in shapes.values()), "missing traversal mode")
    return {
        k: total(records.values(), k)
        for k in ("routes", "connected", "unknown", "small_calls", "scans", "blocked")
    }


def final_inputs(root, protocol, walks):
    rc = json.loads((root / "final-inputs.json").read_text())
    require(rc["tree"] == "d52baa4c65435b8690bc992806bb03ae9bf818ad", "tested kernel")
    require(rc["selection"] == protocol["host"]["selection"], "selection")
    require(
        rc["model"] == protocol["host"]["runs"]["initialpaths"]["model"]["weights"],
        "model",
    )
    for key in ("example.jsonl", "project.jsonl.gz", "published.jsonl.gz"):
        require(
            rc["inputs"][key] == hashlib.sha256((root / key).read_bytes()).hexdigest(),
            "project rerun",
        )
    for k, v in {**protocol["qa"]["inputs"], **rc["recheck"]}.items():
        require(rc["inputs"][k + ".jobs"] == v, "final prompts")
    clean = {
        r["key"]: {
            **r,
            "modes": {
                k: {field: v for field, v in m.items() if field != "micros"}
                for k, m in r["modes"].items()
            },
        }
        for r in walks
    }
    body = json.dumps(
        clean, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode()
    require(hashlib.sha256(body).hexdigest() == rc["walks"], "final walk ids")


def audit(root):
    verify_manifest(root)
    verify_manifest(OLD)
    measurements.audit(root)
    semantic(root)
    topology(root)
    protocol = json.loads((root / "protocol.json").read_text())
    data, walks = questions(root, protocol)
    final_inputs(root, protocol, walks)
    previous, synced = project(root)
    examples = list(map(json.loads, (root / "example.jsonl").read_text().splitlines()))
    require(
        [r["devices"] for r in examples] == [[21, 22], [22], [21, 22], [22]]
        and {r["revision"] for r in examples} == {1}
        and [r["reviewed"] for r in examples] == [0, 1, 0, 1]
        and [g["reason"] for r in examples for g in r["links"]["gaps"]]
        == ["disputed", "expired"],
        "example",
    )
    host(root, protocol)
    latest = json.loads((root / "indexed-host.json").read_text())
    old = protocol["host"]["runs"]
    runs = latest["host"]["runs"]
    require(runs["initialpaths"] == old["initialpaths"], "indexed baseline")
    require(
        old["currentpaths"]["source"]["product"]
        != runs["indexedpaths"]["source"]["product"]
        and old["currentpaths"]["binary"] != runs["indexedpaths"]["binary"],
        "index not applied",
    )
    comp = host(root, latest, "indexedpaths", "indexed-host")
    first = table(root, "host")
    last = table(root, "indexed-host")
    require(
        first.keys() == last.keys()
        and all(v["initialpaths"] == last[k]["initialpaths"] for k, v in first.items()),
        "baseline receipt change",
    )
    return data, walks, previous, synced, natural(root), examples, comp


def main():
    import articles
    import hints
    import maintenance
    import reading_report

    root = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "results"
    data, walks, previous, synced, natural_rows, _, comp = audit(root)
    for mode, c in hints.combined(root).items():
        print("Concept route", mode, c["total"])
    maintenance.show(maintenance.audit(root))
    print("Topology", topology(root))
    print("Intent", semantic(root))
    print("MAB single multi total strict tokens direct supported-on-match")
    for arm in ARMS:
        scores = [x["out"][arm] for x in data]
        print(
            arm,
            *[
                sum(r["out"][arm]["hit"] for r in data if part in r["group"])
                for part in ("_sh_", "_mh_")
            ],
            *[total(scores, k) for k in ("hit", "strict", "tokens")],
            sum(x["request"] is None for x in scores),
            sum(r["out"][arm]["coverage"] for r in data if r["audit"] == "match"),
        )
    for a, b in [
        ("after", "live"),
        ("live", "focused"),
        ("length", "focused"),
        ("live", "closed"),
        ("live", "loose"),
        ("live", "ordered"),
    ]:
        print(a, b, compare(data, a, b, "hit"))
    for a in ("registered", "checked", "strict", "step"):
        m = [r["modes"][a] for r in walks]
        print(
            a,
            *(total(m, k) for k in ("calls", "scans", "blocked")),
            statistics.median(r["micros"] for r in m),
            "median us",
        )
    for p in previous + synced:
        print(
            p["task"],
            [total(rows, "exact") for rows in p["modes"].values()],
            "pending",
            p["pending"],
        )
    print("HotpotQA EM F1 coverage tokens")
    for a in NATURAL:
        items = [r["out"][a] for r in natural_rows]
        print(
            a,
            total(items, "em"),
            round(total(items, "f1") / 10, 3),
            total(items, "coverage"),
            total(items, "tokens"),
            compare(natural_rows, "independent", a, "em"),
        )
    full = articles.verify_all(root)
    articles.show(full)
    articles.show_exposure(articles.exposure(root, full))
    articles.show_starts(articles.start_counts(root, full))
    reading_report.show(reading_report.verified(root, full))
    print(
        "Host",
        len(comp["groups"]["stable_pass"]),
        "stable passes",
        len(comp["critical"]),
        "critical issues remain. CL-Bench selection 200/200.",
    )


if __name__ == "__main__":
    main()
