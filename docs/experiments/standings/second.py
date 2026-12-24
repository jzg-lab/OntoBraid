"""Fresh public training shard. Choose using only questions and unlabelled candidate text."""

import ast
from collections import Counter
from contextlib import redirect_stdout
import io
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

from score_paths import (
    W,
    digest,
    from_shard,
    sha,
    prompt,
    support,
    archive,
    byid,
    put,
    predictset,
    fingerprint,
)
from transfer import SHARDS
from grade_validation import scores
from lab import write
from validation import contents

HERE = Path(__file__).resolve().parent
LOCK = "713661628434fbb19fff7392e2e321e4ed107e3c7c7784d0690946e5f722763f"
SHARDS["second"] = ("second.parquet", LOCK)
ARMS = ("overlap", "full", "guided")


def prepare():
    from paths import choose, CatBoostRanker

    models = {k: CatBoostRanker().load_model(str(W / (k + ".cbm"))) for k in ARMS[:2]}
    previous = {
        fingerprint(t["question"])
        for s in ("dev", "unseen")
        for t in from_shard(s, ["question"])
    }
    included = {}
    total = 0
    for i, t in enumerate(from_shard("second", ["question"])):
        h = fingerprint(t["question"])
        if h not in previous:
            included.setdefault(h, i)
        total += 1
    sample = set(
        sorted(included, key=lambda h: digest("transfer-second-20261223:" + h))[:1200]
    )
    assert len(sample) == 1200 and not (set(included) & previous)
    print("all", total, "eligible", len(included), "sample", len(sample), flush=True)
    jobs = {}
    with (W / "second.private").open("x") as f:
        for i, row in enumerate(from_shard("second", ["question", "context"])):
            q, doc = row["question"], row["context"]
            h = fingerprint(q)
            if included.get(h) != i:
                continue
            ids = choose(q, doc, models)
            requests = {}
            if h in sample:
                for a in ARMS:
                    pair = ids["full" if a == "guided" else a]
                    text = question(q, doc, pair, a)
                    req = digest(text)
                    requests[a] = req
                    jobs.setdefault(
                        req, dict(key=req, request=req, prompt=text, limit=32)
                    )
            print(
                json.dumps(dict(key=str(i), question=h, ids=ids, requests=requests)),
                file=f,
            )
            if (i + 1) % 5000 == 0:
                print(i + 1, "selected", flush=True)
    write(W / "second.jobs", jobs.values())
    print("distinct requests", len(jobs), flush=True)


def question(q, doc, pair, arm):
    if arm != "guided":
        return prompt(q, doc, pair)
    return (
        "Read both passages. Follow any named link between them. For a comparison, check the same property of each subject. "
        "Use the passages only. Give just the requested name, value, short phrase or yes/no, without reasoning. "
        "If unsupported, say unknown.\n"
        + "\n\n".join(contents(doc, pair))
        + "\nQuestion: "
        + q
        + "\nAnswer:"
    )


def freeze():
    lock = HERE / "second-lock.json"
    state = {n: sha(W / n) for n in ["second.private", "second.jobs", "second.parquet"]}
    if lock.exists():
        assert state == json.loads(lock.read_bytes()), "changed second-shard input"
        return
    with lock.open("x") as f:
        print(json.dumps(state, indent=2), file=f)


