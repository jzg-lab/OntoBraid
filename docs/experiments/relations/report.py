"""Standard-library recheck of all frozen results. No models or task texts needed."""

import json, gzip, hashlib, sys
from pathlib import Path
from statistics import median, mean
from collections import Counter
from stability import paired, paired_items


def require(test, reason):
    if not test:
        raise ValueError(reason)


class Results:
    def __init__(self, root):
        self.root = root
        entries = (root / "SHA256SUMS").read_text().splitlines()
        manifest = {}
        for line in entries:
            h, filename = line.split("  ")
            require(
                Path(filename).name == filename and filename not in manifest,
                "invalid entry",
            )
            require(
                hashlib.sha256((root / filename).read_bytes()).hexdigest() == h,
                filename,
            )
            manifest[filename] = h
        require(
            set(p.name for p in root.iterdir()) == set(manifest) | {"SHA256SUMS"},
            "incomplete manifest",
        )

    def file(self, name):
        return json.loads((self.root / (name + ".json")).read_bytes())

    def rows(self, name, n):
        values = list(
            map(
                json.loads,
                gzip.decompress(
                    (self.root / (name + ".jsonl.gz")).read_bytes()
                ).splitlines(),
            )
        )
        require(len(values) == n, name + " coverage")
        return values

    def cases(self, name, n=800):
        values = self.rows(name, n)
        result = {x["key"]: x for x in values}
        require(len(result) == n, name + " duplicate id")
        return result


def mab(r):
    clusters = r.file("clusters")
    expected = {f"{a}.{b}" for a in range(8) for b in range(100)}
    require(set(clusters) == expected, "wrong question keys")
    prior = r.cases("previous")
    after = {k: t["after"] | dict(group=t["group"]) for k, t in prior.items()}
    losses = {
        k for k, t in prior.items() if t["before"]["hit"] and not t["after"]["hit"]
    }
    counts = Counter(t["audit"] for t in prior.values())
    require(
        counts == {"match": 730, "missing_edge": 18, "different": 52}, "audit drift"
    )
    print(
        "source audit",
        dict(counts),
        "prior losses",
        len(losses),
        dict(Counter(prior[k]["kind"] for k in losses)),
    )
    repeat = r.cases("repeat")
    require(
        all(repeat[k]["old"] == after[k]["hit"] for k in expected),
        "previous score mismatch",
    )
    print(
        "repeat changed answer/score",
        sum(not t["same"] for t in repeat.values()),
        sum(t["old"] != t["new"] for t in repeat.values()),
    )
    print(
        "trial | single, multi, all, strict, consistent, tokens, length, recovered old losses"
    )
    arms = {}
    for name in [
        "history",
        "current",
        "anchor",
        "linked",
        "shuffled",
        "compact",
        "ordered",
        "quote",
        "fields",
        "plain",
    ]:
        items = r.cases(name)
        arms[name] = items
        require(
            items.keys() == expected
            and all(
                x["group"] == prior[k]["group"] and x["audit"] == prior[k]["audit"]
                for k, x in items.items()
            ),
            "unpaired " + name,
        )
        if name in ["history", "current", "anchor", "linked", "shuffled"]:
            require(all(t["count"] == 8 for t in items.values()), "unequal context")
        if name == "ordered":
            require(
                all(
                    t["coverage"] == arms["compact"][k]["coverage"]
                    and t["count"] == arms["compact"][k]["count"]
                    for k, t in items.items()
                ),
                "changed ordered context",
            )
        scores = [
            sum(t["hit"] for t in items.values() if "_" + group + "_" in t["group"])
            for group in ("sh", "mh")
        ]
        print(
            name,
            *scores,
            sum(scores),
            sum(t["strict"] for t in items.values()),
            sum(t["hit"] for t in items.values() if t["audit"] == "match"),
            sum(t["tokens"] for t in items.values()),
            sum(t["finish"] == "length" for t in items.values()),
            sum(items[k]["hit"] for k in losses),
        )
    print(
        "unique requests in seven main arms",
        len({r["request"] for a in list(arms)[:7] for r in arms[a].values()}),
    )
    for before, end in [
        ("anchor", "linked"),
        ("shuffled", "linked"),
        ("linked", "ordered"),
    ]:
        print(before, "->", end, paired_items(arms[before], arms[end], clusters))
    print(
        "previous -> ordered",
        paired(
            [arms["ordered"][k]["hit"] - after[k]["hit"] for k in sorted(expected)],
            [clusters[k] for k in sorted(expected)],
        ),
    )
    print(
        "loss audit",
        dict(
            Counter(
                prior[k]["audit"]
                for k in expected
                if after[k]["hit"] and not arms["ordered"][k]["hit"]
            )
        ),
    )
    budget = r.cases("budget", 730)
    require(
        set(budget) == {k for k, t in prior.items() if t["audit"] == "match"},
        "audit route coverage",
    )
    for key, t in budget.items():
        for arm, values in t["coverage"].items():
            require(arms[arm][key]["coverage"] == bool(values[3]), "budget mismatch")
    for arm in ["current", "anchor", "linked", "shuffled"]:
        print(
            "multi coverage at 1/2/4/8/16",
            arm,
            [
                sum(
                    t["coverage"][arm][k]
                    for t in budget.values()
                    if "_mh_" in t["group"]
                )
                for k in range(5)
            ],
        )
    print(
        "missing links or shuffled",
        {d["arm"]: mean(d["hits"]) for d in r.rows("damage", 6)},
    )


