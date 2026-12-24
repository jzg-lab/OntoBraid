"""Grade three paired ablations after their inputs and actual replies are fixed."""

import ast
from collections import Counter
import hashlib
from contextlib import redirect_stdout
import io
import json
import math
from pathlib import Path
import tempfile

from measure import HERE, W, byid, put, archive, sha, predictset, digest
from reading import prompt, support, from_shard, fingerprint, SCORER, REV, scores, hp
from score_paths import content_lock

SPLITS = {"dev": 7405, "unseen": 1200, "second": 1200}
ARMS = ("bit", "arrows")
SEED = 20261223


def load_replies():
    locked = json.loads((HERE / "minimal-lock.json").read_bytes())
    for name, value in locked.items():
        assert sha(W / name) == value, name
    jobs, preds = predictset("minimal", ["minimal"])
    assert jobs["minimal"].keys() == preds.keys()
    fresh = set(preds)
    content = json.loads((HERE / "answer-lock.json").read_bytes())
    for tag in ("reading", "extra", "validation", "nonlinear", "controls", "second"):
        path = W / (tag + "-pred.jsonl")
        if path.name in content:
            assert content_lock(path) == content[path.name]["content"]
            old = byid(path)
        else:
            _, old = predictset(tag, [tag])
        assert not fresh.intersection(old)
        for k, r in old.items():
            assert not r.get("error") and r["request"] == k
            first = preds.setdefault(k, r)
            assert first["prediction"] == r["prediction"]
            assert first["finish"] == r["finish"]
            assert first["usage"]["total_tokens"] == r["usage"]["total_tokens"]
    return preds, fresh, locked


def choose_pointers(tag, n, predictions, used):
    plan = byid(W / f"minimal-{tag}.private")
    assert len(plan) == n
    pointers = {}
    for i, r in enumerate(from_shard(tag, ["question", "context"])):
        key = str(i)
        if key not in plan:
            continue
        q, doc = r["question"], r["context"]
        h = hashlib.sha256(q.encode()).hexdigest() if tag == "dev" else fingerprint(q)
        p = plan[key]
        assert p["question"] == h
        paths = {}
        for arm in ARMS:
            pair = p["ids"][f"{SEED}.{arm}"]
            req = digest(prompt(q, doc, pair))
            assert req == p["requests"][arm]
            paths[arm] = support(q, doc, pair, predictions[req]["prediction"])[0]
            used.add(req)
        pointers[key] = paths
    assert pointers.keys() == plan.keys()
    return plan, pointers


def validate(truth, answers, totals):
    actual = {}
    with tempfile.TemporaryDirectory() as work:
        ref = Path(work) / "truth.json"
        result = Path(work) / "submission.json"
        ref.write_text(json.dumps(truth))
        for a, v in answers.items():
            result.write_text(json.dumps(v))
            with redirect_stdout(io.StringIO()) as buf:
                hp.eval(str(result), str(ref))
            measured = ast.literal_eval(buf.getvalue())
            assert len(measured) == 12 and measured.keys() == totals[a].keys()
            for k, x in measured.items():
                assert math.isclose(
                    x, totals[a][k] / len(truth), abs_tol=1e-12, rel_tol=0.0
                )
            actual[a] = dict(selected=measured)
    return actual


def grade():
    preds, fresh, locked = load_replies()
    used = set()
    jobs = {tag: choose_pointers(tag, n, preds, used) for tag, n in SPLITS.items()}
    assert fresh <= used
    metrics = {}
    for tag, (plan, pointers) in jobs.items():
        out = []
        gold = []
        total = {a: Counter() for a in ARMS}
        submitted = {a: dict(answer={}, sp={}) for a in ARMS}
        for i, r in enumerate(
            from_shard(
                tag, ["id", "context.title", "answer", "type", "supporting_facts"]
            )
        ):
            key = str(i)
            if key not in plan:
                continue
            p = plan[key]
            truth = r["supporting_facts"]
            titles = set(truth["title"])
            assert len(titles) == 2
            facts = list(zip(truth["title"], truth["sent_id"], strict=True))
            ident = r["id"]
            gold.append(dict(_id=ident, answer=r["answer"], supporting_facts=facts))
            hits = {
                a: titles == {r["context"]["title"][j] for j in pair}
                for a, pair in p["ids"].items()
            }
            assert len(hits) == 15
            replies = {}
            for arm in ARMS:
                req = p["requests"][arm]
                pred = preds[req]
                text = pred["prediction"]
                selected = pointers[key][arm]
                submitted[arm]["answer"][ident] = text
                submitted[arm]["sp"][ident] = selected
                v = scores(text, r["answer"], selected, facts, hp.normalize_answer)
                total[arm].update(v)
                replies[arm] = dict(
                    request=req,
                    response=digest(text),
                    support=digest(selected),
                    count=len(selected),
                    coverage=hits[f"{SEED}.{arm}"],
                    finish=pred["finish"],
                    tokens=pred["usage"]["total_tokens"],
                    fresh=req in fresh,
                    **{
                        k: v[k]
                        for k in ("em", "f1", "sp_em", "sp_f1", "joint_em", "joint_f1")
                    },
                )
            out.append(
                dict(
                    key=key,
                    question=p["question"],
                    group=r["type"],
                    hits=hits,
                    out=replies,
                )
            )
        assert len(gold) == len({r["_id"] for r in gold}) == SPLITS[tag]
        metrics[tag] = validate(gold, submitted, total)
        archive(f"minimal-{tag}", out)
        print(tag, {a: sum(r["hits"][a] for r in out) for a in out[0]["hits"]})
        print(tag, {a: total[a]["em"] for a in ARMS})
    put(
        "minimal-metrics",
        dict(
            metrics=metrics,
            upstream=REV,
            scorer=sha(SCORER),
            locks=locked,
            fresh=len(fresh),
            distinct=len(used),
            predictions=sha(W / "minimal-pred.jsonl"),
        ),
    )


if __name__ == "__main__":
    grade()
