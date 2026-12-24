"""Learn citation positions from training supports only. Keep the question, reader and answers frozen."""

import ast
from collections import Counter
import contextlib
import io
import json
import math
from pathlib import Path
import sys
import subprocess
import tempfile
import numpy as np
from catboost import CatBoostClassifier

from second import (
    W,
    sha,
    from_shard,
    digest,
    byid,
    prompt,
    support,
    contents,
    scores,
    fingerprint,
)
from measure import OUT, HERE, archive, put
from paths import LOCK, TRAIN, SEED, ALIAS, words, norm

ARMS = ("fixed", "one", "half", "adaptive", "boost")
SPLITS = {"dev": 7405, "unseen": 1200, "second": 1200}
MODEL = W / "sentence.cbm"
REV = "3635853403a8735609ee997664e1528f4480762a"
SCORER = W / "hpcode/hotpot_evaluate_v1.py"
assert SCORER.read_bytes() == subprocess.check_output(
    ["git", "-C", SCORER.parent, "show", REV + ":" + SCORER.name]
)
sys.path.insert(1, str(SCORER.parent))
import hotpot_evaluate_v1 as hp


def has(needle, text):
    return bool(needle) and " " + needle + " " in " " + text + " "


def snippets(doc, ids):
    for i in ids:
        offset = 0
        for j, s in enumerate(doc["sentences"][i]):
            if offset >= 1200:
                break
            shown = s[: 1200 - offset]
            if shown.strip():
                yield (i, j, shown, len(shown) == len(s))
            offset += len(s)


def features(q, doc, ids):
    parts = list(snippets(doc, ids))
    topic = set(words(q))
    names = [norm(ALIAS.sub("", t)) for t in doc["title"]]
    terms = {i: set(words(names[i])) for i in ids}
    tokens = {(i, j): set(words(s)) for i, j, s, _ in parts}
    counts = Counter(t for s in tokens.values() for t in s)
    weight = {k: math.log((1 + len(parts)) / (v + 0.5)) for k, v in counts.items()}
    text = {i: norm(" ".join(s for v, _, s, _ in parts if i == v)) for i in ids}
    target = topic - set.union(*terms.values())

    def importance(ts):
        return sum(weight.get(t, 0.0) for t in sorted(ts))

    matrix = []
    for i, j, s, _ in parts:
        other = next(k for k in ids if k != i)
        own = terms[i]
        link = terms[other]
        mention = norm(s)
        a = tokens[i, j]
        p = tokens.get((i, j - 1), set())
        n = tokens.get((i, j + 1), set())
        matrix.append(
            [
                j,
                j == 0,
                j == 1,
                len(doc["sentences"][i]),
                len(a),
                len(s),
                len(topic),
                len(own & topic),
                len(link & topic),
                len(topic & a),
                len(target & a),
                len(target & (a | p | n)),
                len(own & a),
                len(link & a),
                len(link & a) / max(1, len(link)),
                len(link & a - topic),
                len(target & p),
                len(target & n),
                importance(a & topic),
                importance(a & target),
                len(own & topic) / max(1, len(own)),
                bool(link and names[other] in mention),
                bool(link and names[other] in text[i]),
                bool(own and names[i] in text[other]),
                len(a & set(text[other].split()) - topic - own - link),
                any(t.isdigit() for t in a),
                len(a & topic) / max(1, len(a)),
                any(t in topic for t in ("born", "year", "when", "date")),
            ]
        )
    return [(i, j) for i, j, _, _ in parts], np.asarray(matrix, dtype=np.float32)


def take(keys, prob, threshold):
    best = {}
    chosen = set()
    for (i, j), v in zip(keys, prob, strict=True):
        if i not in best or v > best[i][0]:
            best[i] = (v, j)
        if v >= threshold:
            chosen.add((i, j))
    chosen.update((i, j) for i, (_, j) in best.items())
    return sorted(chosen)


