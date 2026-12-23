"""Private file-backed SQLite: verify complete runs before summarizing."""

import json
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path


def run(exe, dest):
    records = []
    for n in (256, 1024, 4096):
        with tempfile.TemporaryDirectory() as d:
            raw = subprocess.check_output([exe, Path(d) / "measure.sqlite", str(n)])
        r = json.loads(raw)
        assert r["stale"] and len(r["rows"]) == 30
        for mode in sorted({x["mode"] for x in r["rows"]}):
            group = [x for x in r["rows"] if x["mode"] == mode]
            assert {x["run"] for x in group} == set(range(5))
            assert all(
                x["n"] == n
                and x["calls"] == (1 if mode.startswith("route") else n // 64)
                for x in group
            )
            print(
                n,
                mode,
                round(statistics.median(x["ns"] for x in group) * 1e-6, 3),
                "ms",
                flush=True,
            )
        records.append(r)
    with dest.open("x") as f:
        json.dump(records, f, sort_keys=True)
        f.write("\n")


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]))
