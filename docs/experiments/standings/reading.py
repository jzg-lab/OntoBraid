"""Unanswered 1200-question sample. Same text, with a short extraction cue and optional markers."""

import ast
from collections import Counter
from contextlib import redirect_stdout
import io
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile

from measure import W, OUT, HERE, archive, put, digest, sha, byid, predictset
from second import from_shard, fingerprint, support, scores, prompt, contents

SCORER = W / "hpcode/hotpot_evaluate_v1.py"
REV = "3635853403a8735609ee997664e1528f4480762a"
assert SCORER.read_bytes() == subprocess.check_output(
    ["git", "-C", SCORER.parent, "show", REV + ":" + SCORER.name]
)
sys.path.insert(1, str(SCORER.parent))
import hotpot_evaluate_v1 as hp

SIMPLE = ("old", "exact", "marked")
MODES = SIMPLE + ("retry", "check")
START = "Copy the shortest exact answer from the passages, or say yes or no. If unknown, say unknown. Answer only.\n"
TAG = "extract"


def sample(start=1200):
    path = W / "second.private"
    assert sha(path) == json.loads((HERE / "second-lock.json").read_bytes())[path.name]
    index = byid(path)
    keys = sorted(
        index, key=lambda k: digest("transfer-second-20261223:" + index[k]["question"])
    )
    assert len(keys) == 45211 and set(keys[:1200]) == {
        k for k, r in index.items() if r["requests"]
    }
    assert start in (1200, 2400)
    chosen = keys[start : start + 1200]
    assert not any(index[k]["requests"] for k in chosen)
    assert len({index[k]["question"] for k in keys[: start + 1200]}) == start + 1200
    return {k: index[k] for k in chosen}


def inputs(start=1200):
    frozen = sample(start)
    for i, r in enumerate(from_shard("second", ["question", "context"])):
        k = str(i)
        if k not in frozen:
            continue
        q = r["question"]
        assert fingerprint(q) == frozen[k]["question"]
        yield k, q, r["context"], frozen[k]["ids"]["full"]


def prepare(*, repeat=False):
    from citations import MODEL, features, take, CatBoostClassifier

    calibration = json.loads((OUT / "calibration.json").read_bytes())
    assert calibration["model"] == sha(MODEL)
    model = CatBoostClassifier().load_model(str(MODEL))
    count = 0
    path = W / ("repeat.jobs" if repeat else TAG + ".jobs")
    with path.open("x") as f:
        for k, q, doc, ids in inputs(2400 if repeat else 1200):
            pos, x = features(q, doc, ids)
            hint = set(
                take(
                    pos,
                    model.predict_proba(x, thread_count=1)[:, 1],
                    calibration["threshold"],
                )
            )
            raw = contents(doc, ids)
            new = []
            for i, t in zip(ids, raw, strict=True):
                start = doc["title"][i] + "\n"
                offset = 0
                display = start
                original = start
                for j, s in enumerate(doc["sentences"][i]):
                    if offset >= 1200:
                        break
                    piece = s[: 1200 - offset]
                    if (i, j) in hint:
                        display += "★"
                    display += piece
                    original += piece
                    offset += len(s)
                assert t == original
                new.append(display)

            def prompt_for(texts):
                return START + "\n\n".join(texts) + "\nQuestion: " + q + "\nAnswer:"

            prompts = [prompt(q, doc, ids), prompt_for(raw), prompt_for(new)]
            assert prompts[1] == prompts[2].replace("★", "") and len(set(prompts)) == 3
            names = SIMPLE
            if repeat:
                from repeat import ARMS, variants

                names = ARMS
                prompts = variants(prompts[0], prompts[2].removeprefix(START))
            for a, text in zip(names, prompts, strict=True):
                print(
                    json.dumps(
                        dict(
                            key=k + "." + a, request=digest(text), prompt=text, limit=32
                        ),
                        ensure_ascii=False,
                    ),
                    file=f,
                )
            count += 1
    assert count == 1200
    print("prepared", count, sha(path))


