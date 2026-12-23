"""After prediction, grade with the same upstream implementation. Only export aggregates, digests and anonymous outcomes."""

import gzip
import hashlib
import json
import sys
from pathlib import Path

from prepare import HERE

# isort: split
from lab import W, digest, unique

from concepts import ARMS

OLD = HERE.parent / "relations/results"
MAIN = ("live", "after", *ARMS)


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def archive(dest, name, rows):
    data = "".join(
        json.dumps(x, sort_keys=True, separators=(",", ":")) + "\n" for x in rows
    )
    with (dest / f"{name}.jsonl.gz").open("xb") as f:
        f.write(gzip.compress(data.encode(), mtime=0))


def grade(dest):
    assert not (W / "port").exists()
    manifest = json.loads((W / "fresh-inputs.json").read_text())
    assert set(manifest) == set(MAIN)
    jobs = {a: unique(W / (a + ".jobs")) for a in MAIN}
    requests = set()
    for a in MAIN:
        assert len(jobs[a]) == 800 and sha(W / (a + ".jobs")) == manifest[a]
        for row in jobs[a].values():
            assert row["request"] == digest(row["prompt"])
            requests.add(row["request"])
    preds = unique(W / "fresh-pred.jsonl")
    assert set(preds) == requests
    assert all(r["key"] == r["request"] and not r.get("error") for r in preds.values())
    terminals = unique(W / "terminal-local.jsonl")
    choices = unique(W / "choices.jsonl")
    walks = unique(W / "walks-measured.jsonl")
    # Do not load any gold or old scores until all predictions have been verified.
    from audit import audited, score

    tests = audited()
    assert tests.keys() == choices.keys() == walks.keys() == terminals.keys()
    table = []
    for k, t in tests.items():
        row = choices[k]
        output = {}
        for a in (*MAIN, "terminal"):
            is_direct = a == "terminal" and terminals[k]["value"] is not None
            item = jobs[a if a != "terminal" else "focused"][k]
            ids = item["ids"]
            r = preds[item["request"]]
            pred = terminals[k]["value"] if is_direct else r["prediction"]
            if a == "terminal":
                assert ids == terminals[k]["ids"]
                assert is_direct == bool(row["selected"]["focused"])
            assert len(set(ids)) == len(ids) and 1 <= len(ids) <= 8
            output[a] = dict(
                request=None if is_direct else r["request"],
                response=digest(pred),
                context=digest(ids),
                count=len(ids),
                tokens=0 if is_direct else r["usage"]["total_tokens"],
                finish="direct" if is_direct else r["finish"],
                coverage=t["status"] != "missing_edge"
                and set(t["serials"]).issubset(ids),
                **score(pred, t),
            )
        table.append(
            dict(
                **row,
                group=t["dataset"],
                audit=t["status"],
                steps=len(t["serials"]),
                out=output,
            )
        )
    assert len(table) == 800
    archive(dest, "questions", table)
    archive(dest, "walks", walks.values())
    for a in (*MAIN, "terminal"):
        print(
            a,
            [
                sum(r["out"][a]["hit"] for r in table if part in r["group"])
                for part in ["_sh_", "_mh_"]
            ],
            *[sum(r["out"][a][f] for r in table) for f in ("hit", "strict", "tokens")],
        )
    return {
        "inputs": manifest,
        "unique": len(preds),
        "data": sha(W / "Conflict_Resolution.parquet"),
        "predictions": sha(W / "fresh-pred.jsonl"),
    }


def host(dest, compare="comparison.json", archive_name="host", control="control"):
    comparison = json.loads((W / compare).read_text())
    assert set(comparison) == {
        "base",
        "new",
        "gate",
        "incompatible",
        "changed",
        "added",
        "removed",
        "critical",
        "errors",
        "comparable",
        "variants",
        "product_changed",
        "binaries_changed",
        "groups",
        "costs",
    }
    runs = {}
    outcomes = {}
    for tag in [comparison["base"], comparison["new"]]:
        folder = W / "host/docs/experiments/benchmark/runs" / tag
        config = json.loads((folder / "protocol.json").read_text())
        for key in ("order", "questions"):
            config[key] = digest(config[key])
        metrics = json.loads((folder / "metrics.json").read_text())
        runs[tag] = dict(
            **config,
            finish=json.loads((folder / "finish.json").read_text()),
            suites=metrics["by_suite"],
            seal=sha(folder / "evidence.sha256"),
        )
        for key, r in metrics["by_case"].items():
            outcomes.setdefault(key, {})[tag] = {
                k: r[k]
                for k in [
                    "status",
                    "passed",
                    "errors",
                    "critical",
                    "reads",
                    "tools",
                    "tokens",
                    "calls",
                    "edits",
                    "pi_tokens",
                    "pi_calls",
                ]
            }
    archive(dest, archive_name, [dict(key=k, **v) for k, v in sorted(outcomes.items())])
    standard = json.loads((OLD / "selection.json").read_text())
    current = json.loads((W / control / "selection.json").read_text())
    assert len(standard) == 200 and standard == current
    return {"runs": runs, "comparison": comparison, "selection": digest(current)}


def main():
    dest = Path(sys.argv[1])
    dest.mkdir(exist_ok=True)
    result = {"qa": grade(dest), "host": host(dest)}
    with (dest / "protocol.json").open("x") as f:
        json.dump(result, f, sort_keys=True, indent=2)
        f.write("\n")


if __name__ == "__main__":
    main()
