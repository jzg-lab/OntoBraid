"""Flag per-question losses on a fresh evidence bundle without averaging them away.

This offline check is descriptive. Its zero status is not a product release gate.
"""

from pathlib import Path
import argparse, json, sys
from report import Results


def compare_items(before, after, metric, identity):
    if set(before) != set(after):
        raise ValueError("missing or added cases")
    gained = []
    lost = []
    for k in sorted(before):
        x, y = before[k], after[k]
        if any(x[m] != y[m] for m in identity):
            raise ValueError("case identity changed at " + str(k))
        if x[metric] not in (0, 1) or y[metric] not in (0, 1):
            raise ValueError("nonbinary score")
        if y[metric] > x[metric]:
            gained.append(k)
        if y[metric] < x[metric]:
            lost.append(k)
    return dict(paired=len(before), gained=gained, lost=lost)


def host_cases(data):
    protocol = data.file("host")["graphbaseline"]
    trial = data.rows("graphbaseline", 1)[0]
    cases = {r["key"]: r for r in trial["records"]}
    if len(trial["records"]) != 408 or len(cases) != 408:
        raise ValueError("incomplete host coverage")
    if (
        not protocol["finish"]["source_unchanged"]
        or protocol["finish"]["attempts"] != 408 * protocol["repeat"]
    ):
        raise ValueError("incomplete host run")
    if any(t["errors"] or t["attempts"] != protocol["repeat"] for t in cases.values()):
        raise ValueError("incomplete host results")
    if sorted(trial["critical"]) != sorted(
        k for k, t in cases.items() if t["critical"]
    ):
        raise ValueError("inconsistent host critical cases")
    return cases


def compare_fixtures(old, new, name, size, metric):
    def indexed(data):
        return {i: r for i, r in enumerate(data.rows(name, size))}

    x, y = indexed(old), indexed(new)
    for k, t in x.items():
        props = set(t) - {metric}
        if name == "time":
            props = {"family", "seed", "receipt"}
        if any(t[p] != y[k][p] for p in props):
            raise ValueError("different " + name + " fixture at " + str(k))
    return compare_items(x, y, metric, [])


def verify(old, new, arm):
    left = old.file("inputs-public")["files"]
    right = new.file("inputs-public")["files"]
    if {k: v for k, v in left.items() if k != "control/selection.json"} != {
        k: v for k, v in right.items() if k != "control/selection.json"
    }:
        raise ValueError("source inputs or evaluator changed")
    if old.file("clusters") != new.file("clusters"):
        raise ValueError("question wording groups differ")
    baseline = old.file("host")["graphbaseline"]
    candidate = new.file("host")["graphbaseline"]
    for key in ("model", "repeat", "questions", "order", "variant", "environment"):
        if baseline[key] != candidate[key]:
            raise ValueError("host " + key + " changed")
    for key in ("judge", "runner", "driver"):
        if baseline["source"][key] != candidate["source"][key]:
            raise ValueError("host " + key + " changed")
    first = old.cases("ordered")
    next_ = new.cases(arm)
    result = {
        k: compare_items(first, next_, k, ["group", "audit"]) for k in ["hit", "strict"]
    }
    for part in ("sh", "mh"):
        keys = [k for k, r in first.items() if "_" + part + "_" in r["group"]]
        result[part] = dict(
            n=len(keys),
            lost=sum(k in result["hit"]["lost"] for k in keys),
            gained=sum(k in result["hit"]["gained"] for k in keys),
        )

    def articles(data):
        t = data.rows("passage", 500)
        rows = {r["index"]: r["route"] | dict(group=r["group"]) for r in t}
        if len(rows) != 500:
            raise ValueError("duplicate article keys")
        return rows

    old_articles, new_articles = articles(old), articles(new)
    result["articles"] = compare_items(old_articles, new_articles, "em", ["group"])
    result["article_evidence"] = compare_items(
        old_articles, new_articles, "coverage", ["group"]
    )
    if arm not in {"plain", "fields", "quote"}:

        def audited(items):
            return {k: r for k, r in items.items() if r["audit"] == "match"}

        result["evidence"] = compare_items(
            audited(first), audited(next_), "coverage", ["group"]
        )
    result["temporal"] = compare_fixtures(old, new, "time", 2176, "lineage")
    result["binding"] = compare_fixtures(old, new, "binding", 216, "ok")
    result["host_cases"] = compare_items(
        host_cases(old), host_cases(new), "after", ["attempts"]
    )
    result["database_equal"] = old.file("selection") == new.file("selection")
    result["host"] = new.file("native-compare")
    result["host_critical"] = new.rows("graphbaseline", 1)[0]["critical"]
    result["candidate"] = arm
    state = new.file("replay-gate")["host"]["state"]
    if state not in {"clear", "fail", "unmatched"} or result["host"]["gate"] not in {
        0,
        1,
        2,
    }:
        raise ValueError("unknown comparison status")
    result["incompatible"] = (
        state == "unmatched"
        or result["host"]["gate"] == 2
        or (
            baseline["binary"] != candidate["binary"]
            and old.file("inputs-public")["engine"]
            == new.file("inputs-public")["engine"]
            and baseline["source"]["product"] == candidate["source"]["product"]
        )
    )
    result["attention"] = (
        any(isinstance(d, dict) and d.get("lost") for d in result.values())
        or state != "clear"
        or result["incompatible"]
        or not result["database_equal"]
        or bool(result["host_critical"])
        or result["host"]["gate"] != 0
    )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument(
        "--arm",
        default="ordered",
        choices=[
            "ordered",
            "current",
            "history",
            "compact",
            "linked",
            "anchor",
            "shuffled",
            "quote",
            "fields",
            "plain",
            "raw_anchor",
            "raw_linked",
            "late",
            "late_ordered",
        ],
    )
    options = parser.parse_args()
    try:
        result = verify(
            Results(Path(__file__).with_name("results")),
            Results(options.bundle),
            options.arm,
        )
    except (ValueError, KeyError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(2)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(2 if result["incompatible"] else int(result["attention"]))
