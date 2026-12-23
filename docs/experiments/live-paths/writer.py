"""Interleave four isolated writer variants. Never open a user database."""

import json
import sqlite3
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

VARIANTS = ("base", "lazy", "plain", "active")


def run(original, candidate, checker, dest):
    result = {key: [] for key in VARIANTS}
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        result["mixed"] = json.loads(
            subprocess.check_output([checker, original, root / "mixed.sqlite"])
        )
        for i in range(5):
            rotation = i % len(VARIANTS)
            for name in VARIANTS[rotation:] + VARIANTS[:rotation]:
                db = root / f"{name}-{i}.sqlite"
                mode = "measure"
                if name in {"plain", "active"}:
                    flag = "--tracked" if name == "active" else "--plain"
                    subprocess.run([checker, flag, db], check=True)
                    mode = "prepared"
                exe = original if name == "base" else candidate
                r = json.loads(subprocess.check_output([exe, mode, db]))
                with sqlite3.connect(f"{db.as_uri()}?mode=ro", uri=True) as conn:
                    enabled = conn.execute(
                        "SELECT count(*) FROM sqlite_master WHERE type='table' AND name='cognition_link_change'"
                    ).fetchone()[0]
                    assert bool(enabled) == (name == "active")
                    if enabled:
                        r["changes"] = conn.execute(
                            "SELECT count(*), max(tick) FROM cognition_link_change"
                        ).fetchone()
                        assert r["changes"] == (r["n"], 3 * r["n"])
                conn.close()
                result[name].append(r)
    with dest.open("x") as f:
        json.dump(result, f, sort_keys=True)
        f.write("\n")
    print(result["mixed"])
    for name in VARIANTS:
        print(
            name,
            {
                k: statistics.median(x[k] for x in result[name])
                for k in result[name][0]
                if k != "changes"
            },
        )


if __name__ == "__main__":
    run(*(Path(x).resolve() for x in sys.argv[1:]))
