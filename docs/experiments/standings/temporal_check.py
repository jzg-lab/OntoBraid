"""Compare already frozen replies with visible facts and references, without changing scores."""

import re
import sys

from measure import OUT, UP, W, archive, byid, digest, previous
from published import published, questions, verify_inputs

sys.path.insert(1, str(UP / "relations"))
from audit import audited, score


def compare():
    assert verify_inputs()
    submissions = published()
    data = questions()
    gold = audited()
    archived = byid(OUT / "published.jsonl.gz")
    local = byid(OUT / "facts.jsonl.gz")
    checks = byid(previous("live-paths", "questions"))
    ready = byid(W / "loose-ready.jsonl")
    predictions = byid(W / "recheck-pred.jsonl")
    assert len(local) == len(checks) == len(gold) == 800
    results = []
    for links in ("sh", "mh"):
        src = f"factconsolidation_{links}_262k"
        for (key, q, answer), (loom, _), (long, _) in zip(
            data[src], submissions["loom", src], submissions["long", src], strict=True
        ):
            k = key.removeprefix("Conflict_Resolution.")
            record = gold[k]
            assert answer == record["answer"] and record["dataset"] == src
            assert record["status"] == checks[k]["audit"] and checks[k]["question"] == q
            local_item = local[k]["out"]["loose"]
            req = local_item["request"]
            choice = (predictions[req] if req is not None else ready[k])["prediction"]
            assert local_item["response"] == digest(choice)
            stage = {}
            for team, value in [
                ("local", choice),
                ("long", long),
                ("loom", re.sub(r"\[[^\]\n]+\]", " ", loom)),
            ]:
                hit = score(value, record)
                if team == "local":
                    assert all(hit[z] == local_item[z] for z in hit)
                else:
                    observed = archived[f"{team}.{key}"]
                    assert observed["question"] == q
                    values = observed["values"]
                    assert values["raw" if team == "long" else "clean"] == hit["hit"]
                    assert values["exact"] == hit["strict"]
                latest = record["latest"]
                assert (latest is None) == (record["status"] == "missing_edge")
                # Diagnostic only. A mention is not evidence of an intention to use that value.
                latest_hit = (
                    score(value, record | {"answer": [latest]})
                    if record["status"] == "different"
                    else None
                )
                stage[team] = dict(reference=hit, current=latest_hit)
            results.append(
                dict(key=k, group=src, status=record["status"], question=q, out=stage)
            )
    assert len(results) == 200
    archive("current-review", results)


if __name__ == "__main__":
    compare()