def grade():
    assert (
        sha(W / (TAG + ".jobs"))
        == json.loads((HERE / "reading-lock.json").read_bytes())["extract.jobs"]
    )
    jobs, preds = predictset(TAG, [TAG])
    assert len(jobs[TAG]) == len(preds) == 3600
    rows = {}
    guesses = {}
    for k, q, doc, ids in inputs():
        seen = contents(doc, ids)
        assert jobs[TAG][k + ".old"]["prompt"] == prompt(q, doc, ids)
        simple = START + "\n\n".join(seen) + "\nQuestion: " + q + "\nAnswer:"
        assert (
            jobs[TAG][k + ".exact"]["prompt"]
            == simple
            == jobs[TAG][k + ".marked"]["prompt"].replace("★", "")
        )
        material = [" " + hp.normalize_answer(t) + " " for t in seen]

        def fits(txt):
            v = hp.normalize_answer(txt)
            return v in ("yes", "no") or (
                v not in ("", "unknown", "noanswer")
                and any(" " + v + " " in item for item in material)
            )

        details = {}
        asked = {}
        for m in SIMPLE:
            req = jobs[TAG][k + "." + m]["request"]
            result = preds[req]
            answer = result["prediction"]
            asked[m] = (answer, support(q, doc, ids, answer)[0])
            details[m] = dict(
                request=req,
                response=digest(answer),
                finish=result["finish"],
                count=len(asked[m][1]),
                tokens=result["usage"]["total_tokens"],
                fits=fits(answer),
            )
        for m, a, b in [("retry", "old", "exact"), ("check", "exact", "marked")]:
            second = not details[a]["fits"]
            use = second and details[b]["fits"]
            sel = b if use else a
            details[m] = details[sel] | dict(
                tokens=details[a]["tokens"] + second * details[b]["tokens"],
                second=second,
                use=use,
            )
            asked[m] = asked[sel]
        rows[k] = dict(key=k, question=fingerprint(q), out=details)
        guesses[k] = asked
    score_frozen(rows, guesses, sample(), MODES, "extraction")


def score_frozen(rows, guesses, pool, modes, name, *, forms=False):
    assert len(rows) == 1200 and rows.keys() == guesses.keys() == pool.keys()
    submissions = {m: dict(answer={}, sp={}) for m in modes}
    sums = {m: Counter() for m in modes}
    truth = []
    for i, r in enumerate(
        from_shard(
            "second", ["id", "type", "answer", "context.title", "supporting_facts"]
        )
    ):
        k = str(i)
        if k not in rows:
            continue
        item = rows[k]
        doc = pool[k]["ids"]["full"]
        sf = r["supporting_facts"]
        want = list(zip(sf["title"], sf["sent_id"], strict=True))
        truth.append(dict(_id=r["id"], answer=r["answer"], supporting_facts=want))
        item["group"] = r["type"]
        if forms:
            item["binary"] = hp.normalize_answer(r["answer"]) in ("yes", "no")
        paired = set(sf["title"]) == {r["context"]["title"][t] for t in doc}
        for a, (answer, selected) in guesses[k].items():
            v = scores(answer, r["answer"], selected, want, hp.normalize_answer)
            sums[a].update(v)
            item["out"][a].update(
                coverage=paired,
                **{
                    col: v[col]
                    for col in ("em", "f1", "sp_em", "sp_f1", "joint_em", "joint_f1")
                },
            )
            submissions[a]["answer"][r["id"]] = answer
            submissions[a]["sp"][r["id"]] = selected
    assert len(truth) == len({v["_id"] for v in truth}) == 1200
    measured = {}
    with tempfile.TemporaryDirectory() as t:
        goal = Path(t) / "reference.json"
        trial = Path(t) / "prediction.json"
        goal.write_text(json.dumps(truth))
        for a in modes:
            trial.write_text(json.dumps(submissions[a]))
            with redirect_stdout(io.StringIO()) as buf:
                hp.eval(str(trial), str(goal))
            numbers = ast.literal_eval(buf.getvalue())
            assert len(numbers) == 12 and numbers.keys() == sums[a].keys()
            for key, n in numbers.items():
                assert math.isclose(
                    n, sums[a][key] / len(rows), rel_tol=0.0, abs_tol=1e-12
                )
            measured[a] = {"selected": numbers}
            print(a, numbers["em"], numbers["f1"], numbers["joint_f1"])
    put(name + "-metrics", dict(scorer=sha(SCORER), upstream=REV, metrics=measured))
    archive(name, rows.values())


if __name__ == "__main__":
    {"grade": grade, "prepare": prepare}[sys.argv[1]]()