def transfer(r):
    for name, n in [("hp", 7405), ("dev", 7405), ("unseen", 45224)]:
        records = r.rows(name, n)
        require([x["index"] for x in records] == list(range(n)), "article pair order")
        metrics = (
            ["lexical", "forced", "gated", "redirect"]
            if name == "hp"
            else ["independent", "linked", "route", "wrong"]
        )
        for label in ("all", "bridge", "comparison"):
            part = [x for x in records if label == "all" or x["group"] == label]
            print(
                name,
                label,
                len(part),
                {metric: sum(x[metric] for x in part) for metric in metrics},
            )
    samples = r.rows("passage", 500)
    require(len({x["index"] for x in samples}) == 500, "duplicate sample")
    for arm in ["independent", "route"]:
        require(
            all(records[x["index"]][arm] == x[arm]["coverage"] for x in samples),
            "coverage mismatch",
        )
        print(
            "answers",
            arm,
            {
                m: round(sum(x[arm][m] for x in samples), 4)
                for m in ["em", "f1", "coverage", "tokens"]
            },
            "length",
            sum(x[arm]["finish"] == "length" for x in samples),
        )
    print(
        "answer EM change",
        paired([x["route"]["em"] - x["independent"]["em"] for x in samples]),
    )


def handoff(r):
    for name, size in [
        ("graphbaseline", 408),
        ("validity1", 24),
        ("validity2", 24),
        ("validity3", 24),
    ]:
        row = r.rows(name, 1)[0]
        cases = row["records"]
        require(
            len(cases) == size and len(set(x["key"] for x in cases)) == size,
            "host coverage",
        )
        block = [x for x in cases if x["key"].startswith("B")]
        require(len(block) == 24, "missing B case")
        print(
            name,
            "passed",
            sum(x["after"] for x in cases),
            "B",
            sum(x["after"] for x in block),
            "passes/attempts",
            sum(x["passed"] for x in block),
            sum(x["attempts"] for x in block),
            "reads/critical",
            sum(x["reads"] for x in block),
            sum(x["critical"] for x in block),
        )
    for name in ["rules", "strict-pilot", "strict", "extend"]:
        tests = r.rows(name, 1280 if name == "extend" else 704)
        for group in sorted({x.get("suite", "base") for x in tests}):
            part = [x for x in tests if x.get("suite", "base") == group]
            print(
                name,
                group,
                len(part),
                {
                    k: sum(x.get(k, False) for x in part)
                    for k in (
                        "correct",
                        "unwanted",
                        "missed" if name != "extend" else "miss",
                    )
                },
            )
    for name, labels in [
        ("language", ["model", "bounded", "strict", "fallback"]),
        ("voting", ["vote", "verified", "retry"]),
    ]:
        items = r.rows(name, 320)
        for g in ("dev", "other"):
            group = [x for x in items if x["suite"] == g]
            print(
                name,
                g,
                len(group),
                "correct/unwanted/missed",
                {
                    label: [
                        sum(x[label] == x["expected"] for x in group),
                        sum(
                            x[label] == "成立" and x["expected"] != "成立"
                            for x in group
                        ),
                        sum(
                            x[label] != "成立" and x["expected"] == "成立"
                            for x in group
                        ),
                    ]
                    for label in labels
                },
            )
    times = r.rows("time", 2176)
    print(
        "temporal",
        len(times),
        {
            k: sum(t[k] for t in times)
            for k in ("latest", "latest_active", "active", "lineage")
        },
    )
    binds = r.rows("binding", 216)
    print(
        "binding",
        sum(x["ok"] for x in binds),
        len(binds),
        "positive",
        sum(x["positive"] for x in binds),
    )


