"""Generate a self-contained local report from numeric, manifest-checked results."""

from pathlib import Path
import json, sys
from report import Results, database


def build(directory):
    view = Results(directory)
    labels = [
        "before",
        "after",
        "history",
        "current",
        "anchor",
        "shuffled",
        "linked",
        "compact",
        "ordered",
        "quote",
        "fields",
        "plain",
        "raw_anchor",
        "raw_linked",
        "late",
        "late_ordered",
    ]
    old = view.cases("previous")
    arms = [view.cases(n) for n in labels[2:]]
    budget = view.cases("budget", 730)
    trace = view.cases("indirect")
    data = []
    for key, r in old.items():
        models = [a[key] for a in arms]
        points = [r["before"], r["after"]] + models
        data.append(
            [
                key,
                r["group"].split("_")[1],
                r["group"].split("_")[2],
                r["audit"],
                r["kind"],
                "".join(str(p["hit"]) for p in points),
                "".join(str(p["strict"]) for p in points),
                [p["tokens"] for p in models],
                [p.get("count", 0) for p in models],
                trace[key]["introduced"],
                trace[key]["exposed"],
            ]
        )
    coverage = {}
    for group in ["mh", "sh"]:
        sub = [r for r in budget.values() if "_" + group + "_" in r["group"]]
        coverage[group] = dict(
            total=len(sub),
            **{
                k: [sum(t["coverage"][k][i] for t in sub) for i in range(5)]
                for k in ["current", "linked", "shuffled"]
            },
        )
    template = Path(__file__).with_name("view.template").read_text()
    payload = json.dumps(
        dict(rows=data, coverage=coverage, db=database(view)), separators=(",", ":")
    )
    return template.replace("/*FROZEN*/null", payload)


if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    output = Path(sys.argv[1]) if len(sys.argv) > 1 else root / "comparison.html"
    output.write_text(build(root / "results"))