def grade():
    for path, expected in json.loads((HERE / "second-lock.json").read_text()).items():
        assert sha(W / path) == expected
    _, preds = predictset("second", ["second"])
    plan = byid(W / "second.private")
    sample = {}
    requests = set()
    # Freeze the selected sentence positions before loading any labelled column.
    for i, r in enumerate(from_shard("second", ["question", "context"])):
        row = plan.get(str(i))
        if not row:
            continue
        q, doc = r["question"], r["context"]
        assert fingerprint(q) == row["question"]
        if not row["requests"]:
            continue
        selections = {}
        for a in ARMS:
            ids = row["ids"]["full" if a == "guided" else a]
            req = digest(question(q, doc, ids, a))
            assert req == row["requests"][a]
            requests.add(req)
            selections[a] = support(q, doc, ids, preds[req]["prediction"])[0]
        sample[str(i)] = selections
    assert len(sample) == 1200 and requests == preds.keys()

    evaluator = W / "hpcode"
    rev = "3635853403a8735609ee997664e1528f4480762a"
    path = evaluator / "hotpot_evaluate_v1.py"
    assert path.read_bytes() == subprocess.check_output(
        ["git", "-C", evaluator, "show", rev + ":" + path.name]
    )
    sys.path.insert(0, str(evaluator))
    import hotpot_evaluate_v1 as hp

    gold = []
    sums = {a: Counter() for a in ARMS}
    submissions = {a: dict(answer={}, sp={}) for a in ARMS}
    rows = []
    ensemble = []
    for i, y in enumerate(
        from_shard(
            "second", ["id", "context.title", "type", "answer", "supporting_facts"]
        )
    ):
        key = str(i)
        row = plan.get(key)
        if not row:
            continue
        truth = y["supporting_facts"]
        target = set(truth["title"])
        assert len(target) == 2
        hits = {
            a: target == {y["context"]["title"][k] for k in ids}
            for a, ids in row["ids"].items()
        }
        info = dict(key=key, question=row["question"], group=y["type"])
        ensemble.append(info | dict(hits=hits, chosen=key in sample))
        if key not in sample:
            continue
        ident = y["id"]
        facts = list(zip(truth["title"], truth["sent_id"], strict=True))
        gold.append(dict(_id=ident, answer=y["answer"], supporting_facts=facts))
        out = {}
        for a in ARMS:
            req = row["requests"][a]
            pred = preds[req]
            text = pred["prediction"]
            chosen = sample[key][a]
            submissions[a]["answer"][ident] = text
            submissions[a]["sp"][ident] = chosen
            metrics = scores(text, y["answer"], chosen, facts, hp.normalize_answer)
            sums[a].update(metrics)
            out[a] = dict(
                request=req,
                response=digest(text),
                support=digest(chosen),
                count=len(chosen),
                finish=pred["finish"],
                tokens=pred["usage"]["total_tokens"],
                coverage=hits["full" if a == "guided" else a],
                **{
                    k: metrics[k]
                    for k in ("em", "f1", "sp_em", "sp_f1", "joint_em", "joint_f1")
                },
            )
        rows.append(info | dict(out=out))
    assert len(gold) == len({r["_id"] for r in gold}) == 1200 and len(ensemble) == len(
        plan
    )
    results = {}
    with tempfile.TemporaryDirectory() as temp:
        g = Path(temp) / "gold.json"
        p = Path(temp) / "submission.json"
        g.write_text(json.dumps(gold))
        for a in ARMS:
            p.write_text(json.dumps(submissions[a]))
            with redirect_stdout(io.StringIO()) as f:
                hp.eval(str(p), str(g))
            result = ast.literal_eval(f.getvalue())
            assert len(result) == 12 and result.keys() == sums[a].keys()
            for k, v in result.items():
                assert math.isclose(
                    v, sums[a][k] / len(rows), rel_tol=0.0, abs_tol=1e-12
                )
            results[a] = dict(selected=result)
            print(a, result["em"], result["f1"], result["joint_f1"])
    archive("second", rows)
    archive("second-coverage", ensemble)
    put(
        "second-metrics",
        dict(upstream=rev, scorer=sha(path), shard=LOCK, metrics=results),
    )
    print(
        "articles",
        len(ensemble),
        [sum(t["hits"][a] for t in ensemble) for a in ARMS[:2]],
    )


if __name__ == "__main__":
    {"prepare": prepare, "freeze": freeze, "grade": grade}[sys.argv[1]]()
