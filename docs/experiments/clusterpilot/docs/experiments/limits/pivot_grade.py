"""Grade only received edges, distinguish an unhelpful branch from a full exclusion."""

from collections import Counter

import link_trial
import pivots
from grade import route_ok, strings
from oracle import reachable
from pivot_sweep import outcome


def score(row):
    job = row["job"]
    case = job["case"]
    oracle = outcome(case)
    graph, src, dst = pivots.workspace(case)
    _, links, _ = reachable(graph, dst)
    directed = {f"e{k}": (f"n{a}", f"n{b}") for k, a, _, b in links.values()}
    seen = set()
    confirmed = negative = queried = continued = branch_proof = branch_failure = False
    actions = []
    for turn in row["turns"]:
        if "reply" not in turn:
            continue
        if confirmed or negative:
            continued = True
        op, args = turn["action"]["ask"][0]
        item = turn["reply"][0]
        original = args.get("from") == f"n{src}"
        name = (
            "copies"
            if op == "copies"
            else ("endpoint" if original else "branch")
            if op == "dependency_route"
            else "invalid"
        )
        actions.append(name + ("_reverse" if args.get("reverse") else ""))
        if "error" in item:
            continue
        if op == "copies":
            assert job["method"] != "route" and item == oracle["copies"]
            seen.update(v[0] for v in item["links"])
            continue
        assert op == "dependency_route"
        q = item["decision"]
        queried |= original
        if isinstance(q, dict):
            assert not q["connected"]["omitted"] and oracle["truth"] == "依赖"
            confirmed = True
            branch_proof |= not original
            seen.update(item["shown"])
        elif q == "no_path_in_scope":
            negative |= original
            branch_failure |= not original
        else:
            assert q == "unknown" and item["truncated"]
    value = row["turns"][-1].get("action", {}).get("report", {})
    response = value.get("state")
    via = value.get("via")
    valid = bool(
        row["status"] == "answer"
        and set(value) == {"state", "via", "omitted"}
        and type(value.get("omitted")) is int
        and value["omitted"] == 0
        and strings(via)
    )
    proof = confirmed and route_ok(f"n{src}", via, f"n{dst}", directed, seen, set(), {})
    solved = bool(
        valid
        and (
            (response == "依赖" and proof)
            or (response == "未见" and negative and not via)
        )
    )
    uncertain = bool(
        valid
        and response == "未查完"
        and queried
        and not (negative or confirmed)
        and not via
    )
    if solved:
        assert oracle["any"] and response == oracle["truth"]
    expected = oracle["truth"] if oracle["any"] else "未查完"
    supported = solved or uncertain
    usage = [t["usage"] for t in row["turns"] if "usage" in t]
    return {
        **job,
        "n": row["n"],
        "status": row["status"],
        "answer": response,
        "expected": expected,
        "success": bool(supported and response == expected),
        "resolved": solved,
        "uncertain": uncertain,
        "supported": supported,
        "wrong_absence": response == "未见" and not solved,
        "wrong_presence": response == "依赖" and not solved,
        "actions": actions,
        "continued": continued,
        "early": row["status"] == "answer" and not actions,
        "automatic": 0,
        "tools": len(actions),
        "reads": row["reads"],
        "scans": row["scans"],
        "available": oracle["two" if job["method"] == "route" else "any"],
        "two": oracle["two"],
        "any": oracle["any"],
        "used_copies": "copies" in actions,
        "followed": any(a.startswith("branch") for a in actions),
        "branch_proof": branch_proof,
        "branch_failure": branch_failure,
        "model_calls": len(row["turns"]),
        "usage_count": len(usage),
        "tokens": sum(u["total_tokens"] for u in usage),
        "ms": row["ms"],
    }


def verify_case(case, tally):
    from graph import opened

    g, src, dst = pivots.workspace(case)
    u = outcome(case)
    a = pivots.options({"method": "nearby"})
    b = pivots.options({"method": "explained"})
    fn = a["tools"][1]["function"]
    fn["description"] += pivots.NOTE
    assert a == b and pivots.options({"method": "route"}) == link_trial.options(
        {"method": "route"}
    )
    tally["two" if u["two"] else "branch" if u["any"] else "unknown"] += 1
    with opened(g) as k:
        job = {"method": "explained", "case": case}
        t = pivots.Tools(k, src, dst, "explained")
        messages = []

        def request(op, params):
            step = [op, params]
            reply = t.call(step)
            messages.append({"action": {"ask": [step]}, "reply": [reply]})
            assert len(messages) <= link_trial.CAP
            return reply

        def answer(state, via):
            r = {
                "job": job,
                "status": "answer",
                "n": 0,
                "reads": t.reads,
                "scans": t.scans,
                "ms": 0,
                "turns": messages
                + [{"action": {"report": {"state": state, "via": via, "omitted": 0}}}],
            }
            return score(r)

        def route(start, rev):
            return request(
                "dependency_route", {"from": start, "to": f"n{dst}", "reverse": rev}
            )

        root = f"n{src}"
        if u["any"]:
            start, rev = u["witnesses"][0]
            prefix = []
            if start != root:
                q = request("copies", {"project": root})
                prefix = [next(e for e, _, _, v in q["links"] if v == start)]
            path = route(start, rev)["shown"]
            assert answer(u["truth"], prefix + path)["success"]
            if path:
                assert not answer("依赖", path[1:])["success"]
                assert not answer("依赖", (prefix + path)[::-1] + ["e0"])["success"]
            if prefix:
                assert not answer("依赖", path)["success"]
        else:
            assert route(root, False)["decision"] == "unknown"
            assert route(root, True)["decision"] == "unknown"
            q = request("copies", {"project": root})
            if q["links"]:
                route(q["links"][0][-1], False)
            assert not answer("未见", [])["success"]
            assert answer("未查完", [])["success"]


def preflight():
    tally = Counter()
    for case in pivots.CASES:
        verify_case(case, tally)
    print("verified pivot menu and scores", dict(tally))


if __name__ == "__main__":
    preflight()
