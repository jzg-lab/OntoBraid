"""Offline score checks for the held-out reading and frozen-answer pointer experiments."""

import hashlib
import json
import math
from pathlib import Path

from articles import FIELDS, GROUPS, config
from report import compare, require, table, total

ROOT = Path(__file__).resolve().parent / "results"
READ = ("lexical", "connected", "excerpts", "leading", "promoted")
POINTERS = ("prior", "after", "more", "mixed", "answer", "context")


def checks(rows, methods, meta, held):
    truth = (
        "76d3bb3048a7cc73c1958107c0c5872a00d7e7d00c105b81e92f6769e7822e68"
        if held
        else "c20b638ca82b21d04fe12e14ff417ad05153d4d215a65de54497fca4e972f7c6"
    )
    require(
        meta["shard"] == truth
        and meta["upstream"] == "3635853403a8735609ee997664e1528f4480762a"
        and meta["scorer"]
        == "d35fc91a6db21d791dbdda11daf3856e9359f5701d54e3eefba20d88fecc02c0",
        "reader sources",
    )
    require(
        len(rows) == len({r["question"] for r in rows}) == (1200 if held else 7405),
        "trial size",
    )
    require({r["group"] for r in rows} == set(GROUPS[1:]), "reader groups")
    require(
        set(meta["metrics"]) == set(methods)
        and all(set(r["out"]) == set(methods) for r in rows),
        "reader conditions",
    )
    for m in methods:
        scores = [r["out"][m] for r in rows]
        for item in scores:
            require(all(0 <= item[k] <= 1 for k in FIELDS), "reader metric range")
            require(
                all(item[k] in (0, 1) for k in ("em", "sp_em", "joint_em"))
                and item["joint_em"] == item["em"] * item["sp_em"],
                "joint hit",
            )
            require(
                item["joint_f1"] <= min(item["f1"], item["sp_f1"]) + 1e-12,
                "joint score",
            )
            require(not item["sp_em"] or item["coverage"], "missing sources")
        for metric in FIELDS:
            require(
                math.isclose(
                    total(scores, metric) / len(rows),
                    meta["metrics"][m]["selected"][metric],
                    rel_tol=0,
                    abs_tol=1e-12,
                ),
                m + " " + metric + " reader score",
            )


def reading(root):
    frozen = config("read-inputs.json")
    meta = json.loads((root / "reading.json").read_text())
    require(
        meta["inputs"] == frozen
        and frozen["pair-weights.json"]
        == config("pairing-inputs.json")["pair-weights.json"]
        and frozen["source-selector.json"]
        == config("support-inputs.json")["source-selector.json"],
        "reader weights",
    )
    records = table(root, "reading")
    prior = set(table(root, "passages"))
    require(not prior.intersection(records), "training sample overlap")
    rows = list(records.values())
    checks(rows, READ, meta, True)
    selection = hashlib.sha256(
        json.dumps(sorted(r["question"] for r in rows), separators=(",", ":")).encode()
    ).hexdigest()
    require(selection == frozen["selection"], "held-out selection")
    calls = {}
    for r in rows:
        out = r["out"]
        src = out["connected"]
        for name, item in out.items():
            require(
                item["finish"] in ("stop", "length")
                and 2 <= item["count"] <= 6
                and item["tokens"] > 0
                and item["chars"] > 0,
                "reader reply",
            )
            shared = tuple(
                item[k] for k in ("response", "em", "f1", "tokens", "finish", "chars")
            )
            require(
                calls.setdefault(item["request"], shared) == shared,
                "reader answer reuse",
            )
            if name != "lexical":
                require(
                    item["coverage"] == src["coverage"]
                    and item["count"] == src["count"],
                    "different reading materials",
                )
                if name != "leading":
                    require(
                        all(item[k] == src[k] for k in ("support", "sp_em", "sp_f1")),
                        "changed excerpt pointers",
                    )
                require(item["chars"] <= src["chars"], "unexpected text added")
        require(src["chars"] == out["promoted"]["chars"], "promotion changed size")
    require(len(calls) == frozen["unique"] == 3527, "reading requests")
    return rows


