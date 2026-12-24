"""Regrade immutable trials. Compare only common questions under one frozen protocol."""
from collections import Counter
import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import protocol as p
from compare import compare
import sequence
import sdk
import paired

TAGS = ["use-before", "use-after", "use-final", "use-reviewed"]


def groups(run):
    result = {}
    for family in ("本机助手", "独立交接实验", "其他"):
        def category(row):
            return {"agent": "本机助手", "continuity": "独立交接实验"}.get(row["family"], "其他")
        rows = [r for r in run["metrics"]["events"] if category(r) == family]
        result[family] = dict(passed=sum(e["result"] == "pass" for e in rows), total=len(rows),
                              critical=sum(bool(e["critical"]) for e in rows),
                              issues=Counter(s for e in rows for s in e["issues"]))
    return result


def continuity(run):
    result = []
    folder = p.directory(run["tag"])
    bank = p.read(folder / "bank.json")
    for case in bank["cases"]:
        if case.get("family") != "continuity":
            continue
        row = p.read(p.evidence_path(folder, case, 1))
        answer = bank["answers"][case["id"]]
        p.check(any(x["tool"] == "details" for x in row["trace"]), "missing knowledge input")
        result.append(dict(id=case["id"], focus=case["focus"], expected=answer["verdict"],
                           decision=row["judgment"]["判断"], basis=answer["basis"],
                           cited=row["judgment"]["依据"], reads=len(row["receipts"])))
    return result


def verify_auxiliary(run, live, conditions):
    protocol = run["protocol"]
    for filename in (live, conditions):
        data = p.read(HERE / filename)
        p.check(data["binary"] == protocol["binary"]["pilot"]
                and data["weights"] == protocol["model"]["weights"]
                and data["model"] == sequence.PLAN["model"], "different assistant or pilot")
    record = p.read(HERE / live)
    p.check(record["product"] == protocol["source"]["product"]
            and record["driver"] == p.sha(HERE / "sequence.py"), "different product or driver")
    sequence.audit(HERE / live)
    # The original ten-case checker checks the chain, and prints each
    # pass/fail separately. Require all ten, including correct non-reads.
    sys.path.insert(0, str(HERE.parent / "grounding"))
    import local
    local.FILE = HERE / conditions
    local.audit()
    rows = p.read(local.FILE)["rows"]
    for row, (_, _, _, status) in zip(rows, local.CASES):
        fact, = [e["reply"] for e in row["trace"] if e["tool"] == "verify_fact"]
        p.check(len(row["receipts"]) == int(status == "成立") and row["answer"]
                and "条件" + status in row["answer"] and fact["fact_check"] in row["answer"]
                and ("未读取版本" in row["answer"]) == (status != "成立")
                and row["tasks"][0]["entry"]["state"] == "completed", "condition failed")


def summary(strict):
    runs = {tag: p.load_run(tag) for tag in TAGS}
    trial = p.load_run("use-sample")
    print("sample", trial["metrics"]["stability"])
    first, last = runs[TAGS[0]], runs[TAGS[-1]]
    diff = compare(first, last)
    p.check(diff["comparable"] == 408 and not diff["errors"], "incompatible results")
    p.check(compare(first, runs["use-final"]) == p.read(HERE / "comparison.json"), "first comparison")
    p.check(all(compare(first, run)["comparable"] == 408 for run in runs.values()), "incompatible series")
    separate = continuity(last)
    p.check(all(continuity(run) == separate for run in runs.values()), "independent driver changed")
    if strict:
        p.check(last["protocol"]["source"]["product"] == p.product()
                and p.sha(p.ROOT / "scripts/resource_facts.py") == p.read(HERE / "reviewed.json.gz")["facts"],
                "the local source differs from the archived pilot")
    verify_auxiliary(runs["use-final"], "handoff.json.gz", "conditions.json.gz")
    verify_auxiliary(last, "reviewed.json.gz", "conditions-reviewed.json.gz")
    sdk.audit(HERE / "sdk.json.gz")
    p.check(p.read(HERE / "sdk.json.gz")["binary"] == last["protocol"]["binary"]["pilot"], "SDK binary")
    for name in ("paired-01.json.gz", "paired.json.gz"):
        trial = p.read(HERE / name)
        p.check(trial["binary"] == last["protocol"]["binary"]["pilot"]
                and trial["weights"] == last["protocol"]["model"]["weights"], "paired run mismatch")
        if name == "paired.json.gz":
            p.check(trial["driver"] == p.sha(HERE / "paired.py"), "paired driver")
        paired.audit(HERE / name)
    return dict(by_batch={tag: groups(run) for tag, run in runs.items()},
                pilot_source={tag: run["protocol"]["source"]["product"] for tag, run in runs.items()},
                comparison=diff, independent_driver=separate)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--save", action="store_true", help="create the original summary once")
    parser.add_argument("--strict", action="store_true", help="also check the active source tree")
    args = parser.parse_args()
    result = summary(args.strict)
    if args.save:
        p.write(HERE / "summary.json", result)
    p.check(p.read(HERE / "summary.json") == result, "summary does not match the evidence")
    print(json.dumps(result["by_batch"], ensure_ascii=False, indent=2))
    print("verified evidence, comparison gate", result["comparison"]["gate"])
