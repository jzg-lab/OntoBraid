"""Use the frozen question bank, grader and viewer with the independent host runs."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "clusterpilot/docs/experiments/benchmark"))
import admin
import bench
import protocol

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in {"admin", "audit", "compare"}:
        raise SystemExit(
            "usage: python3 -B lab.py admin | audit TAG... | compare BASE NEW"
        )
    protocol.RUNS = HERE / "runs"
    admin.PLANS = HERE / "plans"
    sys.exit(bench.main())