def pointers(root, data, held):
    split = "held" if held else "dev"
    meta = json.loads((root / (split + "-pointers.json")).read_text())
    require(meta["source"] == config("pointers-inputs.json")[split], "source plan")
    results = table(root, split + "-pointers")
    require(
        len(results) == len(data) and set(results) == {r["key"] for r in data},
        "pointer coverage",
    )
    matches = (
        (("more", "connected"),)
        if held
        else (("more", "more"), ("prior", "prior"), ("after", "connected"))
    )
    merged = []
    for row in data:
        item = results[row["key"]]
        src = row["out"]["connected"]
        require(
            item["question"] == row["question"]
            and item["response"] == src["response"]
            and item["request"] == src["request"],
            "answer changed",
        )
        out = item["out"]
        for k, original in matches:
            require(
                all(
                    row["out"][original][field] == value
                    for field, value in out[k].items()
                ),
                "old pointers changed",
            )
        for k, record in out.items():
            cap = 6 if k == "more" else 4 if k == "context" else 2
            require(
                set(record)
                == {"count", "support", "sp_f1", "sp_em", "joint_em", "joint_f1"}
                and 2 <= record["count"] <= cap,
                "invalid pointer",
            )
            record.update({field: src[field] for field in ("em", "f1", "coverage")})
        merged.append(
            {
                "key": row["key"],
                "question": row["question"],
                "group": row["group"],
                "out": out,
            }
        )
    checks(merged, POINTERS, meta, held)
    return merged


def sections(rows, methods):
    answer = methods == READ
    results = {}
    for group in GROUPS:
        sample = [r for r in rows if group == "all" or r["group"] == group]
        scores = {}
        for m in methods:
            pred = [r["out"][m] for r in sample]
            if answer:
                base = "lexical" if m == "connected" else "connected"
                field = "em"
            else:
                base = "after"
                field = "joint_em"
            movement = [r["out"][m][field] - r["out"][base][field] for r in sample]
            scores[m] = {
                "n": len(sample),
                "gain": movement.count(1),
                "loss": movement.count(-1),
                **{
                    k: int(total(pred, k))
                    for k in ("em", "coverage", "count", "sp_em", "joint_em")
                },
                **{
                    k: total(pred, k) / len(sample) * 100
                    for k in ("f1", "sp_f1", "joint_f1")
                },
            }
            if answer:
                scores[m].update(
                    {
                        "tokens": total(pred, "tokens"),
                        "truncated": sum(x["finish"] == "length" for x in pred),
                    }
                )
        results[group] = scores
    return results


def verified(root, full):
    batch = reading(root)
    return {
        "reading": batch,
        "dev": pointers(root, full, False),
        "held": pointers(root, batch, True),
    }


def show(trials):
    for name, rows in trials.items():
        methods = READ if name == "reading" else POINTERS
        for group, data in sections(rows, methods).items():
            print(
                name,
                group,
                "method n coverage EM F1 support sentences spEM spF1 jointEM jointF1 gain loss tokens truncated",
            )
            for k, r in data.items():
                print(
                    k,
                    *(
                        r.get(f, "-")
                        for f in (
                            "n",
                            "coverage",
                            "em",
                            "f1",
                            "count",
                            "sp_em",
                            "sp_f1",
                            "joint_em",
                            "joint_f1",
                            "gain",
                            "loss",
                            "tokens",
                            "truncated",
                        )
                    ),
                )
        pairs = (
            [
                ("lexical", "connected", "em"),
                ("connected", "excerpts", "em"),
                ("leading", "excerpts", "em"),
                ("connected", "promoted", "em"),
            ]
            if name == "reading"
            else [("after", "answer", "joint_f1"), ("after", "context", "joint_f1")]
        )
        for a, b, metric in pairs:
            print(name, a, b, metric, compare(rows, a, b, metric))


if __name__ == "__main__":
    import articles

    show(verified(ROOT, articles.verify_all(ROOT)))
