"""Rebuild and grade two one-step controls offline, without running a model."""

import argparse
import hashlib
import json
from collections import Counter

from audit import metering
from common import compact, read, replay_turn
from control_trial import (
    DIRECT,
    FOLDER,
    LIMIT,
    MODES,
    OUTPUT,
    SCENES,
    fixture,
    jobs,
    prepare,
    present,
    reorder,
)
from front_grade import facts
from next_check import NEW, consistency, groupby, verify_log
from next_status import SAMPLES, TAGS

MAPPING = dict(zip(TAGS["copy"], TAGS["brief"]))


def checked(mode):
    plan = jobs(mode)
    rows = read(OUTPUT / (mode + ".jsonl"))
    assert len(rows) == len(plan)
    for n, (row, j) in enumerate(zip(rows, plan)):
        assert row["n"] == n and row["job"] == j and len(row["turns"]) == 1
        metering(row)
        turn = row["turns"][0]
        assert row["status"] == turn.get("error", "answer")
        yield (
            row,
            j,
            {
                "n": n,
                "first": turn["input"],
                "status": row["status"],
                "tokens": turn.get("usage", {}).get("total_tokens", 0),
            },
        )


def verify_direct(key, item):
    i, linked = key
    term, s, t, truth, path = facts(key, fixture)
    assert truth == ("依赖" if linked else "未见")
    objs, refs = dict(item["objects"]), dict(item["links"])
    assert item["selection"]["objects"][0][0] == objs[s]
    assert item["log"][0][1] == {"exact": term, "entity": "database"}
    assert item["log"][0][2]["objects"] == [[objs[t], "database", term]]
    assert item["log"][1][1] == {
        "from": objs[s],
        "to": objs[t],
        "reverse": DIRECT[i][2],
    }
    result = item["result"]
    assert result == item["log"][1][2]
    expected = "未查完" if i >= 4 else truth
    assert expected == MAPPING[result["decision"]]
    assert result["truncated"] == (expected == "未查完")
    if expected == "依赖":
        assert result["shown"] == [refs[path[0]], refs[path[-1]]]
        assert result["hops"] == len(path) == result["omitted"] + 2
    else:
        assert not result["shown"] and not result["omitted"] and result["hops"] is None
    return truth, expected


def field():
    inputs = prepare("field")
    expected = {}
    for key, item in inputs["direct"].items():
        i, b = key
        same = inputs["direct"][i, not b]["log"] == item["log"]
        assert same == (i >= 4)
        expected["direct", i, b] = verify_direct(key, item)
    for (i, b), item in inputs["result"].items():
        truth, _, proof = verify_log(dict(item, job={"group": i, "linked": b}), SAMPLES)
        expected["result", i, b] = (truth, proof)
    earlier = {
        r["turns"][0]["input"]: r["turns"][0].get("action")
        for r in read(FOLDER / "statuses.jsonl")
    }
    scored = []
    for r, j, base in checked("field"):
        msg, opts = present(j, inputs)
        turn = replay_turn(r, 0, msg, opts, LIMIT)
        truth, proof = expected[j["source"], j["group"], j["linked"]]
        source = inputs[j["source"]][j["group"], j["linked"]]["result"]
        sent = json.loads(
            msg[-1]["content"].split("项目到库查证结果：")[-1].split("\n")[0]
        )
        assert sent == (
            {**source, "truncated": proof == "未查完"}
            if j["truncated"]
            else {k: v for k, v in source.items() if k != "truncated"}
        )
        action = turn.get("action", {})
        choice = action.get("结论")
        claim = dict(zip(TAGS[j["format"]], TAGS["brief"])).get(choice)
        prior = None
        if j["source"] == "result" and j["truncated"] == j["tip"]:
            prior = earlier[turn["input"]] == action
        scored.append(
            {
                **base,
                **j,
                "truth": truth,
                "expected": proof,
                "selected": choice,
                "claim": claim,
                "success": set(action) == {"结论"} and claim == proof,
                "same_reply": prior,
            }
        )
    assert len(scored) == 1056
    return scored


def order():
    inputs = prepare("order")
    logs = {r["n"]: r for r in read(FOLDER / "multi.jsonl")}
    checked_scenes = []
    for n, k, _ in SCENES:
        row = logs[n]
        _truth, _, proof = verify_log({**row, "log": row["log"][: k + 2]})
        checked_scenes.append(proof)
    assert checked_scenes == ["未查完", "依赖", "未见", "未见", "依赖"]
    counts = Counter()
    scored = []
    for r, j, base in checked("order"):
        scene = j["scene"]
        n, k, _size = SCENES[scene]
        msg, opts, table = reorder(j, inputs)
        turn = replay_turn(r, 0, msg, opts, LIMIT)
        assert json.loads(msg[-1]["content"].rsplit("选择对应字母。", 1)[1]) == table
        assert (
            sorted(table)
            == opts["response_format"]["json_schema"]["schema"]["properties"]["选择"][
                "enum"
            ]
        )
        if j["letters"] == j["actions"] == 0:
            assert turn["input"] == logs[n]["turns"][k - 1]["input"]
        for pos, (code, label) in enumerate(table.items(), 1):
            counts[scene, label, code, pos] += 1
        expected = checked_scenes[scene]
        correct = NEW if expected == "未查完" else {"答" + expected}
        action = turn.get("action", {})
        code = action.get("选择")
        label = table.get(code)
        position = list(table).index(code) + 1 if code in table else None
        scored.append(
            {
                **base,
                **j,
                "selected": code,
                "position": position,
                "action": label,
                "expected": expected,
                "success": set(action) == {"选择"} and label in correct,
            }
        )
    assert len(scored) == 1062
    assert len(counts) == sum(s**3 for _, _, s in SCENES) and set(counts.values()) == {
        3
    }
    return scored


