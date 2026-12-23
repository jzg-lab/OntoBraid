"""One output per distinct prompt within a batch. No labels enter the local server."""

import sys
from lab import W, digest, rows, unique
from answer import batch


def infer(name, arms):
    jobs = {}
    for arm in arms:
        for row in rows(W / (arm + ".jobs")):
            h = digest(row["prompt"])
            assert h == row["request"]
            jobs.setdefault(h, (h, row["prompt"], row.get("limit", 20), {}))
    dest = W / (name + "-pred.jsonl")
    if dest.exists() and not unique(dest).keys() <= jobs.keys():
        raise ValueError("use a fresh batch name")
    batch(list(jobs.values()), dest)
    done = unique(dest)
    assert done.keys() == jobs.keys()
    assert all(r.get("error") is None and r["request"] == h for h, r in done.items())
    print(name, len(done), "distinct requests")


if __name__ == "__main__":
    infer(sys.argv[1], sys.argv[2:])
