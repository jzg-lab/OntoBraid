"""Offline comparability check for new releases. Always show harms and gains separately."""

import argparse, json
from pathlib import Path
from safeguards import read, cohort
from lab import BREADTH


def validate_cases(first, second):
    conditions = [
        "schema",
        "environment",
        "order",
        "model",
        "questions",
        "repeat",
        "variant",
    ]
    changed = [k for k in conditions if first[k] != second[k]]
    changed.extend(
        k
        for k in ("judge", "runner", "driver")
        if first["source"][k] != second["source"][k]
    )
    if (
        first["source"]["product"] == second["source"]["product"]
        and first["binary"] != second["binary"]
    ):
        changed.append("binary")
    if any(v["questions"].keys() != v["cases"].keys() for v in [first, second]):
        changed.append("coverage")
    if "questions" in changed or "coverage" in changed:
        return dict(state="unmatched", changed=changed, paired=0)
    diff = cohort(first, second)
    errors = [
        r["key"]
        for r in diff["records"]
        if r["errors"] or first["cases"][r["key"]]["errors"]
    ]
    decreases = [
        k
        for k, t in second["cases"].items()
        if t["passed"] < first["cases"][k]["passed"] or t["status"] == "mixed"
    ]
    state = (
        "unmatched"
        if changed or errors
        else "fail"
        if decreases or diff["lost"] or diff["critical"]
        else "clear"
    )
    return dict(
        state=state,
        changed=changed,
        critical=diff["critical"],
        lost=diff["lost"],
        gained=diff["gained"],
        errors=errors,
        paired=len(diff["records"]),
    )


def selection(left, right):
    get = lambda a: {(r["run"], r["n"]): r for r in a}
    x, y = get(left), get(right)
    if (
        len(x) != 200
        or set(x) != {(i, j) for i in range(5) for j in range(1, 41)}
        or len(x) != len(left)
        or len(y) != len(right)
        or x.keys() != y.keys()
    ):
        return dict(state="unmatched")
    delta = [key for key in sorted(x) if x[key] != y[key]]
    return dict(state="fail" if delta else "clear", compared=len(x), differences=delta)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("selection", type=Path)
    p.add_argument("host", type=Path)
    args = p.parse_args()
    from safeguards import snapshot

    baseline = BREADTH / "results"
    old = read(baseline / "vendored01-protocol.json.gz") | dict(
        cases=read(baseline / "vendored01-metrics.json.gz")["by_case"]
    )
    answers = selection(read(baseline / "selection.json"), read(args.selection))
    cases = validate_cases(old, snapshot(args.host, args.host.name))
    result = dict(database=answers, host=cases)
    print(json.dumps(result, indent=2))
    status = {d["state"] for d in result.values()}
    raise SystemExit(2 if "unmatched" in status else 1 if "fail" in status else 0)


if __name__ == "__main__":
    main()
