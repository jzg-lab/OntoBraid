"""Transfer the frozen pair ranker. HotpotQA enters only during the final, post-answer audit."""

from collections import Counter
import json
import math
import re
import sys
import subprocess
from measure import UP, W, OUT, HERE, base, byid, predictset, archive, put, digest, sha

GROUP = "ruler_qa2_421K"
ARMS = ("ten_66", "ten_103", "neighbors_66", "neighbors_103", "reserve", "guided")


def candidates():
    from documents import data, Pair, MiniLM, words, np, fuse, sortidx

    legacy = byid(W / "both.jobs")
    [(name, _, raw, qs)] = [r for r in data("Accurate_Retrieval") if r[1] == GROUP]
    docs = [t.strip() for t in re.split(r"(?m)^Document \d+:\s*", raw)[1:]]
    titles = [s.splitlines()[0] for s in docs]
    assert len(set(titles)) == len(docs) == 3307 and len(qs) == 100
    bodies = [s.split("\n", 1)[1] for s in docs]
    queries = [s.split("Now Answer the Question:")[-1].strip() for s in qs]
    reader = Pair()
    lex = reader.rank(docs, queries, 50)
    reader.close()
    model = MiniLM(W)
    cos = (
        np.array([model.embed(t) for t in queries])
        @ np.array([model.embed(t[:1600]) for t in docs]).T
    )

    # Link by full, contiguous title. No access to HotpotQA candidates or IDs.
    def clean(t):
        return " " + " ".join(re.findall(r"[^\W_]+", t.casefold())) + " "

    names = [clean(t) for t in titles]
    texts = [clean(t) for t in bodies]
    terms = [set(words(t)) for t in docs]
    counts = Counter(w for t in terms for w in t)

    def points(t):
        return sum(math.log((len(docs) + 1) / (1 + counts[w])) for w in sorted(t))

    def strong(title):
        return len(title.strip()) >= 3 and bool(words(title))

    with (W / "crossing-sources.private").open("x") as o:
        print(json.dumps(docs, ensure_ascii=False), file=o)
    with (W / "crossing-candidates.private").open("x") as f:
        for i, q in enumerate(queries):
            key = f"{name}.{i}"
            dense = sortidx(cos[i])[:50]
            initial = fuse([(lex[i][1], 1), (dense, 1)])
            assert initial[:4] == legacy[key]["loc"]
            weights = {}
            for order in (lex[i][1], dense):
                for j, id_ in enumerate(order):
                    weights[id_] = weights.get(id_, 0) + 1 / (8 + j)
            targets = set(words(q))
            neighbors = Counter()
            fixed = initial[:6]
            for rank, k in enumerate(fixed):
                unused = targets - terms[k]
                for j, t in enumerate(names):
                    if j in fixed:
                        continue
                    forward = t in texts[k] and strong(t)
                    reverse = names[k] in texts[j] and strong(names[k])
                    if not forward and not reverse:
                        continue
                    s = (
                        (1 if forward else 0.62)
                        * (
                            1
                            + points(terms[j] & unused)
                            + 0.4 * points(terms[j] & targets)
                            + 10 * weights.get(j, 0)
                        )
                        / (rank + 2) ** 0.7
                    )
                    neighbors[j] = max(neighbors[j], s)
            extra = sorted(neighbors, key=lambda u: (-neighbors[u], titles[u]))
            connected = list(dict.fromkeys(fixed + extra[:4] + initial))[:10]
            assert len(connected) == len(set(initial)) == 10
            print(
                json.dumps(dict(key=key, q=q, ten=initial, neighbors=connected)), file=f
            )
    print("prepared", len(queries))


def rank():
    from paths import choose, CatBoostRanker

    for a, file in [("full", "paths-lock.json"), ("overlap", "controls-lock.json")]:
        # Metadata in a locally rebuilt model need not be byte-identical.
        # Pin its choices and the actual cross-benchmark prompts regardless.
        expected = json.loads((HERE / file).read_bytes())
        if sha(W / (a + ".cbm")) != expected[a + ".cbm"]:
            for n, h in expected.items():
                if n.endswith((".jobs", "-trees.jsonl", "-controls.jsonl")):
                    assert sha(W / n) == h
    models = {
        v: CatBoostRanker().load_model(str(W / (v + ".cbm")))
        for v in ("overlap", "full")
    }
    docs = json.loads((W / "crossing-sources.private").read_bytes())
    legacy = byid(W / "both.jobs")
    with (W / "crossing.jobs").open("x") as f:
        for k, r in byid(W / "crossing-candidates.private").items():
            ids = {}
            for name in ("ten", "neighbors"):
                pool = r[name]
                lines = [docs[j].split("\n", 1) for j in pool]
                doc = dict(
                    title=[x[0] for x in lines],
                    sentences=[re.split(r"(?<=[.!?])\s+", x[1]) for x in lines],
                )
                chosen = choose(r["q"], doc, models)
                for suffix, a in [("66", "overlap"), ("103", "full")]:
                    ids[name + "_" + suffix] = [pool[i] for i in chosen[a]]
            ids["reserve"] = list(dict.fromkeys(ids["neighbors_103"] + r["ten"]))[:4]
            ids["guided"] = ids["neighbors_103"]
            stem = "Use the excerpts to answer. Give a short phrase, no explanation.\n"

            def prompt(a, order):
                lead = (
                    stem
                    if a != "guided"
                    else (
                        "Read both passages. Follow any named link between them. For a comparison, check the same property of each subject. "
                        "Use the passages only. Give just the requested name, value, short phrase or yes/no, without reasoning. If unsupported, say unknown.\n"
                    )
                )
                return (
                    lead
                    + "\n".join(docs[i][:720] for i in order)
                    + "\nQuestion: "
                    + r["q"]
                    + "\nAnswer:"
                )

            assert prompt("original", r["ten"][:4]) == legacy[k]["prompt"]
            for a in ARMS:
                text = prompt(a, ids[a])
                print(
                    json.dumps(
                        dict(
                            key=k + "." + a,
                            request=digest(text),
                            prompt=text,
                            loc=ids[a],
                            limit=40,
                        ),
                        ensure_ascii=False,
                    ),
                    file=f,
                )
    locked = json.loads((HERE / "followup-lock.json").read_bytes())
    assert sha(W / "crossing.jobs") == locked["crossing.jobs"]
    print("planned", len(byid(W / "crossing.jobs")))


