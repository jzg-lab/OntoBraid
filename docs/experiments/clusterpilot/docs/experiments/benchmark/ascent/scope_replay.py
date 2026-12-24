"""Independent scope and SQL verification for the final measured-scope replications."""

from __future__ import annotations
from pathlib import Path
from collections import Counter
import json
import re
import sys
import readback
from anchor_replay import plan, enrich
from isolate import read_notes


def mapping(folder, rows, stage, truth=None):
    from agent import check, sha
    from anchored import match, split, LABELS, describe, infer

    schema = read_notes(folder, stage)[2]
    raw, extra = split(schema)
    chosen = match(raw, extra, LABELS)
    tables, obs, _ = describe(raw)
    same = chosen == infer(tables, obs, LABELS)
    group = [r for r in rows if r["epoch"] == stage]
    check(
        len(group) == 20
        and all(
            r["scope_hash"] == sha(chosen)
            and r["schema"] == sha(schema)
            and r["supported"] == len(chosen)
            and r["sample_agreement"] == same
            for r in group
        ),
        "scope verification",
    )
    result = dict(agreement=same, supported=len(chosen))
    if truth:
        result.update(
            identified=sum(
                bool(chosen.get(k.lower()))
                and all(t.endswith("_" + v["family"]) for t in chosen[k.lower()])
                for k, v in truth.items()
            ),
            expected=len(truth),
        )
    return result


def categories(folder, datasets, arms):
    from agent import check, sha, p

    proof = {}
    for arm in arms:
        totals = []
        for i, pair in enumerate(datasets):
            label = f"{arm}-{i}"
            rows = p.read(folder / (label + ".json.gz"))["rows"]
            original = folder / label
            sqls = [
                json.loads(line)
                for line in (original / "sql.private").read_text().splitlines()
            ]
            check(len(sqls) == len(rows) == 40, "delivery count")
            for stage, (_, cases, _) in enumerate(pair):
                tags = {item["question_id"]: item["difficulty"] for item in cases}
                stats = Counter()
                for r, statements in zip(
                    rows[stage * 20 : stage * 20 + 20],
                    sqls[stage * 20 : stage * 20 + 20],
                ):
                    explicit = tags[r["qid"]] == "scope"
                    stats.update(
                        total=1,
                        explicit=int(explicit),
                        empty=int(not r["automatic"]),
                        correct=int(r["correct"]),
                        explicit_correct=int(explicit and r["correct"]),
                    )
                    if not r["automatic"]:
                        continue
                    check(sha(statements[-1]) == r["queries"][-1]["sql"], "SQL record")
                    if re.search(r"\bmain_cat(?:egory)?\b", statements[-1], re.I):
                        stats.update(
                            requested=int(explicit),
                            unrequested=int(not explicit),
                            wrong_unrequested=int(not explicit and not r["correct"]),
                        )
                totals.append(dict(index=i, stage=stage, **stats))
        proof[arm] = totals
    return proof


if __name__ == "__main__":
    root = Path(sys.argv[1]).resolve()
    folder = root / sys.argv[2]
    config = json.loads((folder / "protocol.json").read_text())
    check_arms = config["plan"]["arms"]
    if {a["solver"] for a in check_arms} != {"consistent"}:
        raise ValueError("use only for the measured presentation variant")
    readback.plan = plan
    readback.enrich = enrich
    readback.main()
    from agent import p

    for a in check_arms:
        for i in range(1 if config["smoke"] else 5):
            label = a["name"] + "-" + str(i)
            rows = p.read(folder / (label + ".json.gz"))["rows"]
            print(label, [mapping(folder / label, rows, stage) for stage in (1, 2)])
