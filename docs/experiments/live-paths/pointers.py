"""Rerank source sentences after retrieval without changing the underlying answer."""

import hashlib
import json
import math
import sys
from pathlib import Path

from reader import HERE, fingerprint, prompt

# isort: split
from hotpot import norm
from lab import W, digest, unique, write
from shared import words
from transfer import from_shard

from grade import archive, sha
from support_first import sentences
from validation import support

MODES = ("prior", "after", "more", "mixed", "answer", "context")


def point(q, doc, ids, w, pred):
    logits = {
        (title, pos): sum(a * b for a, b in zip(features, w, strict=True))
        for (title, pos), features in sentences(q, doc, ids)
    }
    lines = {}
    for i in ids:
        remaining = 1200
        title = doc["title"][i]
        for pos, text in enumerate(doc["sentences"][i]):
            if remaining <= 0:
                break
            visible = text[:remaining]
            remaining -= len(visible)
            if visible.strip():
                lines[title, pos] = norm(visible), set(words(visible))
    assert lines.keys() == logits.keys()
    weights = {
        w: math.log((len(lines) + 1) / (sum(w in ws for _, ws in lines.values()) + 0.5))
        for w in sorted(set(words(q)))
    }
    answer = norm(pred)
    use = answer.strip() not in {"", "yes", "no", "noanswer", "unknown"}
    result = {"mixed": [], "answer": [], "context": []}
    for i, j in zip(ids, reversed(ids), strict=True):
        title = doc["title"][i]
        other = norm(doc["title"][j])
        own = set(words(title))
        scores = {}
        for key, (line, terms) in lines.items():
            if key[0] != title:
                continue
            value = logits[key] + sum(
                v for t, v in weights.items() if t not in own and t in terms
            )
            if len(other.strip()) >= 3 and other in line:
                value += 3
            scores[key] = (value, value + 3 if use and answer in line else value)
        first = next(iter(scores))
        best = max(scores, key=lambda key: scores[key][0])
        final = max(scores, key=lambda key: scores[key][1])
        result["mixed"].append(list(best))
        result["answer"].append(list(final))
        if first != final and norm(title) not in lines[final][0]:
            result["context"].append(list(first))
        result["context"].append(list(final))
    return result


def predictions(held):
    files = (
        ["reading-pred.jsonl"]
        if held
        else ["validation-pred.jsonl", "extra-pred.jsonl"]
    )
    data = {}
    for name in files:
        rows = unique(W / name)
        assert not rows.keys() & data.keys()
        data.update(rows)
    assert len(data) == (3527 if held else 12524)
    assert all(r["key"] == r["request"] and not r.get("error") for r in data.values())
    return data


def prepare(held):
    frozen = json.loads((HERE / "support-inputs.json").read_text())
    assert all(sha(W / key) == v for key, v in frozen.items())
    w = json.loads((W / "source-selector.json").read_text())["weights"]
    if held:
        lock = json.loads((HERE / "read-inputs.json").read_text())
        assert sha(W / "reading-plan.jsonl") == lock["reading-plan.jsonl"]
        old = unique(W / "reading-plan.jsonl")
    else:
        old = unique(W / "pair-plan.jsonl")
        prior = unique(W / "support-first.jsonl")
    replies = predictions(held)
    out = []
    for i, r in enumerate(
        from_shard("unseen" if held else "dev", ["question", "context"])
    ):
        k = str(i)
        if k not in old:
            continue
        p = old[k]
        q, doc = r["question"], r["context"]
        if held:
            assert fingerprint(q) == p["question"]
            item = p["out"]["connected"]
            ids = [doc["title"].index(title) for title in item["titles"]]
            request = item["request"]
            more = item["selected"]
        else:
            assert hashlib.sha256(q.encode()).hexdigest() == p["question"]
            ids = p["choices"]["connected"]
            request = p["requests"]["connected"]
            more = prior[k]["more"]
        assert (
            len(ids) == 2 and ids[0] < ids[1] and digest(prompt(q, doc, ids)) == request
        )
        pred = replies[request]["prediction"]
        before, first = support(q, doc, ids, "")
        after, _ = support(q, doc, ids, pred)
        new = point(q, doc, ids, w, pred)
        selected = {"prior": before, "after": after, "more": more, **new}
        assert tuple(selected) == MODES
        out.append(
            {
                "key": k,
                "question": p["question"],
                "request": request,
                "titles": [doc["title"][j] for j in ids],
                "response": digest(pred),
                "selected": selected,
                "first": first,
            }
        )
    assert len(out) == len(old) == (1200 if held else 7405)
    name = "held" if held else "dev"
    path = W / (name + "-pointers.jsonl")
    write(path, out)
    print(name, len(out), sha(path), flush=True)


def grade(dest, held):
    name = "held" if held else "dev"
    file = W / (name + "-pointers.jsonl")
    source = json.loads((HERE / "pointers-inputs.json").read_text())[name]
    assert source == sha(file)
    replies = predictions(held)
    plans = {}
    for k, p in unique(file).items():
        assert digest(replies[p["request"]]["prediction"]) == p["response"]
        plans[k] = {
            "question": p["question"],
            "out": {
                m: {
                    "request": p["request"],
                    "titles": p["titles"],
                    "first": p["first"],
                    "selected": p["selected"][m],
                }
                for m in MODES
            },
        }
    from grade_validation import evaluate

    rows, metrics = evaluate(MODES, plans, replies, held_out=held)
    compact = []
    for r in rows:
        info = r["out"]
        compact.append(
            {
                "key": r["key"],
                "question": r["question"],
                "request": info["after"]["request"],
                "response": info["after"]["response"],
                "out": {
                    m: {
                        k: t[k]
                        for k in (
                            "count",
                            "support",
                            "sp_em",
                            "sp_f1",
                            "joint_em",
                            "joint_f1",
                        )
                    }
                    for m, t in info.items()
                },
            }
        )
    archive(dest, name + "-pointers", compact)
    with (dest / (name + "-pointers.json")).open("x") as f:
        json.dump({**metrics, "source": source}, f, sort_keys=True, indent=2)
        f.write("\n")


if __name__ == "__main__":
    if sys.argv[1:] == ["prepare"]:
        for held in (False, True):
            prepare(held)
        with (W / "pointers-inputs.json").open("x") as f:
            json.dump(
                {k: sha(W / (k + "-pointers.jsonl")) for k in ("dev", "held")},
                f,
                sort_keys=True,
                indent=2,
            )
            f.write("\n")
    elif sys.argv[1] == "grade":
        for held in (False, True):
            grade(Path(sys.argv[2]), held)
    else:
        raise ValueError("use prepare or grade OUT")
