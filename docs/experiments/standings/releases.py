"""Reconcile release and averaging differences after retrieval, off-line."""

import json
import re
import subprocess
import sys
import tempfile
from collections import Counter
from statistics import mean
from pathlib import Path

import ijson
from measure import OUT, W, put, sha, load, previous
from sessions import FILES

BASE = W / "long"
CURRENT = BASE / "src/retrieval/run_retrieval.py"
PRINTER = BASE / "src/evaluation/print_retrieval_metrics.py"
sys.path.insert(1, str(BASE / "src/retrieval"))
from eval_utils import evaluate_retrieval


def compare():
    counts = Counter()
    before = {}
    after = {}

    def note(entry):
        sessions = entry["haystack_sessions"]
        return {
            k: entry[k]
            for k in [
                "question_id",
                "question",
                "question_type",
                "question_date",
                "answer",
                "answer_session_ids",
                "haystack_session_ids",
                "haystack_dates",
                "haystack_sessions",
            ]
        } | {
            "user_text": [
                [t["content"] for t in s if t["role"] == "user"] for s in sessions
            ],
            "assistant_text": [
                [t["content"] for t in s if t["role"] == "assistant"] for s in sessions
            ],
            "positive_indexes": [
                (i, j)
                for i, s in enumerate(sessions)
                for j, t in enumerate(s)
                if t.get("has_answer")
            ],
        }

    with (W / FILES["original"]).open("rb") as a, (W / FILES["medium"]).open("rb") as b:
        for i, (l, r) in enumerate(
            zip(ijson.items(a, "item"), ijson.items(b, "item"), strict=True)
        ):
            before[l["question_id"]] = i
            after[r["question_id"]] = i
            left, right = note(l), note(r)
            for name in left:
                counts[name] += left[name] != right[name]
    assert len(before) == len(after) == i + 1 == 500
    counts["same_ids"] = len(set(before) & set(after))
    return dict(counts)


def printed(tag, arm):
    # Dummy IDs preserve only the abstention flag. The official printer sees
    # the lists of measured metrics, but no sessions, questions or answers.
    dataset = load(OUT / (tag + ".jsonl.gz"))
    flat = dataset if tag == "original" else load(previous("breadth", tag))
    pairs = []
    no_target = 0
    for row, old in zip(dataset, flat, strict=True):
        assert row["index"] == old["index"]
        top = (old if arm == "flat" and tag != "original" else row["arms"])[arm]["top"]
        scores = {}
        for k in (5, 10):
            _, hit, ndcg = evaluate_retrieval(
                top, row["evidence"], list(range(row["n"])), k=k
            )
            if row["skip"] == "no_target":
                assert not row["evidence"] and hit == 1 and ndcg == 0
            scores[f"recall_all@{k}"] = float(hit)
            scores[f"ndcg_any@{k}"] = float(ndcg)
        name = str(row["index"]) + ("_abs" if row["skip"] == "abs" else "")
        no_target += row["skip"] == "no_target"
        pairs.append(
            dict(question_id=name, retrieval_results=dict(metrics=dict(session=scores)))
        )
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "outputs.jsonl"
        p.write_text("".join(json.dumps(t) + "\n" for t in pairs))
        out = subprocess.check_output([sys.executable, PRINTER, p], text=True)
    ref = {
        name: float(value) for name, value in re.findall(r"(\w+@\d+) = ([0-9.]+)", out)
    }
    included = [
        r["retrieval_results"]["metrics"]["session"]
        for r in pairs
        if "_abs" not in r["question_id"]
    ]
    results = {k: round(mean(r[k] for r in included), 4) for k in scores}
    assert results == ref and len(included) == 470 and no_target == 51
    return results


if __name__ == "__main__":
    old = W / "sources/long-old.py"
    assert (
        old.read_text().split("    for t in ['session', 'turn']:")[0]
        == CURRENT.read_text().split("    ignored_qs_abstention")[0]
    )
    assert "ignored_qs_no_target" not in old.read_text()
    result = {
        "printed": {
            t: {a: printed(t, a) for a in ["flat", "mixed"]}
            for t in ["original", "medium", "small"]
        },
        "changes": compare(),
        "sources": {
            k: sha(p)
            for k, p in [("current", CURRENT), ("printer", PRINTER), ("old", old)]
        },
    }
    put("releases", result)
    print(result["changes"], result["printed"])
