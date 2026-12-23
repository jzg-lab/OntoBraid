"""Portable recomputation of full HotpotQA metrics and paired losses. No raw text."""

from collections import Counter
import json
import math
from pathlib import Path

from report import compare, require, table, total

HERE = Path(__file__).resolve().parent
BASE = ("independent", "linked", "route", "pair")
RANK = ("lexical", "connected")
CITE = ("prior", "one", "more")
GROUPS = ("all", "bridge", "comparison")
FIELDS = ("em", "f1", "sp_em", "sp_f1", "joint_em", "joint_f1")


def config(name):
    return json.loads((HERE / name).read_text())


def verify_trial(root, name, methods, expected=None):
    info = json.loads((root / (name + ".json")).read_text())
    require(
        info["upstream"] == "3635853403a8735609ee997664e1528f4480762a"
        and info["scorer"]
        == "d35fc91a6db21d791dbdda11daf3856e9359f5701d54e3eefba20d88fecc02c0"
        and info["shard"]
        == "c20b638ca82b21d04fe12e14ff417ad05153d4d215a65de54497fca4e972f7c6",
        "scoring configuration",
    )
    require(info["metrics"].keys() == set(methods), "trial metrics")
    results = table(root, name)
    require(set(results) == {str(i) for i in range(7405)}, "dev coverage")
    require(len({x["question"] for x in results.values()}) == 7405, "dev questions")
    require(set(r["group"] for r in results.values()) == set(GROUPS[1:]), "dev groups")
    distinct = {}
    scores = {name: Counter() for name in methods}
    first = {name: Counter() for name in methods}
    for key, r in results.items():
        require(set(r["out"]) == set(methods), "dev methods")
        if expected is not None:
            require(
                all(r[k] == expected[key][k] for k in ("question", "group")),
                key + " paired question",
            )
        for arm, item in r["out"].items():
            if name == "support-first":
                source = expected[key]["out"]["connected"]
                require(
                    all(item[k] == source[k] for k in ("request", "response")),
                    key + " response changed",
                )
                require(
                    2 <= item["count"] <= (6 if arm == "more" else 2), "citation count"
                )
                item.update(
                    {
                        k: source[k]
                        for k in ("tokens", "em", "f1", "coverage", "finish", "first")
                    }
                )
            require(
                item["tokens"] > 0 and item["finish"] in ("stop", "length"),
                key + " answer",
            )
            fingerprint = tuple(
                item[k] for k in ("response", "tokens", "finish", "em", "f1")
            )
            require(
                distinct.setdefault(item["request"], fingerprint) == fingerprint,
                key + " response",
            )
            for strategy, acc in (
                (item, scores[arm]),
                ({**item, **item["first"]}, first[arm]),
            ):
                require(all(0 <= strategy[k] <= 1 for k in FIELDS), key + " range")
                require(
                    all(strategy[k] in (0, 1) for k in ("em", "sp_em", "joint_em")),
                    key + " exact",
                )
                require(
                    strategy["joint_em"] == item["em"] * strategy["sp_em"],
                    key + " joint exact",
                )
                require(
                    strategy["joint_f1"] <= min(item["f1"], strategy["sp_f1"]) + 1e-12,
                    key + " joint F1",
                )
                require(
                    not strategy["sp_em"] or item["coverage"],
                    key + " support outside selection",
                )
                acc.update({k: strategy[k] for k in FIELDS})
    for arm in methods:
        for n, totals in (("selected", scores[arm]), ("first", first[arm])):
            official = info["metrics"][arm][n]
            for k, value in totals.items():
                require(
                    math.isclose(
                        official[k], value / len(results), rel_tol=0.0, abs_tol=1e-12
                    ),
                    arm + " " + k + " upstream",
                )
    return results, info, distinct


def verify_development(root):
    data, meta, seen = verify_trial(root, "validation", BASE)
    require(
        len(seen) == meta["unique"] == 9348
        and meta["source"] == config("validation-inputs.json"),
        "dev inputs",
    )
    return data, seen


