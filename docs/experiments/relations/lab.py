"""Read only the local, answer-free projection during prediction."""

import json, os, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BREADTH = HERE.parent / "breadth"
W = Path(os.environ["BENCH_ROOT"]).resolve()
sys.path.insert(1, str(BREADTH))
from shared import digest as digest

INSTRUCTIONS = (
    "Answer using the numbered facts ONLY, even if they differ from the real world. "
    "Larger serial numbers replace earlier facts about the same relation. Follow the chain of relations. "
    "Give just the final short answer.\n"
)


def prompt(q, facts):
    return (
        INSTRUCTIONS
        + "\n".join(f.text for f in facts)
        + "\nQuestion: "
        + q
        + "\nAnswer:"
    )


def source():
    return json.loads((W / "visible.json").read_text())


def rows(p):
    return list(map(json.loads, p.read_text().splitlines()))


def unique(p):
    r = rows(p)
    d = {x["key"]: x for x in r}
    if len(r) != len(d):
        raise ValueError(f"duplicate keys in {p.name}")
    return d


def write(p, records):
    body = "".join(
        json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n" for r in records
    )
    if p.exists():
        if p.read_text() != body:
            raise ValueError(f"refusing to replace {p.name}")
    else:
        p.write_text(body)
