"""Offline scoring, never imported in the live model path."""

from collections import Counter

from common import compact, digest
from fixtures import generate, shape
from oracle import claims, reachable


def evidence(row):
    edges = set()
    refs = set()
    events = set()
    for turn in row["turns"]:
        for reply in turn.get("reply", []):
            for e in reply.get("links", []):
                edges.add(e[0])
            for _, _, via in reply.get("paths", []):
                edges.update(via)
            for item in reply.get("rows", []):
                if isinstance(item[2], str):
                    refs.add(item[2])
                else:
                    edges.update(item[2])
                events.update(r[0] for r in item[-1])
            for key in ("log", "change"):
                events.update(r[0] for r in reply.get(key, []))
    return edges, refs, events


def strings(v):
    return isinstance(v, list) and all(type(x) is str for x in v)


def saved_path(paths, ref):
    if "starts" not in paths:
        return paths.get(ref, [])
    cur = paths["starts"].get(ref)
    via = []
    seen = set()
    while cur != paths["root"]:
        if cur in seen or cur not in paths["next"]:
            return []
        seen.add(cur)
        key, cur = paths["next"][cur]
        via.append(key)
    return via


def route_ok(project, via, root, links, edges, refs, expanded):
    if not strings(via) or not via:
        return False
    if len(via) == 1 and via[0] in refs:
        via = saved_path(expanded, via[0])
    elif not set(via) <= edges:
        return False
    seen = {project}
    cur = project
    for e in via:
        if e not in links:
            return False
        src, dst = links[e]
        if src != cur or dst in seen:
            return False
        seen.add(dst)
        cur = dst
    return cur == root


def resolve_lists(row, answer):
    """Dereference only IDs explicitly submitted. No unreported row is filled in."""
    if (
        not isinstance(answer, dict)
        or set(answer) != {"在用", "已迁", "未知"}
        or not all(strings(a) for a in answer.values())
    ):
        return None
    bindings = {}
    for turn in row["turns"]:
        for reply in turn.get("reply", []):
            for project, _, path, _, records in reply.get("rows", []):
                assert all(r[1] == project for r in records)
                ref = {"via": [path], "proof": [r[0] for r in records]}
                assert bindings.setdefault(project, ref) == ref
    return [
        {"project": p, "state": s, **bindings.get(p, {})}
        for s, group in answer.items()
        for p in group
    ]


def score(row):
    j = row["job"]
    h = row["host"]
    g, r, ledgers = generate(shape(j["axis"], j["size"], j["seed"]))
    nodes, edges, _ = reachable(g, r)
    need = claims(nodes, ledgers)
    required = set()
    if j.get("expand") == "all":
        required = set(need)
    if j.get("expand") == "one":
        required = {f"n{key}" for key, _, title in nodes.values() if title == "分发1"}
        assert len(required) == 1
    root = "n" + str(r)
    links = {
        "e" + str(k): ("n" + str(src), "n" + str(dst))
        for k, src, _, dst in edges.values()
    }
    fully = h["full"] or {"n" + str(n) for n in nodes} <= set(h["expanded"])
    both = set(h["tables"]) == {"log", "change"} or not need
    delivered = row["status"] not in ("page_cap", "byte_cap", "denied", "stale")
    coverage = fully and both and delivered
    raw = row["turns"][-1].get("action", {}).get("report", {})
    answer = raw.get("answer")
    if j["method"] == "lists":
        answer = resolve_lists(row, answer)
    report = row["status"] == "answer" and isinstance(answer, list)
    scope = raw.get("outside") == "未知"
    legal = report and set(raw) == {"answer", "outside"} and scope
    provided, refs, events = evidence(row)
    results = Counter()
    counts = Counter()
    for line in answer if report else []:
        if not isinstance(line, dict) or not isinstance(line.get("project"), str):
            legal = False
            results["invalid"] += 1
            continue
        p = line["project"]
        counts[p] += 1
        if set(line) != {"project", "via", "state", "proof"}:
            legal = False
        if p not in need:
            results["false_positive"] += 1
            continue
        via = line.get("via")
        via_ok = route_ok(p, via, root, links, provided, refs, h["paths"])
        if p in required and strings(via) and any(e in refs for e in via):
            results["unexpanded"] += 1
            via_ok = False
        proof = line.get("proof")
        exact = strings(proof) and sorted(proof) == need[p][1] and set(proof) <= events
        state = line.get("state") == need[p][0]
        results["bad_path"] += int(not via_ok)
        results["bad_proof"] += int(not exact)
        results["bad_state"] += int(not state)
        results["wrong_known"] += int(not state and need[p][0] == "未知")
        results["wrong_unknown"] += int(not state and line.get("state") == "未知")
        results["right_rows"] += int(via_ok and exact and state and counts[p] == 1)
    missing = len(set(need) - set(counts)) if report else None
    duplicates = sum(c - 1 for c in counts.values())
    complete = bool(
        legal
        and not missing
        and not duplicates
        and results["right_rows"] == len(need)
        and not results["false_positive"]
        and not results["invalid"]
    )
    queries = [a for t in row["turns"] if t.get("reply") for a in t["action"]["ask"]]
    usage = [t["usage"] for t in row["turns"] if "usage" in t]
    return {
        **j,
        "n": row["n"],
        "status": row["status"],
        "report": report,
        "report_bytes": len(compact(raw).encode()) if report else None,
        "report_digest": digest(raw) if report else None,
        "legal": legal,
        "scope": scope,
        "coverage": coverage,
        "graph": fully and delivered,
        "tables": both and delivered,
        "content": complete,
        "success": coverage and complete,
        "expected": len(need),
        "missing": missing,
        "duplicates": duplicates,
        **{
            k: results[k]
            for k in (
                "false_positive",
                "bad_path",
                "bad_proof",
                "bad_state",
                "right_rows",
                "wrong_known",
                "wrong_unknown",
                "invalid",
                "unexpanded",
            )
        },
        "first": queries[0][0] if queries else None,
        "actions": [q[0] for q in queries],
        "tools": h["calls"],
        "model_calls": len(row["turns"]),
        "usage_count": len(usage),
        "above_requested": sum(u["completion_tokens"] > j["limit"] for u in usage),
        "tokens": sum(u["total_tokens"] for u in usage),
        "generated": sum(u["completion_tokens"] for u in usage),
        "last_out": row["turns"][-1].get("usage", {}).get("completion_tokens"),
        "pages": len(h["pages"]),
        "scans": sum(p[3] for p in h["pages"]),
        "reads": h["reads"],
        "bytes": h["bytes"],
        "ms": row["ms"],
        "parallel": sum(len(t.get("reply", [])) > 1 for t in row["turns"]),
    }