def verify_all(root):
    data, seen = verify_development(root)
    ranked, meta, distinct = verify_trial(root, "pairs", RANK, data)
    require(
        len(distinct) == meta["unique"] == 9939
        and len(set(distinct) - set(seen)) == meta["novel"] == 3176,
        "extra inputs",
    )
    require(
        all(seen[k] == distinct[k] for k in seen.keys() & distinct.keys()),
        "inconsistent reuse",
    )
    frozen = config("pairing-inputs.json")
    require(
        meta["training"] == 16000
        and meta["order"] == frozen["train-order"]
        and meta["plans"] == frozen["pair-plan.jsonl"]
        and meta["source"] == frozen["extra.jobs"],
        "pair protocol",
    )
    require(
        meta["training_shard"]
        == "76d3bb3048a7cc73c1958107c0c5872a00d7e7d00c105b81e92f6769e7822e68",
        "training input",
    )
    citations, ss, _ = verify_trial(root, "support-first", CITE, ranked)
    require(
        ss["inputs"] == config("support-inputs.json")
        and ss["order"] == meta["order"]
        and ss["training"] == meta["training"],
        "sentence protocol",
    )
    merged = []
    for k, r in data.items():
        out = {**r["out"], **ranked[k]["out"], **citations[k]["out"]}
        require(isinstance(ranked[k]["rewired"], bool), "degree control")
        for arm in ("pair", "route"):
            require(out[arm] in (out["independent"], out["linked"]), k + " split")
        require(out["one"]["count"] <= out["more"]["count"], "evidence counts")
        merged.append({**r, "out": out, "rewired": ranked[k]["rewired"]})
    return merged


def summary(data, arms):
    output = {}
    for arm in arms:
        scores = [r["out"][arm] for r in data]
        n = len(data)
        output[arm] = {
            **{
                k: int(total(scores, k))
                for k in ("coverage", "em", "sp_em", "joint_em", "tokens", "count")
            },
            **{
                k: round(100 * total(scores, k) / n, 3)
                for k in ("f1", "sp_f1", "joint_f1")
            },
            "truncated": sum(x["finish"] == "length" for x in scores),
            "unsupported": sum(x["em"] and not x["coverage"] for x in scores),
            "initial_f1": round(
                100 * sum(x["first"]["joint_f1"] for x in scores) / n, 3
            ),
            "initial_sp_em": int(sum(x["first"]["sp_em"] for x in scores)),
            "initial_sp_f1": round(
                100 * sum(x["first"]["sp_f1"] for x in scores) / n, 3
            ),
            "initial_em": int(sum(x["first"]["joint_em"] for x in scores)),
        }
        if arm != "independent":
            baseline = "connected" if arm in CITE else "independent"
            field = "joint_em" if arm in CITE else "em"
            diffs = [r["out"][arm][field] - r["out"][baseline][field] for r in data]
            output[arm]["better"] = diffs.count(1)
            output[arm]["worse"] = diffs.count(-1)
    return output


def sections(data, arms=BASE + RANK + CITE):
    groups = {}
    for name in GROUPS:
        values = data if name == "all" else [r for r in data if r["group"] == name]
        groups[name] = {
            "n": len(values),
            "rewired": sum(r.get("rewired", 0) for r in values),
            "methods": summary(values, arms),
        }
    return groups


def show(data, arms=BASE + RANK + CITE):
    for group, r in sections(data, arms).items():
        print("HotpotQA", group, r["n"], "rewired", r["rewired"])
        print(
            "method coverage EM F1 spEM spF1 jointEM jointF1 gains losses unsupported tokens truncated firstJointEM firstJointF1"
        )
        for arm, v in r["methods"].items():
            print(
                arm,
                *(
                    v.get(k, "-")
                    for k in (
                        "coverage",
                        "em",
                        "f1",
                        "sp_em",
                        "sp_f1",
                        "joint_em",
                        "joint_f1",
                        "better",
                        "worse",
                        "unsupported",
                        "tokens",
                        "truncated",
                        "initial_em",
                        "initial_f1",
                    )
                ),
            )
    for a, b, metric in [
        ("independent", "linked", "em"),
        ("lexical", "connected", "em"),
        ("linked", "connected", "em"),
        ("lexical", "connected", "joint_f1"),
        ("connected", "one", "joint_f1"),
        ("connected", "more", "joint_f1"),
    ]:
        if b in arms:
            print(a, b, metric, compare(data, a, b, metric))


if __name__ == "__main__":
    show(verify_all(HERE / "results"))
