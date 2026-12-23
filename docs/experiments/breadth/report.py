"""Offline verification of the frozen public scores. Python 3.11+."""

import gzip, json, hashlib, sys, math
from statistics import mean, stdev
from pathlib import Path

root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("results")
if not __debug__:
    raise RuntimeError("Run without -O")
for row in (root / "SHA256SUMS").read_text().splitlines():
    h, name = row.split("  ")
    assert hashlib.sha256((root / name).read_bytes()).hexdigest() == h, name


def read(name):
    p = root / name
    return json.loads(
        gzip.decompress(p.read_bytes()) if name.endswith(".gz") else p.read_bytes()
    )


def records(name, n):
    rows = list(
        map(
            json.loads,
            gzip.decompress((root / (name + ".jsonl.gz")).read_bytes()).splitlines(),
        )
    )
    assert len({r.get("key", r.get("index")) for r in rows}) == len(rows) == n
    return rows


def avg(rows, k="score"):
    return round(mean(r[k] for r in rows if r[k] is not None) * 100, 3)


def runs(data, scores):
    assert len(scores) == 5
    assert math.isclose(mean(scores), data["mean"], abs_tol=1e-8)
    assert math.isclose(stdev(scores) / math.sqrt(5), data["sem"], abs_tol=1e-8)
    print(round(data["mean"], 6), "+/-", round(data["sem"], 6))


db = read("historical.json")
print("Historical database", db["correct"], "/200")
runs(db, db["scores"])
assert [(x["run"], x["n"]) for x in read("selection.json")] == [
    (i, j) for i in range(5) for j in range(1, 41)
]
for task in ["band", "study", "cards"]:
    for mode in ["0", "1", "list"]:
        data = read(f"{task}-{mode}.json")
        print(task, mode, end=" ")
        runs(data, [sum(r["rewards"]) for r in data["runs"]])
        if mode == "list":
            assert data == read(task + "-1.json")
for name in ["small", "medium"]:
    rows = [r for r in records(name, 500) if not r["skip"]]
    assert len(rows) == 419 and read("flat.json")[name] == dict(n=500, different=[])
    for m in ["flat", "common", "weighted"]:
        for k in ["5", "10"]:
            for r in rows:
                assert bool(r[m][k][1]) == set(r["evidence"]).issubset(
                    r[m]["top"][: int(k)]
                )
            print(
                name,
                m,
                k,
                "all",
                sum(r[m][k][1] for r in rows),
                "ndcg",
                round(mean(r[m][k][2] for r in rows), 4),
            )
loco = records("loco-grade", 1986)
print(
    "LoCoMo",
    avg(loco),
    avg([r for r in loco if r["group"] != "5"]),
    avg(loco, "official_recall"),
)
mab = records("mab-grade", 3271)
for rows in [loco, mab]:
    print(
        "empty",
        sum(r["empty"] for r in rows),
        "length",
        sum(r["finish"] == "length" for r in rows),
    )
    for g in sorted({r["group"] for r in rows}):
        part = [r for r in rows if r["group"] == g]
        print(g, len(part), avg(part))
old = {r["key"]: r for r in mab if r["group"].startswith("factconsolidation")}
new = records("targeted-grade", 800)
assert old.keys() == {r["key"] for r in new}
for g in ["sh", "mh"]:
    part = [(old[r["key"]], r) for r in new if f"_{g}_" in r["group"]]
    assert len(part) == 400 and all(a["group"] == b["group"] for a, b in part)
    same = [(a, b) for a, b in part if a["request"] == b["request"]]
    print(
        g,
        "before/after tokens",
        [
            (
                sum(pair[i]["score"] for pair in part),
                sum(pair[i]["tokens"] for pair in part),
            )
            for i in [0, 1]
        ],
        "gained",
        sum(a["score"] < b["score"] for a, b in part),
        "lost",
        sum(a["score"] > b["score"] for a, b in part),
        "identical prompts/changed scores",
        len(same),
        sum(a["score"] != b["score"] for a, b in same),
    )
pair = read("paired-vendor.json")
print(
    "host",
    pair["gate"],
    pair["comparable"],
    {k: len(v) for k, v in pair["groups"].items()},
)
before, after = [
    read(x + "-metrics.json.gz")["by_case"] for x in ["embedded01", "vendored01"]
]
assert before.keys() == after.keys() and len(before) == 408
print("changed cases", [k for k in before if before[k]["status"] != after[k]["status"]])