def fit():
    dev = {fingerprint(r["question"]) for r in from_shard("dev", ["question"])}
    seen = {}
    train = []
    labels = []
    hold = []
    for r in from_shard("unseen", ["question", "context", "supporting_facts"]):
        q, doc = r["question"], r["context"]
        h = fingerprint(q)
        if h in dev or h in seen:
            continue
        seen[h] = None
        target = r["supporting_facts"]
        truth = {
            (doc["title"].index(t), j)
            for t, j in zip(target["title"], target["sent_id"], strict=True)
        }
        ids = sorted({i for i, j in truth})
        assert len(ids) == 2
        keys, x = features(q, doc, ids)
        if len(seen) <= 14000:
            train.append(x)
            labels.extend(int(t in truth) for t in keys)
        else:
            hold.append((keys, x, truth))
        if len(seen) == TRAIN:
            break
    assert (
        len(hold) == 2000
        and len(seen) == TRAIN
        and digest(list(seen)) == LOCK["train-order"]
    )
    model = CatBoostClassifier(
        iterations=180,
        depth=6,
        learning_rate=0.1,
        loss_function="Logloss",
        random_seed=SEED,
        thread_count=2,
        verbose=False,
        allow_writing_files=False,
    )
    model.fit(np.vstack(train), np.asarray(labels))
    assert list(model.classes_) == [0, 1] and not MODEL.exists()
    model.save_model(str(MODEL))
    probabilities = model.predict_proba(
        np.vstack([x for _, x, _ in hold]), thread_count=2
    )[:, 1]
    sweep = {}
    for step in range(10, 91, 5):
        threshold = step / 100
        total = offset = 0
        for keys, x, truth in hold:
            selected = set(
                take(keys, probabilities[offset : offset + len(keys)], threshold)
            )
            total += 2 * len(selected & truth) / (len(selected) + len(truth))
            offset += len(keys)
        assert offset == len(probabilities)
        sweep[step] = total / len(hold)
    best = max(sweep, key=lambda n: (sweep[n], n))
    put(
        "calibration",
        dict(
            train=14000,
            hold=len(hold),
            threshold=best / 100,
            model=sha(MODEL),
            sweep=sweep,
            positions=len(labels),
            order=digest(list(seen)),
        ),
    )
    print("calibration", len(labels), best, sweep[best])


def baseline(split):
    return byid(
        OUT / (("trees-" + split if split != "second" else split) + ".jsonl.gz")
    )


def entries(split):
    b = baseline(split)
    plan = byid(W / ("second.private" if split == "second" else split + "-trees.jsonl"))
    batches = (
        ["second"]
        if split == "second"
        else ["validation", "extra", "reading", "nonlinear"]
    )
    answers = {}
    for name in batches:
        for req, p in byid(W / (name + "-pred.jsonl")).items():
            if req in answers:
                assert answers[req] == p["prediction"]
            answers[req] = p["prediction"]
    assert len(b) == SPLITS[split]
    for i, r in enumerate(from_shard(split, ["question", "context"])):
        key = str(i)
        if key not in b:
            continue
        q, doc = r["question"], r["context"]
        ids = plan[key]["ids"]["full"]
        actual = b[key]["out"]["full"]
        h = digest(prompt(q, doc, ids))
        assert actual["request"] == plan[key]["requests"]["full"] == h
        ans = answers[h]
        assert digest(ans) == actual["response"]
        yield key, q, doc, ids, ans


def predict():
    locked = json.loads((OUT / "calibration.json").read_bytes())
    assert sha(MODEL) == locked["model"]
    detector = CatBoostClassifier().load_model(str(MODEL))
    threshold = locked["threshold"]
    for tag, n in SPLITS.items():
        dest = W / ("cite-" + tag + ".private")
        done = 0
        with dest.open("x") as f:
            for k, q, doc, ids, answer in entries(tag):
                keys, x = features(q, doc, ids)
                prob = detector.predict_proba(x, thread_count=1)[:, 1]
                plain = hp.normalize_answer(answer)
                bold = prob.copy()
                if plain not in ("", "yes", "no", "noanswer", "unknown"):
                    for ix, (i, j, s, _) in enumerate(snippets(doc, ids)):
                        assert keys[ix] == (i, j)
                        bold[ix] += 0.2 * has(plain, hp.normalize_answer(s))
                selected = {
                    "one": take(keys, prob, 2.0),
                    "half": take(keys, prob, 0.5),
                    "adaptive": take(keys, prob, threshold),
                    "boost": take(keys, bold, threshold),
                }
                print(json.dumps(dict(key=k, choices=selected)), file=f)
                done += 1
        assert done == n
        print(tag, n, sha(dest), flush=True)


