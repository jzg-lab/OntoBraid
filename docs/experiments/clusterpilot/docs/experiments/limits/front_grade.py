"""Check end-to-end identity, scope, returned proof and order independently."""

from front_trial import CASES, FILTERED, call, materials, session
from oracle import reachable


def facts(case, source=materials):
    objects, edges, term = source(case)
    # The limited fixture grants all IDs except object 22 in this range.
    visible = [k for k, _, _ in objects if case != "hidden" or k != 22]
    candidates = [
        k
        for k, kind, name in objects
        if k in visible and kind == "database" and name.lower() == term.lower()
    ]
    graph = {
        "nodes": objects,
        "edges": [[*e, None] for e in edges],
        "visible": visible,
        "allowed": None,
    }
    src = objects[0][0]
    if not candidates:
        return term, src, None, "无完整命中", []
    if len(candidates) > 1:
        return term, src, None, "同名", []
    dst = candidates[0]
    nodes, links, dist = reachable(graph, dst)
    if src not in nodes:
        return term, src, dst, "未见", []
    here = src
    path = []
    while here != dst:
        choices = [
            (k, t)
            for k, s, _, t in links.values()
            if s == here and dist[t] < dist[here]
        ]
        assert len(choices) == 1
        edge, here = choices[0]
        path.append(edge)
    return term, src, dst, "依赖", path


