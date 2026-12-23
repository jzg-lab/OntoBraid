"""Package numeric per-item scores, public fingerprints and aggregate timings only."""

import hashlib, json, gzip, re, sys
from pathlib import Path
from lab import W, rows, source, digest

SETS = """previous list quote fields plain dependency history current anchor linked shuffled compact ordered budget damage repeat
hp dev unseen passage graphbaseline validity1 validity2 validity3 handoff rules strict-pilot strict extend
language voting classify time binding shapes scale native raw_anchor raw_linked late late_ordered indirect""".split()
FORBIDDEN = {
    "answer",
    "answers",
    "text",
    "prompt",
    "question",
    "context",
    "raw",
    "subjects",
    "prediction",
    "original",
    "output",
}


def screen(obj):
    if type(obj) == dict:
        if FORBIDDEN.intersection(obj):
            raise ValueError("unreviewed text fields")
        for k, v in obj.items():
            screen(k)
            screen(v)
    if type(obj) == list:
        for item in obj:
            screen(item)
    if type(obj) == str and (
        len(obj) > 170
        or re.search(r"/Users/|/private/|Bearer |sk-[0-9a-zA-Z]{12}|https?://", obj)
    ):
        raise ValueError("unreviewed private data")


def publish(target):
    if target.exists():
        raise FileExistsError("use a new directory")
    target.mkdir()
    for tag in SETS:
        records = rows(W / (tag + ".graded"))
        screen(records)
        data = "".join(
            json.dumps(x, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
            + "\n"
            for x in records
        )
        (target / (tag + ".jsonl.gz")).write_bytes(
            gzip.compress(data.encode(), mtime=0)
        )

    def dump(name, value):
        screen(value)
        (target / name).write_text(
            json.dumps(value, sort_keys=True, indent=2, ensure_ascii=False) + "\n"
        )

    for name in ["inputs-public.json", "replay-gate.json", "native-compare.json"]:
        dump(name, json.loads((W / name).read_bytes()))
    labels = {}
    clusters = {}
    for i, r in enumerate(source()):
        for j, q in enumerate(r["questions"]):
            clusters[f"{i}.{j}"] = labels.setdefault(q, len(labels))
    dump("clusters.json", clusters)
    dump("selection.json", json.loads((W / "control/selection.json").read_text()))
    protocols = {}
    for tag in ("graphbaseline", "validity1", "validity2", "validity3"):
        folder = W / "host/docs/experiments/benchmark/runs" / tag
        protocol = json.loads((folder / "protocol.json").read_text())
        finish = json.loads((folder / "finish.json").read_text())
        protocols[tag] = {
            k: protocol[k]
            for k in (
                "head",
                "source",
                "model",
                "binary",
                "environment",
                "repeat",
                "variant",
            )
        }
        protocols[tag].update(
            finish=finish,
            questions=digest(protocol["questions"]),
            order=digest(protocol["order"]),
        )
    dump("host.json", protocols)
    (target / "SHA256SUMS").write_text(
        "".join(
            f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n"
            for p in sorted(target.iterdir())
        )
    )


if __name__ == "__main__":
    publish(Path(sys.argv[1]))
