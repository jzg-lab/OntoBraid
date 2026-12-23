"""Apply upstream functions to private replies. Store only numeric fields and digests."""

import contextlib
import io
import statistics
import sys
from shared import W, collections, digest, json, os


def load(name):
    rows = list(map(json.loads, (W / name).read_text().splitlines()))
    by_id = {r["key"]: r for r in rows}
    assert len(by_id) == len(rows)
    return by_id


def item(row):
    return dict(
        key=row["key"],
        response=digest(row["prediction"]),
        request=row.get("request"),
        tokens=row.get("usage", {}).get("total_tokens"),
        elapsed=row.get("ms"),
        error=row.get("error"),
        finish=row.get("finish"),
        empty=not bool(row["prediction"]),
    )


def lo():
    # The unused BERT scorer is an eager import. Skip that import alone.
    path = W / "loco/task_eval/evaluation.py"
    src = path.read_text()
    assert src.count("from bert_score import score") == 1
    obj = {}
    exec(
        compile(src.replace("from bert_score import score", ""), str(path), "exec"), obj
    )
    runs = load("loco-pred.jsonl")
    output = []
    for ix, episode in enumerate(
        json.loads((W / "loco/data/locomo10.json").read_text())
    ):
        rows = episode["qa"]
        matches = []
        for j, q in enumerate(rows):
            rec = runs.pop(f"loco.{ix}.{j}")
            q["prediction"] = rec["prediction"]
            if q["category"] == 5:
                q["answer"] = q["adversarial_answer"]
            q["prediction_context"] = rec["weighted"][:5] or ["none"]
            matches.append(rec)
        scores, _, recall = obj["eval_question_answering"](rows)
        for row, r, s, rec in zip(rows, matches, scores, recall, strict=True):
            ev = row["evidence"]
            entry = item(r) | dict(
                group=str(row["category"]),
                score=float(s),
                episode=ix,
                official_recall=rec,
            )
            for name in ["common", "weighted"]:
                for k in [5, 10]:
                    entry[name + str(k)] = (
                        sum(x in r[name][:k] for x in ev) / len(ev) if ev else None
                    )
            assert not ev or entry["weighted5"] == rec
            output.append(entry)
    assert not runs and len(output) == 1986
    return output


def mab(targeted=False):
    from memory import data

    sys.path.insert(0, str(W / "mab"))
    from utils.eval_other_utils import post_process

    direct = {} if targeted else load("mab-direct.jsonl")
    runs = load("targeted-pred.jsonl" if targeted else "mab-pred.jsonl")
    assert not runs.keys() & direct.keys()
    runs.update(direct)
    scores = []
    skipped = collections.Counter()
    os.chdir(W)
    for prefix, row in data():
        if targeted and not prefix.startswith("Conflict_Resolution."):
            continue
        source = row["metadata"]["source"]
        if source.startswith(("longmemeval", "infbench")):
            skipped[source] += len(row["questions"])
            continue
        field = (
            "exact_match"
            if source.startswith(("icl", "detective"))
            else "recsys_recall@5"
            if source.startswith("recsys")
            else "substring_exact_match"
        )
        for j, answer in enumerate(row["answers"]):
            rec = runs.pop(f"{prefix}.{j}")
            assert rec["source"] == source
            with contextlib.redirect_stdout(io.StringIO()):
                metrics, _ = post_process(
                    {"output": rec["prediction"]}, answer, {"sub_dataset": source}
                )
            scores.append(
                item(rec)
                | dict(
                    group=source,
                    metric=field,
                    score=float(metrics[field]),
                    exact=metrics.get("exact_match"),
                    context=digest(rec["top"]),
                )
            )
    assert (
        not runs
        and len(scores) == (800 if targeted else 3271)
        and sum(skipped.values()) == (0 if targeted else 400)
    )
    print("Not graded:", dict(skipped))
    return scores


if __name__ == "__main__":
    label = sys.argv[1]
    results = {"loco": lo, "mab": mab, "targeted": lambda: mab(True)}[label]()
    with (W / (label + "-grade.jsonl")).open("x") as f:
        for r in results:
            print(json.dumps(r, separators=(",", ":")), file=f)
    for key in sorted(set(r["group"] for r in results)):
        part = [x for x in results if x["group"] == key]
        print(
            key,
            len(part),
            round(statistics.mean(x["score"] for x in part), 5),
            sum(x["empty"] for x in part),
            sum(bool(x["error"]) for x in part),
        )