def summary(rows):
    by_input = groupby(rows, ("first",))
    stable = consistency(rows)
    result = {
        **stable,
        "sessions": len(rows),
        "correct": sum(r["success"] for r in rows),
        "all_correct": sum(all(r["success"] for r in g) for g in by_input.values()),
        "selected": dict(Counter(r["selected"] for r in rows)),
        "tokens": sum(r["tokens"] for r in rows),
    }
    if "scene" in rows[0]:
        result["positions"] = dict(Counter(str(r["position"]) for r in rows))
        result["actions"] = dict(Counter(r["action"] for r in rows))
    else:
        result["states"] = {
            k: {
                "n": len(g),
                "ok": sum(r["success"] for r in g),
                "claims": dict(Counter(v["claim"] for v in g)),
            }
            for (k,), g in groupby(rows, ("expected",)).items()
        }
    return result


def groups(items, keys):
    return [
        {**dict(zip(keys, key)), **summary(rows)}
        for key, rows in sorted(groupby(items, keys).items())
    ]


def paired_actions(rows):
    """Post hoc, using matched layouts and repetition indices only."""
    original = {r["n"]: r for r in read(FOLDER / "multi.jsonl")}
    left, right = original[17], original[65]
    assert left["log"][:6] == right["log"][:6]
    assert left["log"][6][1] == right["log"][6][1]
    assert left["log"][6][2] != right["log"][6][2]
    pairs = groupby(
        [r for r in rows if r["scene"] in (3, 4)], ("letters", "actions", "repeat")
    )
    assert len(pairs) == 243 and all(
        {g["scene"] for g in p} == {3, 4} and len(p) == 2 for p in pairs.values()
    )
    rotations = []
    for (scene,), sample in sorted(groupby(rows, ("scene",)).items()):
        size = SCENES[scene][2]
        for name, indices in (
            ("letters", ("actions", "repeat")),
            ("actions", ("letters", "repeat")),
            ("both", ("offset", "repeat")),
        ):
            buckets = groupby(
                [dict(r, offset=(r["letters"] - r["actions"]) % size) for r in sample],
                indices,
            )
            assert len(buckets) == size * 3 and all(
                len(g) == size for g in buckets.values()
            )
            rotations.append(
                {
                    "scene": scene,
                    "rotate": name,
                    "count": len(buckets),
                    **{
                        "fixed_" + field: sum(
                            len({r[field] for r in g}) == 1 for g in buckets.values()
                        )
                        for field in ("action", "position", "selected")
                    },
                }
            )
    return {
        "pairs": len(pairs),
        "same": sum(a["action"] == b["action"] for a, b in pairs.values()),
        "both": sum(a["success"] and b["success"] for a, b in pairs.values()),
        "rotations": rotations,
    }


def report():
    data = {"field": field(), "order": order()}
    data["status_groups"] = groups(
        data["field"], ("source", "format", "truncated", "tip")
    )
    data["menu_groups"] = groups(data["order"], ("scene",))
    data["paired_actions"] = paired_actions(data["order"])
    data["usage"] = {}
    for mode in MODES:
        rows = read(OUTPUT / (mode + ".jsonl"))
        turns = [r["turns"][0] for r in rows]
        bills = [t["usage"] for t in turns if "usage" in t]
        data["usage"][mode] = {
            "sessions": len(rows),
            "requests": len(turns),
            "metered": len(bills),
            "ms": sum(t["ms"] for t in turns),
            "status": dict(Counter(r["status"] for r in rows)),
            **{
                k: sum(b[k] for b in bills)
                for k in ("prompt_tokens", "completion_tokens", "total_tokens")
            },
        }
        assert data["usage"][mode]["total_tokens"] == sum(
            r["tokens"] for r in data[mode]
        )
    return data


def checksums():
    return "".join(
        hashlib.sha256((OUTPUT / (m + ".jsonl")).read_bytes()).hexdigest()
        + "  "
        + m
        + ".jsonl\n"
        for m in MODES
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--seal", action="store_true")
    args = cli.parse_args()
    if not __debug__:
        raise SystemExit("Run with assertions enabled.")
    seal = OUTPUT / "evidence.sha256"
    metrics = OUTPUT / "metrics.json"
    manifest = checksums()
    if not args.seal:
        assert manifest == seal.read_text()
    result = report()
    output = json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
    if args.seal:
        with seal.open("x") as f:
            f.write(manifest)
        with metrics.open("x") as f:
            f.write(output)
    else:
        assert output == metrics.read_text()
    for k in ("status_groups", "menu_groups", "usage"):
        print(compact(result[k]))
