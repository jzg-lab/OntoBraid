"""Exercise the frozen scope heuristic with generated SQLite catalogs, without any LLM calls."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path
import random
import sqlite3

from trial import setup
from graph import HERE
from profiles import catalog, probe

LABELS = ("alder", "elm", "larch")


def fixture(db, rng, scenario, n):
    labels = list(LABELS)
    rng.shuffle(labels)
    suffixes = rng.sample(range(100, 999), 3)
    ddl = []
    truth = {}
    for k, label in enumerate(labels):
        other = labels[(k + 1) % 3]
        main = "inventory_" + str(suffixes[k])
        hierarchy = "taxonomy_" + str(suffixes[k])
        group = sorted([main, hierarchy])
        truth[label] = group
        root = label
        if scenario == "partial" and not k:
            root = "unclassified"
            truth[label] = []
        if scenario == "duplicate" and k <= 1:
            root = labels[0]
            truth[label] = []
        if scenario == "stale":
            root = other
        if scenario == "ambiguous":
            truth[label] = []
        ddl.extend(
            [
                f"CREATE TABLE {main}(sku INTEGER PRIMARY KEY, amount INTEGER);",
                f"CREATE TABLE {hierarchy}(sku INTEGER, cat_lvl INTEGER, cat_nm TEXT, FOREIGN KEY(sku) REFERENCES {main}(sku));",
            ]
        )
        for d in ddl[-2:]:
            db.execute(d)
        db.executemany(
            f"INSERT INTO {main} VALUES(?,?)", ((j, j * 3) for j in range(n))
        )
        depth = rng.randrange(1, 5)
        parents = [
            (j, depth, other if scenario == "ambiguous" and j >= n // 2 else root)
            for j in range(n)
        ]
        leaves = [
            (j, depth + 1, other if scenario in ("reversed", "late") else "ordinary")
            for j in range(n)
        ]
        if scenario == "late":
            rows = leaves + [(j, depth + 2, other) for j in range(n)] + parents
        elif scenario == "reversed":
            rows = leaves + parents
        else:
            rows = parents + leaves
        db.executemany(f"INSERT INTO {hierarchy} VALUES(?,?,?)", rows)
    return "\n\n".join(ddl), truth


def corroborated(db, tables):
    """Read names at the minimum recorded level. No answer or positional order enters the query."""
    from profiles import ddl_tables
    from scope import families
    import re

    names = defaultdict(list)
    pieces = []
    groups = families(tables)
    for i, group in enumerate(groups):
        cols = ddl_tables("\n".join(tables[t] for t in sorted(group)))
        branches = [t for t, c in cols.items() if {"cat_lvl", "cat_nm"} <= set(c)]
        if len(branches) != 1:
            continue
        t = branches[0]
        ref = re.search(r"FOREIGN KEY\((\w+)\) REFERENCES (\w+)\((\w+)\)", tables[t])
        if not ref or ref[2] not in cols:
            continue
        fk, source, key = ref.groups()
        pieces.append(f"""SELECT {i}, MIN(r.cat_nm), COUNT(DISTINCT r.cat_nm),COUNT(r.cat_nm),
             COUNT(*), COUNT(DISTINCT s."{key}"), (SELECT COUNT(*) FROM "{source}")
             FROM "{t}" r LEFT JOIN "{source}" s ON r."{fk}"=s."{key}"
             WHERE cat_lvl=(SELECT min(cat_lvl) FROM "{t}")""")
    if not pieces:
        return {}
    for i, label, k, filled, n, covered, total in db.execute(
        " UNION ALL ".join(pieces)
    ):
        if k == 1 and n == filled and total == covered and total > 0:
            names[label.lower()].append(sorted(groups[i]))
    return {
        label: matches[0]
        for label, matches in names.items()
        if len(matches) == 1 and label in LABELS
    }


def count(mapping, truth):
    stats = Counter(identified=0, wrong_narrow=0, missed=0, correct_fallback=0)
    for key, expected in truth.items():
        chosen = mapping.get(key, [])
        if chosen and chosen != expected:
            stats["wrong_narrow"] += 1
        elif chosen:
            stats["identified"] += 1
        elif expected:
            stats["missed"] += 1
        else:
            stats["correct_fallback"] += 1
    return stats


def run():
    from scope import describe, infer
    import protocol as p

    cfg = p.read(HERE / "scope_stress.json")
    report = {}
    for scenario in cfg["scenarios"]:
        rng = random.Random(cfg["seed"])
        results = {"bounded": Counter(), "minimum_level": Counter()}
        samples = []
        for _ in range(cfg["rounds"]):
            with closing(sqlite3.connect(":memory:")) as db:
                ddl, truth = fixture(db, rng, scenario, cfg["items"])
                db.execute("PRAGMA query_only=ON")
                observed = "source | summary\n----------\n" + "\n".join(
                    " | ".join(row) for row in db.execute(probe(ddl))
                )
                tables, attrs, _ = describe(catalog(ddl, observed))
                bounded = infer(tables, attrs, list(LABELS))
                verified = corroborated(db, tables)
                samples.append(
                    p.fingerprint(
                        dict(
                            schema=ddl,
                            observed=observed,
                            expected=truth,
                            bounded=bounded,
                            verified=verified,
                        )
                    )
                )
                for method, mapping in [
                    ("bounded", bounded),
                    ("minimum_level", verified),
                ]:
                    results[method] += count(mapping, truth)
        for stats in results.values():
            for k in ("identified", "wrong_narrow", "missed", "correct_fallback"):
                stats[k] += 0
            p.check(sum(stats.values()) == cfg["rounds"] * cfg["families"], "count")
        print(scenario, dict(results["bounded"]), dict(results["minimum_level"]))
        report[scenario] = dict(results, trace=p.fingerprint(samples))
    return dict(
        sources={
            f: p.sha(HERE / f)
            for f in ["scope.py", "profiles.py", "scope_stress.py", "scope_stress.json"]
        },
        scenarios=report,
        catalogs=len(report) * cfg["rounds"],
        per_catalog_queries={"bounded": 1, "minimum_level": 2},
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("work", type=Path)
    parser.add_argument("--save", action="store_true")
    opts = parser.parse_args()
    setup(opts.work.resolve())
    import protocol as p

    results = run()
    target = HERE / "scope_stress_results.json"
    if opts.save:
        p.write(target, results)
    p.check(p.read(target) == results, "changed scope study")