def grade():
    evidence = {}
    for split, n in SPLITS.items():
        path = W / ("cite-" + split + ".private")
        assert (
            sha(path)
            == json.loads((HERE / "citation-lock.json").read_bytes())[path.name]
        )
        selected = byid(path)
        assert len(selected) == n
        saved = baseline(split)
        submissions = {a: dict(answer={}, sp={}) for a in ARMS}
        summary = {a: Counter() for a in ARMS}
        data = []
        gold = []
        labeled = {
            str(i): z
            for i, z in enumerate(
                from_shard(split, ["id", "answer", "supporting_facts"])
            )
            if str(i) in saved
        }
        for k, q, doc, ids, ans in entries(split):
            y = labeled[k]
            ident = y["id"]
            texts = contents(doc, ids)
            expected = hp.normalize_answer(y["answer"])
            observed = hp.normalize_answer(ans)
            support_list = y["supporting_facts"]
            truth = set(
                zip(support_list["title"], support_list["sent_id"], strict=True)
            )
            seen = {
                (doc["title"][i], j)
                for i, j, s, complete in snippets(doc, ids)
                if complete
            }
            golden = dict(_id=ident, answer=y["answer"], supporting_facts=sorted(truth))
            gold.append(golden)
            out = {}
            choices = {
                a: [[doc["title"][i], j] for i, j in cells]
                for a, cells in selected[k]["choices"].items()
            }
            choices["fixed"] = support(q, doc, ids, ans)[0]
            assert digest(choices["fixed"]) == saved[k]["out"]["full"]["support"]
            for a, items in choices.items():
                m = scores(ans, y["answer"], items, truth, hp.normalize_answer)
                summary[a].update(m)
                submissions[a]["answer"][ident] = ans
                submissions[a]["sp"][ident] = items
                out[a] = dict(
                    count=len(items),
                    support=digest(items),
                    **{v: m[v] for v in ("sp_em", "sp_f1", "joint_em", "joint_f1")},
                )
            comparable = expected not in ("", "yes", "no", "noanswer")
            data.append(
                dict(
                    key=k,
                    question=saved[k]["question"],
                    response=digest(ans),
                    full=truth <= seen,
                    gold_count=len(truth),
                    literal=any(has(expected, hp.normalize_answer(t)) for t in texts)
                    if comparable
                    else None,
                    longer=comparable
                    and observed != expected
                    and has(expected, observed),
                    shorter=comparable
                    and observed != expected
                    and has(observed, expected),
                    unknown=observed == "unknown",
                    out=out,
                )
            )
        assert len(data) == len(gold) == n
        actual = {}
        with tempfile.TemporaryDirectory() as td:
            a_file = Path(td) / "pred.json"
            g_file = Path(td) / "truth.json"
            g_file.write_text(json.dumps(gold))
            for a in ARMS:
                a_file.write_text(json.dumps(submissions[a]))
                with contextlib.redirect_stdout(io.StringIO()) as buf:
                    hp.eval(str(a_file), str(g_file))
                result = ast.literal_eval(buf.getvalue())
                assert len(result) == 12 and result.keys() == summary[a].keys()
                for key, v in result.items():
                    assert math.isclose(
                        v, summary[a][key] / n, abs_tol=1e-12, rel_tol=0.0
                    )
                actual[a] = result
                print(
                    split,
                    a,
                    *(
                        round(result[m] * 100, 3)
                        for m in ("sp_em", "sp_f1", "joint_em", "joint_f1")
                    ),
                    flush=True,
                )
        archive("cited-" + split, data)
        evidence[split] = dict(choices=sha(path), results=actual)
    put("citation-metrics", dict(scorer=sha(SCORER), rev=REV, tasks=evidence))


if __name__ == "__main__":
    {"fit": fit, "predict": predict, "grade": grade}[sys.argv[1]]()
