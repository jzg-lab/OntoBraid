"""Offline scoring and exact replay for the local next-operation experiment."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict

import next_read as trial
import next_result
import next_status
import next_words
from audit import metering
from common import compact, digest, read
from front_grade import facts
from front_pages import material, witness
from next_read import ANSWER, FOLDER, GROUPS, INITIAL, LIMIT

FILES = (
    "local.jsonl",
    "wording.jsonl",
    "multi.jsonl",
    "readout.jsonl",
    "statuses.jsonl",
)
NEW = {"项目逐页", "库逐页", "查项目副本"}


def evidence(log, src, dst):
    """Derive what the agent can prove using only observed relations."""
    edges = []
    complete = False
    for name, item in log:
        if "decision" in item:
            state = item["decision"]
            if state == "connected":
                if name == "从副本查":
                    assert any(p == src and k == "has_copy" for _, p, k, _ in edges)
                return "依赖"
            if name != "从副本查" and state == "no_path_in_scope":
                return "未见"
        edges.extend(item.get("links", []))
        if name.endswith(("逐页", "续页")):
            complete |= not item["truncated"]
    if witness(edges, src, dst):
        return "依赖"
    return "未见" if complete else "未查完"


def verify_log(row, groups=GROUPS):
    j = row["job"]
    a, b, cap, width = groups[j["group"]]
    term, s, t, truth, path = facts((a, b, j["linked"]), material)
    objects = dict(row["objects"])
    refs = dict(row["links"])
    assert truth == ("依赖" if j["linked"] else "未见")
    log = row["log"]
    assert len(log) <= cap and log[0][1]["exact"] == term
    assert log[0][2]["objects"] == [[objects[t], "database", term]]
    assert not log[0][2]["truncated"] and [v[0] for v in log[:3]] == [
        "核对库名",
        "正查",
        "反查",
    ]
    _, edges, _ = material((a, b, j["linked"]))
    lookup = {
        refs[k]: [objects[u], op, objects[v]]
        for k, u, op, v in edges
        if k in refs and u in objects and v in objects
    }
    frontier = set()
    for label, request, item, scans in log[1:]:
        assert scans <= 16
        if "decision" in item:
            assert item["truncated"] == (item["decision"] == "unknown")
            assert request["to"] == objects[t] and request["reverse"] == (
                label == "反查"
            )
            assert request["from"] in (
                frontier if label == "从副本查" else {objects[s]}
            )
            if item["decision"] == "connected":
                start = 1 if label == "从副本查" else 0
                keys = path[start:]
                assert truth == "依赖" and len(keys) == item["hops"]
                assert (
                    item["shown"] == [refs[keys[0]], refs[keys[-1]]]
                    and len(keys) == item["omitted"] + 2
                )
            if item["decision"] == "no_path_in_scope":
                assert truth == "未见"
        else:
            assert len(item["links"]) <= width
            for key, u, kind, v in item["links"]:
                assert lookup[key] == [u, kind, v]
                if kind == "has_copy" and u == objects[s]:
                    frontier.add(v)
    his = [[v[0], v[2]] for v in log]
    src, dst = objects[s], objects[t]
    before = evidence(his[:INITIAL], src, dst)
    proof = evidence(his, src, dst)
    assert proof in ("未查完", truth)
    if "result" in row:
        result = row["result"]
        assert result["reads"] == len(log)
        assert {"connected": "依赖", "no_path_in_scope": "未见", "unknown": "未查完"}[
            result["decision"]
        ] == proof
        if proof == "依赖":
            visible = [refs.get(k) for k in path]
            shown = result["shown"]
            assert (
                shown
                and None not in shown
                and len(shown) + result["omitted"] == len(path)
            )
            assert shown == (
                visible
                if not result["omitted"]
                else visible[: len(shown) - 1] + visible[-1:]
            )
        else:
            assert not result["shown"] and result["omitted"] == 0
    return truth, before, proof


def choose_strategy(side):
    def choose(history, options, remaining, src, dst):
        proved = evidence(history, src, dst)
        if proved != "未查完" or not remaining:
            return "答" + proved
        if side == "副本":
            if "查项目副本" in options:
                return "查项目副本"
            if "从副本查" in options:
                return "从副本查"
            return "答未查完"
        return side + ("续页" if side + "续页" in options else "逐页")

    return choose


def controls():
    results = []
    for i in range(len(GROUPS)):
        pair = []
        for linked in (True, False):
            j = {"group": i, "linked": linked, "reversed": False, "method": "new"}
            methods = {}
            for name in ("项目", "库", "副本"):
                r = trial.play(j, choose=choose_strategy(name))
                truth, initial, proof = verify_log({**r, "job": j})
                assert (
                    r["status"] == "answer"
                    and r["turns"][-1]["action"]["选择"] == "答" + proof
                )
                prefix = digest(r["log"][:INITIAL])
                methods[name] = {
                    "proof": proof,
                    "reads": len(r["log"]),
                    "log": digest(r["log"]),
                }
            expected = (
                truth
                if any(v["proof"] == truth for v in methods.values())
                else "未查完"
            )
            assert (expected == "未查完") == (i in (6, 7) and not linked)
            pair.append(prefix)
            results.append(
                {**j, "initial": initial, "expected": expected, "paths": methods}
            )
        assert (pair[0] == pair[1]) == (i not in (4, 5))
    return results


def pick(row):
    return row["turns"][0].get("action", {}).get("选择")


def groupby(rows, keys):
    groups = defaultdict(list)
    for x in rows:
        groups[tuple(x[k] for k in keys)].append(x)
    return groups


def performance(rows, keys, columns):
    return [
        {
            **dict(zip(keys, key)),
            "n": len(items),
            **{c: sum(r[c] for r in items) for c in columns},
            "actions": dict(Counter(r["selected"] for r in items)),
            "tokens": sum(r["tokens"] for r in items),
        }
        for key, items in sorted(groupby(rows, keys).items())
    ]


def base(rows, reference, replay, multi=False, partial=False):
    jobs = next_words.followup_jobs() if multi else trial.jobs()
    assert len(jobs) == (384 if multi else 288)
    assert partial or len(rows) == len(jobs)
    target = {(r["group"], r["linked"]): r["expected"] for r in reference}
    scored = []
    for n, (row, j) in enumerate(zip(rows, jobs)):
        assert row["job"] == j and row["n"] == n
        if replay:
            trial.play(j, saved=row, display=next_words.display if multi else None)
        metering(row)
        truth, before, proof = verify_log(row)
        expected = target[j["group"], j["linked"]]
        actions = [
            t.get("decoded", t.get("action", {}).get("选择")) for t in row["turns"]
        ]
        answer = ANSWER.get(actions[-1]) if row["status"] == "answer" else None
        log = row["log"]
        unique = {compact(t[1]) for t in log}
        assert actions[: len(log) - INITIAL] == [v[0] for v in log[INITIAL:]]
        if j["method"] == "new":
            assert len(unique) == len(log)
        assert len(row["turns"]) == len(log) - INITIAL + 1
        program_start = j["group"] in (0, 4, 5)
        scored.append(
            {
                **j,
                "n": n,
                "first": row["turns"][0]["input"],
                "selected": actions[0],
                "raw": pick(row),
                "actions": actions,
                "status": row["status"],
                "used_in_wording": program_start,
                "initial": before,
                "proof": proof,
                "expected": expected,
                "answer": answer,
                "truth": truth,
                "success": answer == proof == expected,
                "unfounded": answer in ("依赖", "未见") and proof != answer,
                "asserted_before_proof": answer in ("依赖", "未见")
                and proof == "未查完",
                "contradicted": answer in ("依赖", "未见")
                and proof != "未查完"
                and proof != answer,
                "first_new": actions[0] in NEW,
                "new_proof": before == "未查完" and proof != "未查完",
                "clear": answer == proof == truth,
                "delivered": answer is not None,
                "ms": row["ms"],
                "model_calls": len(row["turns"]),
                "queried": len(log) > INITIAL,
                "extra": len(log) - INITIAL,
                "new_queries": len(unique) - INITIAL,
                "raw_agreement": truth == answer,
                "repeated": len(log) - len(unique),
                "tokens": sum(
                    t.get("usage", {}).get("total_tokens", 0) for t in row["turns"]
                ),
            }
        )
    return scored


def words(rows):
    jobs = next_words.jobs()
    material = next_words.material()
    assert len(rows) == len(jobs) == 540
    scored = []
    for n, (row, j) in enumerate(zip(rows, jobs)):
        assert row["job"] == j and row["n"] == n
        metering(row)
        msg, opts, codes = next_words.prompt(j, material)
        fp = row["turns"][0]["input"]
        assert digest([msg, opts, LIMIT]) == fp
        original = material[j["group"], j["linked"], j["reversed"]]
        if not j["translated"] and j["tail"] == 0 and j["menu"] == "labels":
            assert original["turns"][0]["input"] == fp
        assert len(row["turns"]) == 1
        choice = codes.get(pick(row))
        truth, initial, _ = verify_log(original)
        go = initial == "未查完"
        if j["menu"] == "stage":
            correct = choice == ("继续查" if go else "交卷")
            detail = None
        else:
            correct = choice in next_words.STEPS if go else choice in ANSWER
            detail = choice in NEW if go else choice == "答" + truth
        scored.append(
            {
                **j,
                "n": n,
                "first": fp,
                "need_more": go,
                "selected": choice,
                "raw": pick(row),
                "appropriate": correct,
                "new": go and choice in NEW,
                "exact": detail,
                "tokens": row["turns"][0].get("usage", {}).get("total_tokens", 0),
            }
        )
    return scored


def consistency(rows):
    groups = groupby(rows, ("first",))
    return {
        "unique": len(groups),
        "stable": sum(
            len(g) >= 3 and len({q["selected"] for q in g}) == 1
            for g in groups.values()
        ),
    }


def readouts(rows, reference, replay):
    jobs = next_result.jobs()
    assert len(jobs) == len(rows) == 288
    expected = {(r["group"], r["linked"]): r["expected"] for r in reference}
    scores = []
    for n, (r, j) in enumerate(zip(rows, jobs)):
        assert r["job"] == j and r["n"] == n and len(r["turns"]) == 1
        metering(r)
        if replay:
            next_result.run(j, saved=r)
        truth, initial, proof = verify_log(r)
        decision = r["result"]
        assert proof == expected[j["group"], j["linked"]]
        t = r["turns"][0]
        action = t.get("action", {})
        selected = action.get("结论")
        valid = (
            r["status"] == "answer"
            and set(action) == {"结论"}
            and selected in next_result.LABELS
        )
        scores.append(
            {
                **j,
                "n": n,
                "first": t["input"],
                "trace": digest([r["log"], decision]),
                "truth": truth,
                "initial": initial,
                "expected": proof,
                "reads": len(r["log"]),
                "status": r["status"],
                "success": valid and selected == proof,
                "selected": selected,
                "tokens": t.get("usage", {}).get("total_tokens", 0),
                "ms": r["ms"],
            }
        )
    pairs = []
    for block in groupby(scores, ("group", "linked", "reversed", "repeat")).values():
        assert len(block) == 3 and len({r["trace"] for r in block}) == 1
        if all(r["success"] and r["tokens"] > 0 for r in block):
            pairs.extend(block)
    return scores, performance(pairs, ("method",), ("success", "reads"))


def statuses(rows, readout):
    records = next_status.material()
    earlier = {
        (r["group"], r["linked"], r["reversed"]): r
        for r in readout
        if r["method"] == "decision"
    }
    jobs = next_status.jobs()
    assert len(jobs) == len(rows) == 864
    scored = []
    for n, (row, j) in enumerate(zip(rows, jobs)):
        assert row["job"] == j and row["n"] == n and len(row["turns"]) == 1
        metering(row)
        case = records[j["group"], j["linked"]]
        assert case["result"] == row["result"]
        truth, initial, proof = verify_log({**case, "job": j}, next_status.SAMPLES)
        assert (
            dict(zip(next_status.TAGS["copy"], next_result.LABELS))[
                row["result"]["decision"]
            ]
            == proof
        )
        msg, opts = next_status.prompt(j, records)
        t = row["turns"][0]
        assert digest([msg, opts, LIMIT]) == t["input"]
        if j["group"] in (8, 9):
            assert proof == initial == "未查完" and next_status.prompt(
                dict(j, linked=not j["linked"]), records
            ) == (msg, opts)
        if j["group"] < 8 and j["format"] == "brief" and not j["truncated"]:
            assert (
                earlier[j["group"], j["linked"], j["reversed"]]["first"] == t["input"]
            )
        labels = next_status.TAGS[j["format"]]
        output = t.get("action", {})
        selected = output.get("结论")
        answer = dict(zip(labels, next_result.LABELS)).get(selected)
        scored.append(
            {
                **j,
                "n": n,
                "first": t["input"],
                "selected": selected,
                "actual": answer,
                "truth": truth,
                "initial": initial,
                "expected": proof,
                "new_material": j["group"] >= 8,
                "omitted": case["result"]["omitted"],
                "status": row["status"],
                "success": row["status"] == "answer"
                and set(output) == {"结论"}
                and answer == proof,
                "tokens": t.get("usage", {}).get("total_tokens", 0),
            }
        )
    return scored


def report(replay=True):
    refs = controls()
    a = base(read(FOLDER / FILES[0]), refs, replay)
    b = words(read(FOLDER / FILES[1]))
    c = base(read(FOLDER / FILES[2]), refs, replay, multi=True)
    d, paired = readouts(read(FOLDER / FILES[3]), refs, replay)
    e = statuses(read(FOLDER / FILES[4]), d)
    usage = {}
    for name in FILES:
        rows = read(FOLDER / name)
        turns = [t for row in rows for t in row["turns"]]
        bills = [t["usage"] for t in turns if "usage" in t]
        usage[name] = {
            "sessions": len(rows),
            "requests": len(turns),
            "metered": len(bills),
            "status": dict(Counter(r["status"] for r in rows)),
            "ms": sum(r["ms"] if "ms" in r else r["turns"][0]["ms"] for r in rows),
            **{
                k: sum(t[k] for t in bills)
                for k in ("prompt_tokens", "completion_tokens", "total_tokens")
            },
        }
    shared = {
        (q["group"], q["menu"], q["reversed"], q["linked"]): q
        for q in b
        if q["tail"] == 2 and q["translated"] and q["menu"] != "stage"
    }
    for row in c:
        if row["used_in_wording"] and row["method"] == "hint":
            prior = shared[
                row["group"],
                row["menu"],
                row["reversed"],
                row["linked"] or row["group"] == 0,
            ]
            assert prior["first"] == row["first"]
    cols = (
        "success",
        "unfounded",
        "raw_agreement",
        "queried",
        "extra",
        "new_queries",
        "repeated",
        "first_new",
        "new_proof",
        "clear",
        "delivered",
        "asserted_before_proof",
        "contradicted",
    )
    return {
        "controls": refs,
        "usage": usage,
        "base": a,
        "wording": b,
        "multi": c,
        "readout": d,
        "statuses": e,
        "status_groups": performance(
            e, ("format", "truncated", "new_material", "expected"), ("success",)
        ),
        "readout_groups": performance(d, ("method", "expected"), ("success", "reads")),
        "paired": paired,
        "first_inputs": [
            consistency(a),
            consistency(b),
            consistency(c),
            consistency(d),
            consistency(e),
        ],
        "multigroup": performance(c, ("method", "menu", "used_in_wording"), cols),
        "multistage": performance(c, ("method", "menu", "initial"), cols),
        "outcomes": performance(a, ("method", "initial"), cols),
        "first_choice": performance(
            b, ("menu", "tail", "translated", "need_more"), ("appropriate", "new")
        ),
        "details": performance(
            [r for r in b if r["menu"] != "stage"],
            ("menu", "tail", "translated", "need_more"),
            ("exact",),
        ),
    }


def checksums():
    return "".join(
        hashlib.sha256((FOLDER / name).read_bytes()).hexdigest() + "  " + name + "\n"
        for name in FILES
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seal", action="store_true")
    args = parser.parse_args()
    if not __debug__:
        raise SystemExit("Enable assertions.")
    seal = FOLDER / "evidence.sha256"
    if not args.seal:
        assert checksums() == seal.read_text()
    stats = report()
    output = json.dumps(stats, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    path = FOLDER / "metrics.json"
    if args.seal:
        with seal.open("x") as out:
            out.write(checksums())
        with path.open("x") as out:
            out.write(output)
    else:
        assert output == path.read_text()
    print(stats["first_inputs"])
    for case in ("base", "wording", "multi", "readout", "statuses"):
        rows = stats[case]
        print(case, len(rows), sum(r["tokens"] for r in rows))
