"""Cross-check the answers with an independent truth table for the small fixture."""

import gzip
import json
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path

from report import load, require

HERE = Path(__file__).resolve().parent
MODES = ("strict", "registered", "split", "bound")


def oracle(cue, states, mode):
    # Inputs don't include the expected device identifiers. Ground truth is
    # computed only here, after the full Rust program returns.
    a, b, c = states
    expected = set()
    if a == 0:
        expected.add(22)
        if b == c == 0:
            expected.add(21)
    accept = (0, 1) if mode == "registered" else (0,)
    primary = cue == 0 or (mode != "strict" and cue in (1, 3))
    secondary = mode != "strict" and cue >= 2
    other = secondary and mode != "bound"
    candidates = set()
    if other:
        candidates.add(23)
    if primary and a in accept:
        candidates.add(22)
        if b in accept and c in accept:
            candidates.add(21)
    # Every check is either confirmed, registered only, or blocked.
    active = primary and a in accept
    copy = active and b in accept
    steps = [
        ([0] if cue == 0 else [1, 1] if cue == 3 else [1]),
        [a] * primary + [0] * secondary,
        [b, 0] * active + [0] * other,
        [0] * active + [c] * copy + [0] * other,
    ]
    counts = []
    for i, values in enumerate(steps):
        registered = (
            values.count(1)
            if (not i and mode != "strict") or mode == "registered"
            else 0
        )
        counts.append(
            [values.count(0), registered, len(values) - values.count(0) - registered]
        )
    calls = 1 + primary + secondary + active + other + active + copy + other
    return expected, {"steps": counts, "devices": sorted(candidates), "calls": calls}


def audit(records):
    summary = {mode: [Counter() for _ in range(4)] for mode in MODES}
    require(len(records) == 256, "case count")
    for i, record in enumerate(records):
        cue = i // 64
        states = [i // 16 % 4, i // 4 % 4, i % 4]
        require(
            (record["key"], record["states"], record["cue"]) == (str(i), states, cue),
            "fixture",
        )
        require(set(record["out"]) == set(MODES), "hint conditions")
        for mode, read in record["out"].items():
            expected, prediction = oracle(cue, states, mode)
            require(read == prediction, f"hint mismatch {i} {mode}")
            actual = set(read["devices"])
            summary[mode][cue].update(
                {
                    "n": 1,
                    "available": int(bool(expected)),
                    "exact": int(bool(expected) and actual == expected),
                    "missing": len(expected - actual),
                    "other_project": int(23 in actual),
                    "unverified": len(actual - expected - {23}),
                    "empty": int(not actual),
                    "only_wrong": int(actual == {23}),
                    "calls": read["calls"],
                }
            )
    return {k: {"total": sum(v, Counter()), "by_cue": v} for k, v in summary.items()}


def run(dest):
    exe = Path(os.environ.get("HINTS_BIN", HERE.parents[2] / "target/release/hints"))
    items = json.loads(subprocess.check_output([exe]))
    audit(items)
    content = "".join(
        json.dumps(x, sort_keys=True, separators=(",", ":")) + "\n" for x in items
    )
    with (dest / "hints.jsonl.gz").open("xb") as f:
        f.write(gzip.compress(content.encode(), mtime=0))


if __name__ == "__main__":
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "results"
    if len(sys.argv) > 1:
        run(folder)
    for mode, summary in audit(load(folder, "hints")).items():
        print(mode, dict(summary["total"]), [row["exact"] for row in summary["by_cue"]])
