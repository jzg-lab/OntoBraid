"""Small native-tool diagnostics with the same job, graph and acceptance criteria."""

from common import LOCAL, local, run_batch, schedule
from link_trial import LIMIT, run


def jobs(on_device=True):
    assert on_device
    cases = ("plain", "relay", "concept", "crowd_out", "long", "member")
    return schedule(
        [
            {
                "case": case,
                "method": "route",
                "format": fmt,
                "limit": 1024 if fmt == "double" else LIMIT,
            }
            for case in cases
            for fmt in ("double", "auto", "space")
        ],
        (LOCAL,),
        1,
        6137,
    )


if __name__ == "__main__":
    import sys

    run_batch(sys.argv[1], jobs(), run, local, 1)