def database(r):
    """Reconcile positions with the Rust replay and decompose historical reward."""
    rows = r.rows("list", 200)
    index = {(v["run"], v["n"]): v for v in r.file("selection")}
    expected = [(i, j) for i in range(5) for j in range(1, 41)]
    require(
        [(x["run"], x["n"]) for x in rows] == expected and set(index) == set(expected),
        "database selection coverage",
    )
    arms = ("rediscover", "evidence", "examples", "notes", "challenge")
    for key, t in zip(expected, rows, strict=True):
        other = index[key]
        require(t["same"] == (t["selected"] == other["selected"]), "example order")
        require(
            t["count_same"] == (t["count"] == other["candidates"]), "candidate count"
        )
        require(
            t["stale"] == sum(v <= 20 < t["n"] for v in t["ignore_epoch"]),
            "stale example count",
        )
        require(
            set(t["costs"]) == set(arms)
            and all(0 <= v["calls"] <= 15 for v in t["costs"].values()),
            "database arms",
        )
        if t["n"] == 1:
            require(set(t["archives"]) == set(arms), "missing database archives")
        for label in ["recent", "ignore_success", "ignore_epoch", "selected"]:
            ids = t[label]
            require(
                len(set(ids)) == len(ids) <= 3 and all(0 < v < t["n"] for v in ids),
                "non-historical example",
            )
            if label != "ignore_epoch" and t["n"] > 20:
                require(all(v > 20 for v in ids), "unexpected stage crossover")
    replay = {
        "same": sum(t["same"] for t in rows),
        "same_count": sum(t["count_same"] for t in rows),
        "nonempty": sum(bool(t["selected"]) for t in rows),
        "recent_changed": sum(t["recent"] != t["selected"] for t in rows),
        "stale": sum(t["stale"] > 0 for t in rows),
        "failed": sum(t["failed"] > 0 for t in rows),
    }
    trials = {}
    for arm in arms:
        pairs = [(t["costs"][arm], t["costs"]["challenge"]) for t in rows]
        common = [(x, y) for x, y in pairs if x["ok"] and y["ok"]]
        saved = sum(x["calls"] - y["calls"] for x, y in common)
        unit = sum(15 - x["calls"] for x, _ in pairs if x["ok"])
        trials[arm] = dict(
            correct=sum(x["ok"] for x, _ in pairs),
            calls=sum(x["calls"] for x, _ in pairs),
            reward=round(unit / 75, 6),
            common=len(common),
            saved=saved,
            gained=sum(not x["ok"] and y["ok"] for x, y in pairs),
            lost=sum(x["ok"] and not y["ok"] for x, y in pairs),
        )
    return dict(replay=replay, trials=trials)


