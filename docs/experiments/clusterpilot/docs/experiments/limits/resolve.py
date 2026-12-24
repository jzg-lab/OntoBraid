"""Exact class-aware lookups using the kernel, the host or a wider host page."""

import argparse

from common import ROOT, compact, digest, read
from front_grade import facts
from front_trial import CASES, FILTERED, call, session
from graph import opened
from lookup import collect, inventory
from pair_sweep import stable


def checks():
    for case in CASES:
        term, _, dst, truth, _ = facts(case)
        for method in FILTERED:
            with session(case) as (r, _, _):
                before = r.scans
                answer, reads = call(r, method, ["search", {"term": term}])
                assert not answer["truncated"]
                evidence = answer["objects"]
                ids = [r.resolve(r.objects, row[0]) for row in evidence]
                assert len(ids) == (
                    2 if truth == "同名" else 0 if truth == "无完整命中" else 1
                )
                if dst is not None:
                    assert ids == [dst]
                assert len(reads) == r.calls - 1 <= 8
                yield {
                    "series": "front",
                    "case": case,
                    "method": method,
                    "scans": r.scans - before,
                    "pages": len(reads),
                    "hits": sum(len(v["objects"]) for _, v in reads),
                    "matched": ids,
                    "remaining": r.max_calls - r.calls,
                }
    for case in ("unique", "multiple", "hidden", "none", "sparse", "types", "many"):
        for n in (1, 2, 8, 127, 128, 129, 4096, 65536):
            g, expected = inventory(case, n)
            if case in ("types", "many"):
                for pos, (key, _, title) in enumerate(g["nodes"][1:], 1):
                    if pos % 17 == 0 or pos == n:
                        g["nodes"][pos] = [
                            key,
                            "service" if case == "types" else "device",
                            "S21",
                        ]
                        expected[pos] = [key, "S21"]
            allowed = {k for k, kind, _ in g["nodes"] if kind == "device"}
            exact = [
                [k, name]
                for k, name in expected
                if name.lower() == "s21" and k in allowed
            ]
            for mapped in (False, True):
                with opened({**g, "mapped": mapped}) as k:
                    for method, w in (
                        ("search", 2),
                        ("wide", 128),
                        ("resolve", 2),
                        ("resolve", 128),
                    ):
                        if n == 65536 and case != "sparse" and method == "search":
                            continue
                        rows, stats = collect(k, w, method == "resolve")
                        assert rows == (exact if method == "resolve" else expected)
                        filtered = [
                            [key, txt]
                            for key, txt in rows
                            if key in allowed and txt.lower() == "s21"
                        ]
                        assert filtered == exact
                        yield {
                            "series": "kernel",
                            "case": case,
                            "method": method,
                            "width": w,
                            "mapped": mapped,
                            "n": n,
                            "matched": len(exact),
                            "result": digest(exact),
                            "fits": stats["pages"] <= 8,
                            **stats,
                        }


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--replay", action="store_true")
    args = cli.parse_args()
    path = ROOT / "evidence/resolve.jsonl"
    if args.replay:
        old = read(path)
        for i, q in enumerate(checks()):
            assert stable(old[i]) == stable(q)
        assert i + 1 == len(old)
        print("verified", len(old))
    else:
        with path.open("x") as out:
            for i, q in enumerate(checks(), 1):
                out.write(compact(q) + "\n")
        print("measured", i)