def grade():
    # The transfer itself ran entirely on MAB inputs. Start from complete outputs.
    jobs, fresh = predictset("crossing", ["crossing"])
    anchors, earlier = predictset("retrieval", ["fragment", "record", "both", "link"])
    assert len(jobs["crossing"]) == 600
    from documents import data
    from measure import scores
    import pyarrow.parquet as pq

    sys.path.insert(1, str(UP / "live-paths"))
    from pairs import fingerprint, from_shard, TRAIN
    from hotpot import norm
    from second import LOCK

    path = W / "hpcode/hotpot_evaluate_v1.py"
    assert path.read_bytes() == subprocess.check_output(
        [
            "git",
            "-C",
            path.parent,
            "show",
            "3635853403a8735609ee997664e1528f4480762a:" + path.name,
        ]
    )
    sys.path.insert(1, str(path.parent))
    from hotpot_evaluate_v1 import exact_match_score, normalize_answer

    dev = {
        fingerprint(r["question"]): r
        for r in from_shard("dev", ["question", "answer", "supporting_facts.title"])
    }
    seen = list(
        dict.fromkeys(
            fingerprint(r["question"])
            for r in from_shard("unseen", ["question"])
            if fingerprint(r["question"]) not in dev
        )
    )
    assert (
        digest(seen[:TRAIN])
        == json.loads((UP / "live-paths/pairing-inputs.json").read_bytes())[
            "train-order"
        ]
    )
    assert sha(W / "second.parquet") == LOCK
    second = {
        fingerprint(q)
        for q in pq.read_table(W / "second.parquet", columns=["question"])[
            "question"
        ].to_pylist()
    }
    repeated = {}
    source_questions = {}
    for prefix, g, _, qs in data("Accurate_Retrieval"):
        if not g.startswith("ruler"):
            continue
        if g == GROUP:
            source_questions = {f"{prefix}.{i}": v for i, v in enumerate(qs)}
        keys = {fingerprint(q) for q in qs}
        assert len(keys) == 100
        repeated[g] = dict(
            dev=len(keys & dev.keys()),
            learn=len(keys & set(seen[:TRAIN])),
            first_other=len(keys & set(seen[TRAIN:])),
            second=len(keys & second),
        )
    put("shared-questions", repeated)
    docs = json.loads((W / "crossing-sources.private").read_bytes())
    titles = [norm(s.splitlines()[0]) for s in docs]
    raw = pq.read_table(
        W / "Accurate_Retrieval.parquet", columns=["metadata.source", "answers"]
    ).to_pylist()
    [answers] = [t["answers"] for t in raw if t["source"] == GROUP]
    bases = byid(OUT / "documents.jsonl.gz")
    grader = scores("Accurate_Retrieval")
    rows = []
    for k, r in byid(W / "crossing-candidates.private").items():
        h = fingerprint(r["q"])
        # Five questions have whitespace at the boundary. The benchmark's
        # identifier is the raw question digest. The prompts use strip().
        assert r["q"] == source_questions[k].strip()
        assert h == fingerprint(source_questions[k])
        target = dev[h]
        want = set(map(norm, target["supporting_facts"]["title"]))
        assert len(want) == 2

        def cover(ids):
            return want <= {titles[i] for i in ids}

        out = {}
        for a in ("record", "both", "link", *ARMS):
            if a in ARMS:
                job = jobs["crossing"][k + "." + a]
                pred = fresh[job["request"]]
            else:
                job = anchors[a][k]
                pred = earlier[job["request"]]
            text = pred["prediction"]
            g, question, hit = grader(k, text, "substring_exact_match")
            assert g == GROUP and question == bases[k]["question"] == digest(
                source_questions[k]
            )
            out[a] = base(pred) | dict(
                hit=hit,
                em=int(exact_match_score(text, target["answer"])),
                coverage=cover(job["loc"]),
                view=digest(job["loc"]),
            )
            if a not in ARMS:
                assert all(
                    out[a][b] == bases[k]["out"][a][b]
                    for b in ["hit", "request", "response"]
                )
        matching = normalize_answer(target["answer"]) in {
            normalize_answer(t) for t in answers[int(k.split(".")[-1])]
        }
        rows.append(
            dict(
                key=k,
                question=h,
                same_answer=matching,
                available=want <= set(titles),
                ten=cover(r["ten"]),
                neighbors=cover(r["neighbors"]),
                out=out,
            )
        )
    assert len(rows) == len({r["question"] for r in rows}) == 100
    archive("crossing", rows)
    print("questions", repeated)
    print(
        {
            k: sum(r[k] for r in rows)
            for k in ("same_answer", "available", "ten", "neighbors")
        }
    )
    for a in out:
        print(a, [sum(r["out"][a][m] for r in rows) for m in ["coverage", "hit", "em"]])


if __name__ == "__main__":
    {"candidates": candidates, "rank": rank, "grade": grade}[sys.argv[1]]()