def filter_timing(results):
    """Separate pre-traversal validity from removing old sentences in the answer."""
    names = [
        "raw_anchor",
        "raw_linked",
        "anchor",
        "linked",
        "late",
        "ordered",
        "late_ordered",
    ]
    all_cases = {n: results.cases(n) for n in names}
    clusters = results.file("clusters")
    trace = results.cases("indirect")
    keys = sorted(clusters)
    require(
        all(set(arm) == set(keys) for arm in [trace, *all_cases.values()]),
        "time ablation keys",
    )
    for k in keys:
        base = all_cases["anchor"][k]
        for name, arm in all_cases.items():
            row = arm[k]
            require(
                row["group"] == base["group"]
                and row["audit"] == base["audit"]
                and row["arm"] == name,
                "time ablation identity",
            )
            require(
                0 < row["count"] <= 8 and ("ordered" in name or row["count"] == 8),
                "time ablation budget",
            )
        require(
            0 <= trace[k]["introduced"] <= trace[k]["via_expired"]
            and 0 <= trace[k]["exposed"] <= trace[k]["via_expired"],
            "indirect coverage",
        )
    for early, late in [("linked", "late"), ("ordered", "late_ordered")]:
        pairs = [
            (all_cases[late][k], all_cases[early][k])
            for k in keys
            if all_cases[early][k]["audit"] == "match"
            and "_mh_" in all_cases[early][k]["group"]
        ]
        for pattern in [(False, False), (False, True), (True, False), (True, True)]:
            group = [
                (x, y) for x, y in pairs if (x["coverage"], y["coverage"]) == pattern
            ]
            print(
                "paired coverage, hit late/early",
                early,
                pattern,
                len(group),
                sum(x["hit"] for x, y in group),
                sum(y["hit"] for x, y in group),
            )
    print(
        "filter length finishes",
        {
            n: sum(t["finish"] == "length" for t in arm.values())
            for n, arm in all_cases.items()
        },
    )
    used = {
        v["request"]
        for n in [
            "history",
            "current",
            "anchor",
            "linked",
            "shuffled",
            "compact",
            "ordered",
        ]
        for v in results.cases(n).values()
    }
    extra = {
        v["request"]
        for n in ["raw_anchor", "raw_linked", "late", "late_ordered"]
        for v in all_cases[n].values()
    }
    print("filter timing added/reused", len(extra - used), len(extra & used))
    for label, namesub in [
        ("all", keys),
        ("sh", [k for k in keys if "_sh_" in all_cases["anchor"][k]["group"]]),
        ("mh", [k for k in keys if "_mh_" in all_cases["anchor"][k]["group"]]),
    ]:
        consistent = [k for k in namesub if all_cases["anchor"][k]["audit"] == "match"]
        print(
            "filter timing",
            label,
            len(namesub),
            "auditable",
            len(consistent),
            "any expired-only path, new in 8, shown in ordered",
            [
                sum(trace[k][m] > 0 for k in namesub)
                for m in ("via_expired", "introduced", "exposed")
            ],
        )
        for name, arm in all_cases.items():
            print(
                label,
                name,
                "hit, strict, tokens, covered",
                *[sum(arm[k][m] for k in namesub) for m in ("hit", "strict", "tokens")],
                sum(arm[k]["coverage"] for k in consistent),
            )
        for before, after in [
            ("raw_anchor", "raw_linked"),
            ("anchor", "linked"),
            ("late", "linked"),
            ("late_ordered", "ordered"),
        ]:
            print(
                label,
                before,
                "->",
                after,
                paired(
                    [
                        all_cases[after][k]["hit"] - all_cases[before][k]["hit"]
                        for k in namesub
                    ],
                    [clusters[k] for k in namesub],
                ),
            )
        effects = [
            all_cases["linked"][k]["hit"]
            - all_cases["anchor"][k]["hit"]
            - all_cases["raw_linked"][k]["hit"]
            + all_cases["raw_anchor"][k]["hit"]
            for k in namesub
        ]
        estimate = paired(effects, [clusters[k] for k in namesub])
        print(
            label,
            "interaction (percentage points)",
            estimate["delta_pct"],
            estimate["interval"],
        )


def engine(r):
    profiles = r.rows("scale", 12)
    require(len({x["digest"] for x in profiles}) == 1, "unstable local traversal")
    for size in (512, 4096, 32768):
        subset = [x for x in profiles if x["nodes"] == size]
        for m in ["csr", "sql", "keys", "scan"]:
            items = [x["timings"][m] for x in subset]
            require(
                len(items) == 4
                and all(len(y["warm_ns"]) == len(y["after_ns"]) == 5 for y in items),
                "timing count",
            )
            print(
                size,
                m,
                "build ms/read us/batch write ms/post-write read us",
                round(median(x["build_ns"] for x in items) / 1e6, 4),
                round(median(v for x in items for v in x["warm_ns"]) / 48000, 4),
                round(median(x["update_ns"] for x in items) / 1e6, 4),
                round(median(v for x in items for v in x["after_ns"]) / 48000, 4),
            )
    dep = r.rows("dependency", 1)[0]
    print(
        "independent shape checks",
        len(r.rows("shapes", 336)),
        "dependency queries",
        len(dep["queries"]),
        dep["primary"],
    )
    frozen = Path(__file__).resolve().parent.parent / "breadth/results/selection.json"
    require(
        json.loads(frozen.read_bytes()) == r.file("selection"),
        "changed database evidence",
    )
    print("specialty replay", r.file("replay-gate"))


if __name__ == "__main__":
    root = (
        Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("results")
    )
    results = Results(root)
    mab(results)
    transfer(results)
    handoff(results)
    engine(results)
    print("graph-free replay and original SQL scores", database(results))
    filter_timing(results)
    print("curator handoff", results.rows("native", 1)[0])
