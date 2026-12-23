"""Materialize public inputs without any source answers or QA identifiers."""

from pathlib import Path
import hashlib, json, os
import pyarrow.parquet as pq


def prepare(work):
    path = work / "Conflict_Resolution.parquet"
    if (
        hashlib.sha256(path.read_bytes()).hexdigest()
        != "24d5c3f09ce0ce15625cb9f8a98f44f0d864ca6c94d7b4ad04eb697ca3a5ff45"
    ):
        raise ValueError("wrong dataset")
    rows = pq.read_table(path, columns=["context", "questions"]).to_pylist()
    assert len(rows) == 8 and all(len(r["questions"]) == 100 for r in rows)
    out = work / "visible.json"
    if out.exists():
        assert json.loads(out.read_text()) == rows
    else:
        out.write_text(json.dumps(rows))


if __name__ == "__main__":
    prepare(Path(os.environ["BENCH_ROOT"]))
