"""Measure how the closed grammar changes the conditional handoff trial."""

from pathlib import Path
import sys
from guarded import run
from lab import W


def combine(raw):
    # Inline both sources so the isolated driver's fingerprint covers them.
    addon = Path(__file__).with_name("strict.py").read_text()
    addon = "\n".join(
        line
        for line in addon[: addon.index("if __name__")].splitlines()
        if not line.startswith("from validity import ")
    )
    return raw + "\n" + addon + "\nreview=strict_review\n"


if __name__ == "__main__":
    run(
        W,
        Path(__file__).with_name("validity.py"),
        sys.argv[1],
        int(sys.argv[2]),
        shape=combine,
        report_only=True,
    )
