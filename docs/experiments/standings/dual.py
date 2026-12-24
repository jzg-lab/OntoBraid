"""A second retrieval protocol including the assistant side. Never use type for routing."""

import re
import sys
import json
from collections import Counter
import ijson
from measure import W, load, archive, digest, UP, sha, OUT
from sessions import Pair, FILES, fuse, representations, terms, snippet

CUE = re.compile(
    r"\b(?:you(?:'ve)? (?:previously |once |also )?(?:mention|give|tell|suggest|provid|advi|say|said|recommend|told|gave|share|list|help|create|explain|offer|propos|write|wrote|talk)|your (?:answer|advice|response|recommendation|suggestion|idea|list)|assistant)",
    re.I,
)


def provide(sessions, w, top, n, limit, replies):
    chars = 0
    usable = []
    for i in top:
        h = sessions[i]
        scored = []
        for j, t in enumerate(h):
            if t["role"] != "user":
                continue
            ask = t["content"]
            answer = (
                h[j + 1]["content"]
                if j + 1 < len(h) and h[j + 1]["role"] == "assistant"
                else ""
            )
            value = sum(w.get(v, 0) for v in sorted(set(terms(ask))))
            aux = sum(w.get(v, 0) for v in sorted(set(terms(answer))))
            scored.append((value + 0.28 * aux, j, ask, answer))
        selected = []
        for rank, (_, j, ask, answer) in enumerate(sorted(scored, reverse=True)[:n]):
            excerpt = snippet(ask, w, limit) if limit else ask
            chars += len(excerpt)
            if rank < replies:
                chars += len(snippet(answer, w, 170))
            selected.append([j, excerpt == ask])
        usable.append([i, selected])
    return dict(chars=chars, visible=usable)


def prepare(tag):
    path = W / FILES[tag]
    assert (
        sha(path)
        == json.loads((UP / "breadth/results/inputs.json").read_text())[path.name]
    )
    previous = load(W / (tag + "-ranks.private"))
    rust = Pair()
    with path.open("rb") as src, (W / (tag + "-dual.private")).open("x") as out:
        for ix, (item, p) in enumerate(
            zip(ijson.items(src, "item"), previous, strict=True)
        ):
            q = item["question"]
            h = [
                [dict(role=t["role"], content=t["content"]) for t in seq]
                for seq in item["haystack_sessions"]
            ]

            def rank(role, seq=h, query=q):
                texts = [
                    " ".join(
                        t["content"] for t in s if role is None or t["role"] == role
                    )
                    for s in seq
                ]
                return rust.rank(texts, [query], 10)[0][1]

            a = rank("assistant")
            both = rank(None)
            orig = p["ranks"]["mixed"]
            assert p["key"] == str(ix)
            assistant = bool(CUE.search(q))
            weights = (1, 3, 2) if assistant else (3, 0.4, 1)
            views = dict(
                original=orig,
                together=both,
                equal=fuse([(orig, 1), (a, 1), (both, 1)]),
                routed=fuse(list(zip([orig, a, both], weights, strict=True))),
            )
            w = representations(q, h)[3]
            delivery = {
                "four": provide(h, w, orig[:5], 4, 185, 1),
                "full": provide(h, w, orig[:5], 5, None, 2),
            }
            print(
                json.dumps(
                    dict(
                        key=str(ix),
                        q=digest(q),
                        assistant=assistant,
                        views=views,
                        delivery=delivery,
                    )
                ),
                file=out,
            )
            if (ix + 1) % 100 == 0:
                print(tag, ix + 1, flush=True)
    rust.close()
    assert ix == 499


def grade(tag):
    ranked = load(W / (tag + "-dual.private"))
    original = load(OUT / (tag + ".jsonl.gz"))
    metrics = Counter()
    out = []
    with (W / FILES[tag]).open("rb") as f:
        for i, (r, p, old) in enumerate(
            zip(ijson.items(f, "item"), ranked, original, strict=True)
        ):
            ids = r["haystack_session_ids"]
            truth = set(r["answer_session_ids"])
            assert p["q"] == digest(r["question"]) and p["key"] == str(i)
            assert p["views"]["original"] == old["arms"]["mixed"]["top"]
            skip = "_abs" in r["question_id"]
            assert skip == (old["skip"] == "abs")
            target = [k for k, s in enumerate(ids) if s in truth]
            assert len(target) == len(truth) > 0
            metrics["skip"] += skip
            for a, top in p["views"].items():
                if not skip:
                    metrics[a] += int(set(target) <= set(top[:5]))
            d = {}
            if not old["skip"]:
                labels = {
                    k: {
                        j
                        for j, t in enumerate(r["haystack_sessions"][k])
                        if t["role"] == "user" and t.get("has_answer")
                    }
                    for k in old["evidence"]
                }
                for name, v in p["delivery"].items():
                    view = {k: dict(selection) for k, selection in v["visible"]}
                    some = all(
                        any(j in view.get(k, {}) for j in l) for k, l in labels.items()
                    )
                    intact = all(
                        any(view.get(k, {}).get(j) for j in l)
                        for k, l in labels.items()
                    )
                    d[name] = dict(some=some, intact=intact, chars=v["chars"])
                    metrics[name + "-intact"] += intact
            out.append(
                dict(
                    key=str(i),
                    question=p["q"],
                    category=old["category"],
                    skip=skip,
                    assistant=p["assistant"],
                    targets=target,
                    ranks=p["views"],
                    delivery=d,
                )
            )
    assert len(out) == 500 and metrics["skip"] == 30
    print(tag, dict(metrics), flush=True)
    archive("dual-" + tag, out)


if __name__ == "__main__":
    for tag in ("small", "medium"):
        {"prepare": prepare, "grade": grade}[sys.argv[1]](tag)
