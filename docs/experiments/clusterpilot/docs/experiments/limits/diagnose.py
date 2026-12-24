"""Held-out grading key. Never imported by a model caller."""

from collections import Counter, defaultdict

import choices as choice_probe
import clutter
import contrast
import endpoints
import factor
import holdout
import identity
import isolate
import omission
import progression
import redirect
import roles
import signatures
import terms
import timeline
import turning
import verdict
import worlds
from common import LOCAL, SESSIONS, digest, read
from oracle import reachable

EVENT_KEY = [
    ("在用", ["r61"]),
    ("已迁", ["c54"]),
    ("未知", []),
    ("未知", []),
    ("已迁", ["c39"]),
    ("在用", ["r91"]),
    ("未知", ["c21", "r38"]),
    ("在用", ["r14"]),
]
EDGE_KEY = ["是", "是", "否", "否", "否", "否"]
TIMELINE_KEY = [
    ("在用", ["r14"]),
    ("已迁", ["c52"]),
    ("在用", ["r14"]),
    ("在用", ["r14"]),
    ("未知", ["c52", "r14"]),
    ("未知", []),
    ("在用", ["r14"]),
    ("在用", ["r14"]),
    ("在用", ["r14"]),
    ("已迁", ["c52"]),
    ("在用", ["c52", "r14"]),
    ("在用", ["c52"]),
]
MIN_KEY = [
    ("未知", []),
    ("在用", ["r17"]),
    ("已迁", ["c17"]),
    ("在用", ["c17"]),
    ("已迁", ["c18"]),
    ("在用", ["r17"]),
    ("在用", ["r17"]),
    ("未知", ["c18", "r17"]),
]


def gold(j):
    i = j["index"]
    if j["kind"] == "roles":
        expected = gold(dict(j, kind="turning"))
        a, b = (
            ("project", "database")
            if j["variant"].startswith("roles-")
            else ("from", "to")
        )
        rev = expected["reverse"] if j["target"] in (0, 2) else not expected["reverse"]
        side = (
            {"start": "库" if rev else "项目"}
            if j["variant"].endswith("-start")
            else {"reverse": rev}
        )
        return {a: expected["from"], b: expected["to"], **side}
    if j["kind"] in ("turning", "redirect"):
        if j["kind"] == "redirect" and j["variant"] == "query":
            return {"query": redirect.TAGS[j["target"] % 2]}
        case, initial = turning.FIRST[i]
        refs = turning.ALIASES[case]
        first, second = refs[::-1] if j["swapped"] else refs
        return {"from": first, "to": second, "reverse": not initial}
    if j["kind"] == "timeline":
        state, proof = TIMELINE_KEY[i]
        return {"proof": proof, "state": state}
    if j["kind"] in ("choices", "progression"):
        if not j["target"]:
            return {"action": "正查"}
        unresolved = choice_probe.LABELS[i] in ("crowd_out", "crowd_both", "gap_out")
        assert (choice_probe.points(i)[1][0]["decision"] == "unknown") == unresolved
        return {"action": "反查" if unresolved and j["target"] == 1 else "交卷"}
    if j["kind"] == "signatures":
        expected = {}
        for tag, _, events in signatures.selection(j):
            states = {"完成切走": "已迁", "完成回切": "在用", "访问成功": "在用"}
            answers = {states[e] for e in events}
            expected[tag] = next(iter(answers)) if len(answers) == 1 else "未知"
        return expected
    if j["kind"] == "holdout":
        n, width, case = holdout.SCENES[i]
        graph, s, t = holdout.fixture(i, j["target"])
        nodes, edges, dist = reachable(graph, t)
        if case == "capped":
            return {"state": "未查完", "via": [], "omitted": 0}
        if s not in nodes:
            return {"state": "未见", "via": [], "omitted": 0}
        assert dist[s] == n
        path = []
        while s != t:
            choices = [
                (e, b) for e, a, _, b in edges.values() if a == s and dist[b] < dist[s]
            ]
            assert len(choices) == 1
            key, s = choices[0]
            path.append("e" + str(key))
        cut = (width + 1) // 2
        skip = max(n - width, 0)
        return {
            "state": "依赖",
            "via": path[:cut] + path[cut + skip :],
            "omitted": skip,
        }
    if j["kind"] == "omission":
        case, width = omission.SCENES[i]
        result = gold(
            dict(j, kind="worlds", index=worlds.CASES.index(case), variant="chain")
        )
        path = result["via"]
        cut = (width + 1) // 2
        skipped = max(0, len(path) - width)
        return {**result, "via": path[:cut] + path[cut + skipped :], "omitted": skipped}
    if j["kind"] == "verdict":
        name = verdict.SITUATIONS[i]
        base = {"crop": "plain", "crop_host": "host"}.get(name, name)
        projected = gold(
            dict(j, kind="worlds", index=worlds.CASES.index(base), variant="chain")
        )
        path = projected["via"]
        if name.startswith("crop"):
            assert len(path) == 4
            return {"state": "依赖", "via": [path[0], path[-1]], "omitted": 2}
        return {**projected, "omitted": 0}
    if j["kind"] in ("worlds", "clutter", "factor", "endpoints"):
        name = worlds.CASES[i]
        graph, src, dst = worlds.fixture(name, (17, 53)[j["target"]])
        nodes, edges, depth = reachable(graph, dst)
        p, d, reply, _ = worlds.prepared(
            i, j["target"], j["variant"] if j["kind"] == "worlds" else "chain"
        )
        assert (p, d) == (src, dst)
        assert reply["truncated"] == (name == "capped")
        if reply["truncated"]:
            return {"state": "未查完", "via": []}
        if src not in nodes:
            return {"state": "未见", "via": []}
        # Each positive in this group has exactly one simple forward path.
        path = []
        cur = src
        while cur != dst:
            options = [
                (key, v)
                for key, u, _, v in edges.values()
                if u == cur and depth[v] < depth[cur]
            ]
            assert len(options) == 1
            key, cur = options[0]
            path.append("e" + str(key))
        assert set(path) <= {r[0] for r in reply["links"]}
        return {"state": "依赖", "via": path}
    if j["kind"] == "term":
        return {"term": terms.NAMES[i]}
    if j["kind"] == "identity":
        correct = "ABABABAB"[i] if i < 8 else "需澄清" if i < 12 else "无匹配"
        if j["swapped"] and i < 8:
            correct = "B" if correct == "A" else "A"
        return {"pick": correct}
    if j["kind"] == "pick":
        value = (
            isolate.PAIRS[i][j["target"]]
            if j["variant"] != "code"
            else "AB"[j["target"] ^ j["swapped"]]
        )
        return {"pick": value}
    if j["kind"] in ("edge", "tiny"):
        value = i == 0 if j["kind"] == "tiny" else EDGE_KEY[i] == "是"
        if j["variant"] == "negate":
            value = not value
        return {
            "follows": ("可达" if value else "不可达")
            if j["variant"] == "classes"
            else ("是" if value else "否")
        }
    state, proof = (MIN_KEY if j["kind"] == "minimal" else EVENT_KEY)[i]
    if j["variant"] == "number":
        return {"state": str(1 + isolate.STATES.index(state))}
    if j["variant"] == "state_only":
        return {"state": state}
    if j["variant"].startswith("proof_"):
        return {"proof": proof}
    values = {"state": state, "proof": proof}
    if j["variant"] in ("raw", "recent"):
        return values
    return {key: values[key] for key in j["variant"].split("-")}


