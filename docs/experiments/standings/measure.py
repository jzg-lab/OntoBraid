"""Grade public metrics after prediction. Only anonymous outcomes and hashes leave the workspace."""

import collections
import gzip
import json
import os
import sys
from pathlib import Path
from statistics import mean
from contextlib import redirect_stdout
import io
import hashlib

HERE = Path(__file__).resolve().parent
W = Path(os.environ["BENCH_ROOT"])
OUT = Path(os.environ.get("STANDINGS_OUT", HERE / "results"))
if not __debug__:
    raise RuntimeError("Keep validation enabled. Do not run with -O.")
UP = HERE.parent
sys.path.insert(1, str(UP / "breadth"))
from shared import digest


def put(name, obj):
    with (OUT / (name + ".json")).open("x") as stream:
        print(
            json.dumps(
                obj, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False
            ),
            file=stream,
        )


def archive(name, rows):
    buf = "".join(
        json.dumps(r, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
        for r in rows
    )
    with (OUT / (name + ".jsonl.gz")).open("xb") as f:
        f.write(gzip.compress(buf.encode(), mtime=0))


def sha(path):
    with path.open("rb") as fp:
        return hashlib.file_digest(fp, "sha256").hexdigest()


def load(path):
    with gzip.open(path, "rt") if str(path).endswith(".gz") else path.open() as fp:
        return list(map(json.loads, fp))


def byid(path):
    a = load(path)
    out = {x["key"]: x for x in a}
    assert len(a) == len(out)
    return out


def previous(folder, tag):
    return UP / folder / "results" / (tag + ".jsonl.gz")


def scores(path):
    sys.path.insert(1, str(W / "mab"))
    from utils.eval_other_utils import post_process
    import pyarrow.parquet as pq

    gold = {}
    for i, r in enumerate(
        pq.read_table(
            W / (path + ".parquet"), columns=["metadata.source", "answers", "questions"]
        ).to_pylist()
    ):
        for j, (q, answer) in enumerate(zip(r["questions"], r["answers"], strict=True)):
            gold[f"{path}.{i}.{j}"] = r["source"], digest(q), answer

    def score(key, text, field):
        group, h, answer = gold[key]
        with redirect_stdout(io.StringIO()):
            metrics, _ = post_process({"output": text}, answer, {"sub_dataset": group})
        return group, h, float(metrics[field])

    return score


def categories():
    rows = byid(W / "categories.private")
    assert len(rows) == 500
    old = byid(previous("breadth", "mab-grade"))
    score = scores("Test_Time_Learning")
    result = []
    for k, row in rows.items():
        values = {}
        for name, prediction in row["choices"].items():
            group, h, v = score(k, prediction, "exact_match")
            assert group == row["source"] == old[k]["group"] and h == row["question"]
            values[name] = int(v)
        result.append(
            {
                "key": k,
                "group": row["source"],
                "n": row["n"],
                "classes": row["classes"],
                "question": h,
                "baseline": int(old[k]["score"]),
                "scores": values,
            }
        )
    archive("classes", result)
    for name in ["baseline", *values]:
        print(
            name,
            sum(
                r["baseline"] if name == "baseline" else r["scores"][name]
                for r in result
            ),
        )


def sessions(tag):
    sys.path.insert(1, str(W / "long/src/retrieval"))
    from eval_utils import evaluate_retrieval

    fresh = load(W / (tag + ".jsonl"))
    assert len(fresh) == 500
    if tag != "original":
        assert load(previous("breadth", tag)) == fresh
    ranked = load(W / (tag + "-ranks.private"))
    redacted = []
    for i, (a, b) in enumerate(zip(fresh, ranked, strict=True)):
        assert (
            str(a["index"]) == str(i) == b["key"]
            and b["ranks"]["original"] == a["weighted"]["top"]
        )
        r = {k: a[k] for k in ("index", "skip", "category", "n", "evidence")}
        r["arms"] = {}
        if tag == "original":
            r["arms"]["flat"] = a["flat"]
        for name, top in b["ranks"].items():
            assert len(top) == len(set(top)) <= 10 and all(0 <= j < r["n"] for j in top)
            d = {"top": top}
            if not r["skip"]:
                for k in (5, 10):
                    d[str(k)] = list(
                        map(
                            float,
                            evaluate_retrieval(
                                top, r["evidence"], list(range(r["n"])), k=k
                            ),
                        )
                    )
                    if name == "original":
                        assert d[str(k)] == a["weighted"][str(k)]
            r["arms"][name] = d
        redacted.append(r)
    archive(tag, redacted)
    for arm in redacted[0]["arms"]:
        print(
            tag,
            arm,
            [
                sum(x["arms"][arm][k][1] for x in redacted if not x["skip"])
                for k in ("5", "10")
            ],
        )


def predictset(tag, arms):
    jobs = {a: byid(W / (a + ".jobs")) for a in arms}
    lock = json.loads((W / (tag + "-inputs.json")).read_text())
    assert lock == {a: sha(W / (a + ".jobs")) for a in arms}
    preds = byid(W / (tag + "-pred.jsonl"))
    keys = set()
    for group in jobs.values():
        for row in group.values():
            h = row["request"]
            assert h == digest(row["prompt"])
            p = preds[h]
            assert p["request"] == h and not p.get("error")
            keys.add(h)
    assert keys == preds.keys()
    return jobs, preds


def base(pred):
    return dict(
        response=digest(pred["prediction"]),
        elapsed_ms=pred["ms"],
        request=pred["request"],
        finish=pred["finish"],
        empty=not bool(pred["prediction"].strip()),
        tokens=pred["usage"]["total_tokens"],
        generated=pred["usage"]["completion_tokens"],
    )


def ruler():
    arms = ("fragment", "record", "both", "link")
    jobs, preds = predictset("retrieval", arms)
    assert all(len(x) == 200 for x in jobs.values())
    old = byid(previous("breadth", "mab-grade"))
    score = scores("Accurate_Retrieval")
    result = []
    for key in jobs["fragment"]:
        assert jobs["fragment"][key]["request"] == old[key]["request"]
        row = dict(key=key, group=old[key]["group"], out={})
        for a in arms:
            job = jobs[a][key]
            pred = preds[job["request"]]
            group, h, v = score(key, pred["prediction"], "substring_exact_match")
            assert group == row["group"]
            row["question"] = h
            row["out"][a] = base(pred) | dict(hit=v, refs=digest(job["loc"]))
        result.append(row)
    archive("documents", result)
    for name in arms:
        print(
            name,
            [
                sum(x["out"][name]["hit"] for x in result if x["group"] == g)
                for g in sorted({p["group"] for p in result})
            ],
        )


def dialogue(tag):
    if tag == "binding":
        from speakers import ARMS, assemble

        jobs, preds, original, reviews = assemble()
        arms = (*ARMS, "reviewed")
    elif tag in ("turns", "ten"):
        from from_turns import ARMS, TEN
        from abstention import refused

        arms = ARMS if tag == "turns" else TEN
        jobs, preds = predictset(tag, arms)
    else:
        arms = {
            "dialogues": ("direct", "hybrid", "nearby", "dated"),
            "observations": ("notes", "sources"),
            "named": ("personal", "grounded"),
        }[tag]
        jobs, preds = predictset(tag, arms)
    assert all(len(jobs[a]) == 1986 for a in arms)
    path = W / "loco/task_eval/evaluation.py"
    src = path.read_text()
    assert src.count("from bert_score import score") == 1
    fn = {}
    exec(
        compile(src.replace("from bert_score import score", ""), str(path), "exec"), fn
    )
    old = byid(previous("breadth", "loco-grade"))
    data = json.loads((W / "locomo10.json").read_text())
    result = {}
    for a in arms:
        for ix, entry in enumerate(data):
            qas = []
            for j, q in enumerate(entry["qa"]):
                key = f"loco.{ix}.{j}"
                job = jobs[a][key]
                if a == "reviewed":
                    final, opinion = reviews[key]
                    pred = original[job["request"]] | dict(prediction=final)
                else:
                    pred = preds[job["request"]]
                if a == "direct":
                    assert job["request"] == old[key]["request"]
                if key not in result:
                    result[key] = dict(key=key, group=q["category"], episode=ix, out={})
                refs = job["refs"]
                ev = q["evidence"]
                received = job.get("read", refs)
                answer = q.get("answer", q.get("adversarial_answer"))
                qas.append(
                    q
                    | dict(
                        answer=answer,
                        prediction=pred["prediction"],
                        prediction_context=refs or ["none"],
                    )
                )
                result[key]["out"][a] = base(pred) | dict(
                    read=sum(t in received for t in ev) / len(ev) if ev else None,
                    links=len(refs),
                )
                if tag in ("turns", "ten"):
                    assert len(set(refs)) == len(refs) and set(received) <= set(refs)
                    result[key]["out"][a].update(
                        origins=digest(refs),
                        refused=refused(pred["prediction"]),
                        scoped=job["scoped"],
                    )
                if a == "reviewed":
                    row = result[key]["out"][a]
                    row["review"] = opinion
                    if opinion:
                        for field in ["elapsed_ms", "tokens", "generated"]:
                            row[field] += opinion[field]
            with redirect_stdout(io.StringIO()):
                values, _, recall = fn["eval_question_answering"](qas)
            for j, (v, rec) in enumerate(zip(values, recall, strict=True)):
                row = result[f"loco.{ix}.{j}"]["out"][a]
                row.update(score=float(v), recall=float(rec))
                assert 0 <= v <= 1 and 0 <= rec <= 1
    assert len(result) == 1986
    archive(tag, result.values())
    for a in arms:
        print(
            a,
            [
                round(
                    100
                    * mean(
                        x["out"][a][field]
                        for x in result.values()
                        if predicate(x["group"])
                    ),
                    3,
                )
                for field, predicate in [
                    ("score", lambda g: g != 5),
                    ("score", lambda g: True),
                    ("recall", lambda g: True),
                ]
            ],
        )


def generated(arm):
    tag = "answer-" + arm
    jobs, preds = predictset(tag, [arm])
    expected = {
        "small-qa": 500,
        "medium-qa": 500,
        "conversational": 300,
        "narrative": 100,
    }[arm]
    assert len(jobs[arm]) == expected
    rows = []
    for k, v in jobs[arm].items():
        p = preds[v["request"]]
        rows.append(
            dict(key=k, words=len(p["prediction"].split()), grade=None, **base(p))
        )
    archive(tag, rows)
    print(
        arm,
        len(rows),
        sum(r["empty"] for r in rows),
        collections.Counter(x["finish"] for x in rows),
    )


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode in ("small", "medium", "original"):
        sessions(mode)
    elif mode in ("dialogues", "observations", "binding", "named"):
        dialogue(mode)
    elif mode == "categories":
        categories()
    elif mode == "retrieval":
        ruler()
    else:
        generated(mode)
