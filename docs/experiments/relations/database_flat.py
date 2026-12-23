"""List-only selection control and rescoring of previously recorded CL-Bench trials.

The selector is only fed the question, migration notice and earlier feedback. No SQL,
question identifier, expected hit or graph reading is used to choose examples.
"""

import gzip
import hashlib
import json
import sys
from functools import lru_cache

from lab import W, digest, rows, write

BENCH = W / "host/docs/experiments/benchmark"
ARMS = {
    "rediscover": "round8",
    "evidence": "round8",
    "examples": "round8",
    "notes": "round6",
    "challenge": "roundchallenge",
}


def archived(arm, run):
    root = BENCH / "ascent" / ARMS[arm]
    path = root / f"{arm}-{run}.json.gz"
    data = path.read_bytes()
    manifest = dict(
        line.split("  ")[::-1]
        for line in (root / "evidence.sha256").read_text().splitlines()
    )
    assert hashlib.sha256(data).hexdigest() == manifest[path.name]
    record = json.loads(gzip.decompress(data))
    assert record["arm"] == arm and record["index"] == run
    assert [r["n"] for r in record["rows"]] == list(range(1, 41))
    return record["rows"], hashlib.sha256(data).hexdigest()


class ListMemory:
    def __init__(self, embed):
        self.items = []
        self.epoch = 1
        self.embed = embed

    def choose(self, question, notice):
        if notice:
            self.epoch += 1
        q = self.embed(question)
        scored = sorted(
            (
                (sum(a * b for a, b in zip(q, vec, strict=True)), n, epoch, ok)
                for n, epoch, ok, vec in self.items
            ),
            reverse=True,
        )
        local = [r for r in scored if r[2] == self.epoch]
        good = [r[1] for r in local if r[3]]
        all_good = [r for r in scored if r[3]][:3]
        return dict(
            count=len(local),
            selected=good[:3],
            recent=sorted(good, reverse=True)[:3],
            ignore_epoch=[r[1] for r in all_good],
            ignore_success=[r[1] for r in local[:3]],
            stale=sum(r[2] != self.epoch for r in all_good),
            failed=sum(not r[3] for r in local[:3]),
        )

    def feedback(self, n, question, automatic, correct):
        if automatic:
            self.items.append((n, self.epoch, correct, self.embed(question)))


def predict():
    sys.path.insert(0, str(BENCH / "official"))
    from recall import MiniLM

    spec = json.loads((BENCH / "official/plan.json").read_text())["embedding"]
    for name in ("tokenizer.json", "model.onnx"):
        assert hashlib.sha256((W / name).read_bytes()).hexdigest() == spec[name]
    embed = lru_cache(maxsize=128)(MiniLM(W).embed)
    data = W / "cl/data/database_exploration"
    questions = {
        digest(x["question"].strip()): x["question"].strip()
        for p in data.glob("questions*.json")
        for x in json.loads(p.read_bytes())
    }
    assert len(questions) == 50
    records = []
    for run in range(5):
        memory = ListMemory(embed)
        batch, _ = archived("challenge", run)
        for n, row in enumerate(batch, 1):
            q = questions[row["question"]]
            result = memory.choose(q, row["notice"])
            records.append(dict(run=run, n=n, **result))
            memory.feedback(n, q, row["automatic"], row["correct"])
    write(W / "list.pred", records)


def grade():
    pred = rows(W / "list.pred")
    assert len(pred) == 200
    output = []
    for run in range(5):
        trials = {a: archived(a, run) for a in ARMS}
        for i in range(40):
            old = trials["challenge"][0][i]
            p = pred[run * 40 + i]
            assert (p["run"], p["n"]) == (run, i + 1)
            assert old["notice"] == (i == 20)
            assert all(
                (data[i]["question"], data[i]["notice"])
                == (old["question"], old["notice"])
                for data, _ in trials.values()
            )
            costs = {
                arm: dict(ok=row[i]["correct"], calls=len(row[i]["queries"]))
                for arm, (row, _) in trials.items()
            }
            output.append(
                dict(
                    **p,
                    same=p["selected"] == old["hits"],
                    count_same=p["count"] == old["candidates"],
                    costs=costs,
                    **(
                        dict(archives={a: v[1] for a, v in trials.items()})
                        if not i
                        else {}
                    ),
                )
            )
    for a, folder in ARMS.items():
        summary = json.loads((BENCH / "ascent" / folder / "results.json").read_bytes())[
            "arms"
        ][a]
        trial = [p["costs"][a] for p in output]
        assert sum(t["ok"] for t in trial) == summary["correct"]
        assert sum(t["calls"] for t in trial) == summary["queries"]
        reward = sum(15 - t["calls"] for t in trial if t["ok"]) / 75
        assert abs(reward - summary["mean"]) < 1e-8
    write(W / "list.graded", output)


if __name__ == "__main__":
    {"predict": predict, "grade": grade}[sys.argv[1]]()
