"""Read physical JSONL records without splitting U+2028 inside a prompt."""

import sys
from pathlib import Path


def run(tag, arms):
    # Reuse the frozen model, loopback isolation and SHA checks. Only the JSONL
    # reader differs. Iterating over the file preserves Unicode within strings.
    from measure import byid

    sys.path.insert(1, str(Path(__file__).resolve().parent.parent / "live-paths"))
    import predict

    predict.unique = byid
    predict.run(tag, arms)


if __name__ == "__main__":
    run(sys.argv[1], sys.argv[2:])
