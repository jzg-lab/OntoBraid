"""Replay only the selection part of CL-Bench from archived question hashes.
The old runner did not preserve SQL text. Neither inference nor SQL is scored here.
"""

import gzip
import sys
import tempfile
from functools import lru_cache
from shared import NEW, OLD, Path, W, digest, hashlib, json, re, subprocess

B = W / "host/docs/experiments/benchmark"
sys.path.insert(0, str(B / "official"))
from recall import MiniLM


def main():
    spec = json.loads((B / "official/plan.json").read_text())["embedding"]
    for name in ("tokenizer.json", "model.onnx"):
        assert hashlib.sha256((W / name).read_bytes()).hexdigest() == spec[name]
    embed = lru_cache(maxsize=128)(MiniLM(W).embed)
    root = B / "ascent/roundchallenge"
    raw = W / "cl/data/database_exploration"
    questions = {
        digest(x["question"].strip()): x["question"].strip()
        for p in raw.glob("questions*.json")
        for x in json.loads(p.read_text())
    }
    assert len(questions) == 50
    results = []
    ignored = set(
        "what which where with from this that between have than many number their average".split()
    )
    for roll in range(5):
        rows = json.load(gzip.open(root / f"challenge-{roll}.json.gz"))["rows"]
        assert len(rows) == len({r["question"] for r in rows}) == 40
        with tempfile.TemporaryDirectory() as tmp:
            seen = set()
            for n, item in enumerate(rows, 1):
                assert item["n"] == n and item["cold"] == (n in [1, 21])
                if item["cold"]:
                    seen = set()
                q = questions[item["question"]]
                terms = sorted(set(re.findall("[a-z]{4,}", q.lower())) - ignored)[
                    :49
                ] + ["local-queries"]
                msg = dict(n=n, terms=terms, pool=20, review=True)
                replies = []
                for j, exe in enumerate([OLD / "graph", NEW / "graph"]):
                    proc = subprocess.Popen(
                        [exe, Path(tmp) / f"{j}-{item['epoch']}.sqlite"],
                        stdin=subprocess.PIPE,
                        stdout=subprocess.PIPE,
                        text=True,
                    )
                    print(json.dumps(msg), file=proc.stdin, flush=True)
                    hits = json.loads(proc.stdout.readline())
                    assert (
                        hits["candidates"] == item["candidates"]
                        and (hits["schema"] is None) == item["cold"]
                    )
                    assert all(x["n"] in seen for x in hits["good"])
                    vec = embed(q)

                    def sim(x):
                        return sum(a * b for a, b in zip(vec, embed(x["question"]))), x[
                            "n"
                        ]

                    picked = [
                        x["n"] for x in sorted(hits["good"], key=sim, reverse=True)[:3]
                    ]
                    assert picked == item["hits"], (roll, n, picked, item["hits"])
                    # Only after checking the selection, feed past success and opaque identifiers.
                    opaque = item["queries"][-1]["sql"] if item["automatic"] else None
                    note = (
                        dict(
                            n=n,
                            question=q,
                            sql=opaque,
                            query=opaque,
                            ok=item["correct"],
                        )
                        if item["automatic"]
                        else None
                    )
                    trace = dict(
                        correct=item["correct"],
                        query=opaque,
                        submitted=item["submitted"],
                        observations=[x["result"] for x in item["queries"]],
                    )
                    print(
                        json.dumps(dict(schema=item["schema"], note=note, trace=trace)),
                        file=proc.stdin,
                        flush=True,
                    )
                    audit = json.loads(proc.stdout.readline())
                    proc.stdin.close()
                    proc.stdout.close()
                    assert proc.wait(timeout=10) == 0
                    assert audit == item["graph"], (roll, n, audit, item["graph"])
                    replies.append(digest([hits, audit]))
                assert replies[0] == replies[1]
                if item["automatic"] and item["correct"]:
                    seen.add(n)
                results.append(
                    dict(
                        run=roll,
                        n=n,
                        selected=picked,
                        candidates=hits["candidates"],
                        reply=replies[0],
                    )
                )
        print("verified", roll, len(results), flush=True)
    with (W / "selection.json").open("x") as f:
        json.dump(results, f)


if __name__ == "__main__":
    main()
