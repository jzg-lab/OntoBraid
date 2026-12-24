"""Inspect actual name and alias witnesses, including late duplicate hits."""

import argparse

from common import ROOT, compact, digest, read
from graph import opened


def inventory(case, n):
    # An early substring can shadow a full alias. A second matching object
    # appears well after the first page, or only outside this viewer's scope.
    g = {"nodes": [], "edges": [], "aliases": {}, "allowed": None, "visible": None}

    def add(name, *aliases):
        key = len(g["nodes"]) + 1
        g["nodes"].append([key, "device", name])
        if aliases:
            g["aliases"][str(key)] = list(aliases)
        return key

    if case != "none":
        add("S210", "S21-backup", "s21", "S21")
    for i in range(n):
        add(f"工作区-{i}" if case == "sparse" else f"旧S21-{i}")
    if case in ("multiple", "hidden"):
        last = add("S21")
        if case == "hidden":
            g["visible"] = list(range(1, last))
    expected = []
    for key, _, title in g["nodes"]:
        if g["visible"] is not None and key == last:
            continue
        labels = [title, *g["aliases"].get(str(key), [])]
        exact = [text for text in labels if text.lower() == "s21"]
        partial = [text for text in labels if "s21" in text.lower()]
        if partial:
            expected.append([key, (exact or partial)[0]])
    return g, expected


def collect(k, width, exact=False):
    after = None
    actual = []
    scans = pages = us = 0
    first = None
    while True:
        q = {"op": "search", "term": "S21", "limit": width, "after": after}
        if exact:
            q.update(op="resolve_name", **{"class": {"entity": "device"}})
        result = k.line(compact(q))
        us += result["us"]
        page = result["value"]
        assert "error" not in page and not page["unknown"]
        pages += 1
        scans += page["scans"]
        assert len(page["nodes"]) == len(page["matched"]) <= width
        actual.extend([n[0], m] for n, m in zip(page["nodes"], page["matched"]))
        if pages == 1:
            first = {
                "truncated": page["truncated"],
                "exact": sum(m.lower() == "s21" for _, m in actual),
            }
        after = page["after"]
        assert page["truncated"] == (after is not None)
        if after is None:
            break
        assert pages < 10000
    return actual, {
        "pages": pages,
        "scans": scans,
        "first": first,
        "hits": len(actual),
        "exact": sum(m.lower() == "s21" for _, m in actual),
        "witnesses": digest(actual),
        "us": us,
    }


def sweep():
    for case in ("unique", "multiple", "hidden", "none", "sparse"):
        for n in (
            (8, 128, 4096, 16384, 65536)
            if case == "sparse"
            else (1, 7, 8, 63, 64, 511, 512, 4096)
        ):
            g, expected = inventory(case, n)
            for mapped in (False, True):
                with opened({**g, "mapped": mapped}) as k:
                    for width in (8, 128, 512):
                        result, stats = collect(k, width)
                        assert result == expected
                        if case == "multiple" and n >= width:
                            assert (
                                stats["first"] == {"truncated": True, "exact": 1}
                                and stats["exact"] == 2
                            )
                        yield {
                            "case": case,
                            "n": n,
                            "mapped": mapped,
                            "width": width,
                            **stats,
                        }


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--replay", action="store_true")
    args = cli.parse_args()
    path = ROOT / "evidence/lookup.jsonl"
    if args.replay:
        old = read(path)
        for i, r in enumerate(sweep()):
            assert {**old[i], "us": r["us"]} == r
        assert i + 1 == len(old)
        print("verified", len(old))
    else:
        with path.open("x") as f:
            for i, r in enumerate(sweep(), 1):
                f.write(compact(r) + "\n")
                if i % 30 == 0:
                    f.flush()
                    print(i, flush=True)
            print("lookup", i)
