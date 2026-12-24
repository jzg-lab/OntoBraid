"""Reproduce the upstream score over all local outputs after the selection has been frozen."""

import json
import sys
import hashlib
from statistics import mean
from measure import HERE, W, sha, archive, put, predictset, byid, previous, digest

sys.path.insert(1, str(HERE.parent / "live-paths"))
from validation import support, prompt

# isort: split
from transfer import from_shard
from grade_validation import evaluate
from pairs import fingerprint

MODES = ("words", "edges", "full")


def content_lock(path):
    """Keep material outputs immutable without pinning order, latency or cache counters."""
    predictions = byid(path)
    items = []
    for k, p in sorted(predictions.items()):
        assert p["request"] == k and not p.get("error")
        counts = p["usage"]
        assert (
            counts["total_tokens"]
            == counts["prompt_tokens"] + counts["completion_tokens"]
        )
        items.append(
            [
                k,
                p["prediction"],
                p["finish"],
                counts["prompt_tokens"],
                counts["completion_tokens"],
            ]
        )
    return {"n": len(items), "sha": digest(items)}


def check_input(name, value):
    if name.endswith(".cbm"):
        return
    path = W / name
    if name.endswith("-pred.jsonl"):
        content = json.loads((HERE / "answer-lock.json").read_bytes())
        assert content[name]["raw"] == value
        assert content_lock(path) == content[name]["content"], name
    else:
        assert sha(path) == value, name


def run(controls=False):
    tag = "controls" if controls else "nonlinear"
    part = "controls" if controls else "trees"
    modes = ("anchors", "overlap") if controls else MODES
    locked = json.loads((HERE / "paths-lock.json").read_text())
    if controls:
        locked.update(json.loads((HERE / "controls-lock.json").read_text()))
    for name, value in locked.items():
        # A re-created CatBoost binary may include a fresh metadata UUID. Require
        # exact decisions, prompts and archived replies instead of binary identity.
        check_input(name, value)
    jobs, preds = predictset(tag, [tag])
    old = {}
    new = set(preds)
    for n in ("validation", "extra", "reading"):
        batch = byid(W / (n + "-pred.jsonl"))
        for k, r in batch.items():
            assert k == r["request"] and not r.get("error")
            if k in old:
                assert old[k]["prediction"] == r["prediction"]
            old[k] = r
    assert not old.keys() & new
    if controls:
        _, extra = predictset("nonlinear", ["nonlinear"])
        assert not old.keys() & extra.keys() and not new & extra.keys()
        old.update(extra)
    preds.update(old)
    found = set()
    summaries = {}
    for split, name in [("dev", "pairs"), ("unseen", "reading")]:
        plans = byid(W / (split + "-" + part + ".jsonl"))
        old_rows = byid(previous("live-paths", name))
        assert old_rows.keys() == plans.keys()
        pending = {}
        for i, r in enumerate(from_shard(split, ["question", "context"])):
            key = str(i)
            if key not in plans:
                continue
            q, doc = r["question"], r["context"]
            h = (
                hashlib.sha256(q.encode()).hexdigest()
                if split == "dev"
                else fingerprint(q)
            )
            p = plans[key]
            assert h == p["question"] == old_rows[key]["question"]
            out = {}
            for arm in modes:
                ids = p["ids"][arm]
                assert len(ids) == 2 and ids[0] < ids[1]
                req = digest(prompt(q, doc, ids))
                assert req == p["requests"][arm]
                if req in new:
                    found.add(req)
                selected, first = support(q, doc, ids, preds[req]["prediction"])
                out[arm] = dict(
                    request=req,
                    selected=selected,
                    first=first,
                    titles=[doc["title"][ix] for ix in ids],
                )
            pending[key] = dict(question=h, out=out)
        rows, metrics = evaluate(modes, pending, preds, held_out=split == "unseen")
        if controls:
            # Load article targets only after predictions and per-answer scores.
            outcome = {}
            for i, r in enumerate(
                from_shard(split, ["context.title", "supporting_facts.title"])
            ):
                key = str(i)
                if key in plans:
                    titles = r["context"]["title"]
                    truth = set(r["supporting_facts"]["title"])
                    outcome[key] = {
                        a: truth == {titles[j] for j in pair}
                        for a, pair in plans[key]["ids"].items()
                    }
            for row in rows:
                checks = outcome[row["key"]]
                assert all(row["out"][a]["coverage"] == checks[a] for a in modes)
                row["perturbed"] = {a: v for a, v in checks.items() if a not in modes}
        old_computed = json.loads(
            (HERE.parent / "live-paths/results" / (name + ".json")).read_text()
        )
        for k in ["upstream", "scorer", "shard"]:
            assert metrics[k] == old_computed[k]
        summaries[split] = metrics
        archive(part + "-" + split, rows)
        for a in modes:
            print(
                split,
                a,
                [
                    (k, round(mean(x["out"][a][k] for x in rows) * 100, 3))
                    for k in ["coverage", "em", "f1", "sp_f1", "joint_f1"]
                ],
            )
    assert found == new == jobs[tag].keys()
    put(
        "control-metrics" if controls else "tree-metrics",
        dict(
            results=summaries,
            added=len(found),
            predictions=sha(W / (tag + "-pred.jsonl")),
        ),
    )


if __name__ == "__main__":
    run(sys.argv[1:] == ["controls"])