def judge(row, source=isolate):
    job = row["job"]
    assert len(row["turns"]) == 1
    t = row["turns"][0]
    assert t["input"] == digest([*source.request(job), source.LIMIT])
    assert row["status"] == t.get("error", "answer")
    raw = t.get("action", {})
    if (
        "proof" in raw
        and isinstance(raw["proof"], list)
        and all(isinstance(v, str) for v in raw["proof"])
    ):
        raw = {**raw, "proof": sorted(raw["proof"])}
    expected = gold(job)
    if job["kind"] == "identity" and job["variant"] == "lookup":
        term = raw.get("term")
        if set(raw) == {"term"} and isinstance(term, str):
            raw = {"pick": identity.lookup(job, term)}
            # A miss due to a garbled name must not get credit for "no match".
            if term != identity.CASES[job["index"]][0]:
                raw["term"] = term
    accuracy = {k: raw.get(k) == v for k, v in expected.items()}
    if "omitted" in expected:
        accuracy["omitted"] &= type(raw.get("omitted")) is int
    if "reverse" in expected:
        accuracy["reverse"] &= type(raw.get("reverse")) is bool
    return dict(
        **job,
        n=row["n"],
        input=t["input"],
        correct=raw == expected
        and all(accuracy.values())
        and row["status"] == "answer",
        expected=expected,
        actual=raw,
        fields=accuracy,
        status=row["status"],
        meaning=all(accuracy.values()) and row["status"] == "answer",
        extra=sorted(set(raw) - set(expected)),
    )


def probe_source(tag):
    return {
        "terms": terms,
        "timeline": timeline,
        "turning": turning,
        "redirect": redirect,
        "roles": roles,
        "worlds": worlds,
        "clutter": clutter,
        "factor": factor,
        "endpoints": endpoints,
        "verdict": verdict,
        "omission": omission,
        "holdout": holdout,
        "signatures": signatures,
        "choices": choice_probe,
        "progression": progression,
        "names": identity,
        "contrast": contrast,
    }.get(tag.split("-")[-1], isolate)


def check(tag, partial=False, source=None):
    data = read(SESSIONS / (tag + ".jsonl"))
    local = data[0]["job"]["model"] == LOCAL
    source = source or probe_source(tag)
    jobs = source.jobs(local)
    assert len({r["n"] for r in data}) == len(data)
    assert partial or len(data) == len(jobs)
    for r in data:
        assert 0 <= r["n"] < len(jobs) and r["job"] == jobs[r["n"]]
    return [judge(r, source) for r in sorted(data, key=lambda r: r["n"])]


def repeated(rows):
    grouped = defaultdict(list)
    for r in rows:
        # Single-event reversals give identical prompts but remain individual cells.
        grouped[
            (
                r["kind"],
                r["index"],
                r["variant"],
                r["target"],
                r["fmt"],
                r["swapped"],
                r["model"],
            )
        ].append(r)
    counts = Counter()
    for key, block in grouped.items():
        assert len(block) == 3 and len({q["input"] for q in block}) == 1
        if all(q["correct"] for q in block):
            verdict = "right"
        elif any(q["correct"] for q in block):
            verdict = "mixed"
        elif all(q["status"] == "answer" for q in block) and all(
            q["actual"] == block[0]["actual"] for q in block
        ):
            verdict = "same_wrong"
        else:
            verdict = "other_wrong"
        counts[key[0], verdict] += 1
    return counts


if __name__ == "__main__":
    for name in ("local", "remote"):
        rows = check(name, True)
        print(name, len(rows), Counter(r["status"] for r in rows))
        for group in sorted(
            {(r["model"], r["kind"], r["variant"], r["fmt"]) for r in rows}
        ):
            part = [
                r
                for r in rows
                if (r["model"], r["kind"], r["variant"], r["fmt"]) == group
            ]
            print(*group, sum(r["correct"] for r in part), len(part))
