"""Use the original verifier with the discovery transforms that produced this batch."""

from pathlib import Path
import sys
import json
import readback
import sqlite3
from contextlib import closing


def verify_support(folder):
    from anchored import match, split, LABELS, describe, infer
    from agent import p, sha, check

    records = []
    for path in sorted(folder.glob("anchored-*.json.gz")):
        rows = p.read(path)["rows"]
        for stage in (1, 2):
            db = folder / path.name.split(".")[0] / str(stage) / "kernel.sqlite"
            with closing(
                sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)
            ) as conn:
                facts = [
                    json.loads(row[0])["fact"]
                    for row in conn.execute("select body from cognition_fact")
                ]
            schema = json.loads(
                next(
                    f["text"] for f in facts if f["type"] == "wiki" and f["object"] == 2
                )
            )
            raw, extra = split(schema)
            mapping = match(raw, extra, LABELS)
            tables, obs, _ = describe(raw)
            agree = infer(tables, obs, LABELS) == mapping
            group = [r for r in rows if r["epoch"] == stage]
            check(
                len(group) == 20
                and all(
                    r["schema"] == sha(schema)
                    and r["scope_hash"] == sha(mapping)
                    and r["supported"] == len(mapping)
                    and r["sample_agreement"] == agree
                    for r in group
                ),
                "scope verification",
            )
            records.append((len(mapping), agree))
    print("verified scope coverage and agreement", records)


def plan(schema):
    from anchored import plan as actual

    return actual(schema)


def enrich(schema, observation):
    from anchored import enrich as actual

    return actual(schema, observation)


if __name__ == "__main__":
    folder = Path(sys.argv[1]).resolve() / sys.argv[2]
    cfg = json.loads((folder / "protocol.json").read_text())
    if {arm["solver"] for arm in cfg["plan"]["arms"]} != {"anchored"}:
        raise ValueError("use generic readback for other batches")
    readback.plan = plan
    readback.enrich = enrich
    readback.main()
    verify_support(folder)
