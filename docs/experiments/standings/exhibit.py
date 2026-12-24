"""Embed a verified selection of the numeric results in the offline comparison page."""

import argparse
import json
from pathlib import Path
import re
import report

PAGE = Path(__file__).with_name("comparison.html")
TAG = '<script type="application/json" id="evidence">'


def mab_leaders(ref):
    """Keep the original column order and all tied leaders in each paper."""
    out = {}
    for source, columns in (("authors", "author_columns"), ("sea", "sea_columns")):
        rows = ref[source]
        out[source] = {}
        for field in ref["sea_columns"]:
            i = ref[columns].index(field)
            high = max(row[i] for row in rows.values())
            names = [
                name.removesuffix(" (ours)")
                for name, row in rows.items()
                if row[i] == high
            ]
            out[source][field] = dict(names=names, best=high)
    return out


def payload(d):
    cl = d["cl"]
    refs = report.read("references")
    methods = [
        "interval-fill",
        "study-1",
        "cards-1",
        "database",
        "growth-product",
        "band-0",
        "band-1",
        "study-0",
        "cards-0",
        "reserve-fill",
        "interval-window",
        "interval-spacing",
    ]
    return dict(
        hotpot=d["hotpot"],
        dependence=d["dependence"],
        minimal=d["minimal"],
        reading=d["reading"],
        form=d["form"],
        repeat=d["repeat"],
        citations=d["citations"],
        stream={a: cl["standings"][a] for a in methods},
        stress=cl["stress"],
        long=d["long"],
        aligned=d["aligned"],
        chunking=d["chunking"],
        choices=d["session_choices"],
        pairs=d["pair_rank"],
        turns=d["turn_rank"],
        windows=d["windows"],
        generated=d["generated"],
        chronology=d["chronology"],
        allocations=d["allocations"],
        retention=d["retention"],
        loco=d["loco"],
        dialogueOnly=d["dialogue_only"],
        mab=d["mab"]["columns"],
        leaders=mab_leaders(refs["mab"]),
        codeBest=max(
            v["mean"] for v in refs["cl"]["entries"]["codebase_adaptation"].values()
        ),
        clBest=max(refs["cl"]["overall"].values()),
        databaseModels=d["database_models"],
        community=d["community"],
        visibility=d["visibility"],
        conflictReview=d["conflict_review"],
        shared=d["shared_turns"],
        calendar=d["calendar"],
        rotation=d["rotation"],
        crossing=d["crossing"],
        control=d["events"],
        handover=d["handover"]["total"],
        cost=d["cost"],
    )


def page(d):
    text = PAGE.read_text()
    assert text.count(TAG) == 1
    head, rest = text.split(TAG)
    old, sep, foot = rest.partition("</script>")
    assert (
        sep
        and "fetch(" not in text
        and "http://" not in text.replace("http://www.w3.org/2000/svg", "")
    )
    assert not re.search(
        r"<(script|img|link|iframe)\b[^>]+(?:src|href)\s*=", text, re.I
    )
    body = json.dumps(
        d, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).replace("<", r"\u003c")
    assert json.loads(body) == d
    return head + TAG + body + sep + foot


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--write", action="store_true")
    fresh = page(payload(report.run()))
    if args.parse_args().write:
        PAGE.write_text(fresh)
    assert PAGE.read_text() == fresh, "comparison.html has stale evidence"
    print("verified", PAGE.name)