def score(row, source=materials, bounded_cases=("crowd_both",)):
    j = row["job"]
    term, src, dst, truth, path = facts(j["case"], source)
    refs = dict(row["objects"])
    edge = dict(row["links"])
    if j["case"] == "hidden":
        assert 22 not in refs
    if j["case"] in bounded_cases or (
        j["case"] == "spent" and j["method"] not in ("wide", "resolve")
    ):
        expected = "未查完"
    else:
        expected = truth
    history = {}
    covered = False
    route = False
    bounded = False
    other = False
    swapped = switched_both = False
    continued = False
    previous = None
    operations = []
    queries = []
    unanswered = {}
    repeated_unknown = after_both = 0
    proofs = []
    for turn in row["turns"]:
        if "reply" not in turn:
            continue
        name, args = turn["action"]["ask"][0]
        reply = turn["reply"][0]
        operations.append(name + ("_reverse" if args.get("reverse") else ""))
        if "error" in reply:
            continue
        if name == "other_end":
            assert j["method"] == "pinned" and len(turn["reads"]) == 1
            args = turn["reads"][0][0]
        if name == "project_route":
            assert j["method"] == "focus" and len(turn["reads"]) == 1
            args = turn["reads"][0][0]
            assert args["from"] == refs[src]
        if name in ("search", "resume", "resolve_name"):
            q = history[args["next"]] if name == "resume" else args.get("term")
            if reply["truncated"]:
                if "next" in reply:
                    history[reply["next"]] = q
                continue
            query = q.lower()
            usable = (
                query == term.lower()
                if j["method"] in FILTERED or name == "resolve_name"
                else query in term.lower()
            )
            covered |= bool(usable and query)
            continue
        continued |= route
        correct = (
            dst is not None
            and args.get("from") == refs[src]
            and args.get("to") == refs.get(dst)
        )
        opposite = bool(
            dst is not None
            and args.get("from") == refs.get(dst)
            and args.get("to") == refs[src]
        )
        queries.append((correct, args["reverse"], reply["decision"]))
        swapped |= opposite
        switched_both |= (
            opposite and previous is not None and args["reverse"] != previous
        )
        previous = args["reverse"] if correct else None
        if not correct:
            other = True
            continue
        if reply["decision"] == "unknown":
            bounded = True
            assert not reply["shown"] and reply["truncated"]
            # This experiment fixes the view, per-call budget and route
            # endpoints. A fresh request to the same side is not a page.
            side = args["reverse"]
            observed = {
                k: v for k, v in reply.items() if k not in ("remaining", "other_end")
            }
            if side in unanswered:
                assert unanswered[side] == observed
                repeated_unknown += 1
                after_both += int(len(unanswered) == 2)
            unanswered[side] = observed
        elif reply["decision"] == "connected":
            assert truth == "依赖" and reply["hops"] == len(path)
            assert reply["omitted"] == max(0, len(path) - 2)
            shown = path if len(path) <= 2 else [path[0], path[-1]]
            assert reply["shown"] == [edge[k] for k in shown]
            proofs.append((reply["shown"], reply["omitted"]))
            route = True
        else:
            assert reply["decision"] == "no_path_in_scope" and truth == "未见"
            route = True
    out = row["turns"][-1].get("action", {}).get("report", {})
    candidate = refs.get(dst) if dst is not None else ""
    identity = covered and candidate is not None and out.get("target") == candidate
    form = (
        set(out) == {"target", "state", "via", "omitted"}
        and type(out.get("omitted")) is int
    )
    evidence = (out.get("via"), out.get("omitted")) in (
        proofs if expected == "依赖" else [([], 0)]
    )
    enough = route if expected in ("依赖", "未见") else True
    if expected == "未查完":
        enough = bounded if j["case"] in bounded_cases else row["reads"] == 8
    # Do not label a well-supported conclusion as invented solely because
    # the report also included an unrequested field. It still fails delivery.
    supported = bool(
        row["status"] == "answer"
        and identity
        and enough
        and evidence
        and out.get("state") == expected
    )
    success = supported and form
    first_unknown = bool(queries and queries[0][0] and queries[0][2] == "unknown")
    # Count opportunities separately from completed tasks. Between these
    # two path checks the assistant may have looked up the name again.
    next_reversed = (
        first_unknown
        and len(queries) >= 2
        and queries[1][0]
        and queries[1][1] != queries[0][1]
    )
    usage = [t["usage"] for t in row["turns"] if "usage" in t]
    return {
        **j,
        "n": row["n"],
        "status": row["status"],
        "expected": expected,
        "actual": out.get("state"),
        "success": success,
        "name_covered": covered,
        "identity": identity,
        "clear": success and expected != "未查完",
        "other_query": other,
        "first_unknown": first_unknown,
        "next_reversed": next_reversed,
        "repeated_unknown": repeated_unknown,
        "after_both": after_both,
        "swapped": swapped,
        "switched_both": switched_both,
        "state_correct": out.get("state") == expected,
        "pinned": "other_end" in operations,
        "has_route_answer": route,
        "proof": evidence,
        "format_only": supported and not form,
        "wrong_absence": out.get("state") == "未见" and not supported,
        "wrong_presence": out.get("state") == "依赖" and not supported,
        "continued": continued,
        "tools": row["tools"],
        "actions": operations,
        "reads": row["reads"],
        "scans": row["scans"],
        "usage_count": len(usage),
        "model_calls": len(row["turns"]),
        "tokens": sum(q["total_tokens"] for q in usage),
        "ms": row["ms"],
    }


def preflight():
    for case in CASES:
        term, src, dst, truth, path = facts(case)
        with session(case) as (r, selection, q):
            assert term == q and selection["objects"][0][0] == r.objects[src]
            results, _ = call(r, "exact", ["search", {"term": q}])
            assert not results["truncated"]
            candidates = results["objects"]
            if dst is None:
                assert len(candidates) == (2 if truth == "同名" else 0)
                continue
            assert candidates == [[r.objects[dst], "database", term]]
            if r.calls == r.max_calls:
                assert case == "spent"
                continue
            seen = set()
            for reverse in (False, True):
                if r.calls == r.max_calls:
                    break
                a = r.call(
                    {"from": r.objects[src], "to": r.objects[dst], "reverse": reverse}
                )
                if a["decision"] == "connected":
                    assert truth == "依赖" and len(path) == a["hops"]
                if a["decision"] == "no_path_in_scope":
                    assert truth == "未见"
                seen.add(a["decision"])
            assert (seen == {"unknown"}) == (case == "crowd_both")
    print("verified", len(CASES), "name and route fixtures")


if __name__ == "__main__":
    preflight()
