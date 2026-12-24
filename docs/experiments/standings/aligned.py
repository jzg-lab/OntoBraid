"""Recount public evidence retrieval artifacts on the same eligible LongMemEval-S IDs.

Treat third-party submissions as observations, not official results. This file
must not be imported by any of the selection or local generation stages.
"""

import collections
import json

import ijson
from measure import W, UP, archive, put, sha, digest, byid, OUT

SOURCE = W / "sources"
FILES = (
    "cfjson",
    "cfmd",
    "papr5",
    "paprdoc",
    "qm",
    "qmjs",
    "basira1",
    "basira2",
    "basira",
    "oprecall",
    "odbmetric",
)


def path(name):
    return SOURCE / ("extra-" + name + ".txt")


def entries(name):
    data = list(map(json.loads, path(name).open()))
    keyed = {r["question_id"]: r for r in data}
    assert len(keyed) == len(data) == 500
    return keyed


def measure(order, goal):
    assert len(order) >= 5 and goal
    return {
        str(k): len(set(order[:k]) & goal) for k in (1, 5, 10, 20) if len(order) >= k
    }


def align():
    hashes = {p: sha(path(p)) for p in FILES}
    source = W / "long-s-mirror.json"
    assert (
        sha(source)
        == json.loads((UP / "breadth/results/inputs.json").read_bytes())[source.name]
    )
    assert (
        hashes["cfjson"]
        == "059c778ca389e2a5939505800acffd6349f0be7ada579238023d342784214932"
    )
    cf = json.loads(path("cfjson").read_bytes())
    papr = entries("papr5")
    qmg = json.loads(path("qmjs").read_bytes())["results"]
    a, b = entries("basira1"), entries("basira2")
    assert set(a) == set(b) == set(papr)
    labels = collections.Counter()
    original = byid(OUT / "dual-small.jsonl.gz")
    result = []
    with source.open("rb") as f:
        for i, (r, ref, ext) in enumerate(
            zip(ijson.items(f, "item"), cf["rows"], qmg, strict=True)
        ):
            name = r["question_id"]
            local = original[str(i)]
            assert local["question"] == digest(r["question"])
            goal = set(r["answer_session_ids"])
            ids = r["haystack_session_ids"]
            assert len(ids) == len(r["haystack_sessions"])
            assert {ids[j] for j in local["targets"]} == goal
            assert name == ref["question_id"] and name in papr
            assert set(ref["gold_sessions"]) == goal
            assert ref["question_type"] == local["category"] == r["question_type"]
            assert ext["idx"] == i and ext["question"] == r["question"][:120]
            assert ext["n_sessions"] == ref["n_sessions"] == len(ids)
            assert ext["n_gold"] == ref["n_gold"] == len(goal)
            assert local["skip"] == name.endswith("_abs") == ref["is_abstention"]
            p = papr[name]["top20_session_ids"]
            v = ref["retrieved_sessions"]
            assert (
                len(p) == 20
                and len(v) == 10
                and p[:5] == papr[name]["top5_session_ids"]
            )
            assert set(p) <= set(ids) and set(v) <= set(ids)
            assert a[name]["hypothesis"] == b[name]["hypothesis"]
            verdict = []
            for source_result in (a[name], b[name]):
                t = source_result["autoeval_label"]
                assert t["model"] == "gpt-4o-2024-08-06" and type(t["label"]) is bool
                verdict.append("1" if t["label"] else "0")
            labels["".join(verdict)] += 1
            q = {}
            for method in ("plain_cosine", "chunked_cosine"):
                hits = ext[method]
                assert 0 <= hits["r1"] <= hits["r5"] <= hits["r10"] <= 1
                assert all(hits[k] in (0.0, 1.0) for k in ("r1", "r5", "r10"))
                q[method] = {k[1:]: int(hits[k]) for k in ("r1", "r5", "r10")}
            result.append(
                dict(
                    key=str(i),
                    question=local["question"],
                    skip=local["skip"],
                    n=len(goal),
                    duplicate=len(set(ids)) < len(ids),
                    cf=measure(v, goal),
                    papr=measure(p, goal),
                    original=measure(
                        [ids[j] for j in local["ranks"]["original"]], goal
                    ),
                    # QMG provides hits and not the list of retrieved sessions.
                    any_only=q,
                )
            )
    assert len(result) == 500 and len({r["question_id"] for r in cf["rows"]}) == 500
    chosen = [v for v in result if not v["skip"]]
    assert len(chosen) == 470 and sum(r["n"] for r in chosen) == 890
    for k in ("1", "5", "10"):
        numbers = cf["summary"]["overall"]
        assert round(numbers["any_recall@" + k] * 470) == sum(
            v["cf"][k] > 0 for v in chosen
        )
        assert round(numbers["all_evidence@" + k] * 470) == sum(
            v["cf"][k] == v["n"] for v in chosen
        )
    assert [sum(v["papr"][k] == v["n"] for v in chosen) for k in ("5", "20")] == [
        460,
        467,
    ]
    other = json.loads(path("odbmetric").read_bytes())["questions"]
    assert (
        len(other) == 470
        and 'DEFAULT_DATA = BENCHMARK_DIR / "longmemeval_oracle.json"'
        in path("oprecall").read_text()
    )
    archive("aligned", result)
    put(
        "external",
        dict(
            sha256=hashes,
            basira=dict(
                labels=dict(labels),
                unchanged_responses=len(result),
                judge="gpt-4o-2024-08-06",
            ),
            opendb=dict(
                samples=len(other),
                maximum=max(len(v["recalled_session_ids"]) for v in other),
                exactly_target=sum(
                    set(v["recalled_session_ids"]) == set(v["answer_session_ids"])
                    for v in other
                ),
            ),
        ),
    )
    print("aligned", len(chosen), dict(labels))


if __name__ == "__main__":
    align()
