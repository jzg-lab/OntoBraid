"""Grade independent two-end sessions with the same graph but no model state."""

import link_trial as trial
from grade import route_ok, strings
from oracle import reachable


def score(row):
    job = row["job"]
    g, s, t = trial.workspace(job["case"])
    nodes, edges, depth = reachable(g, t)
    expected = "依赖" if s in nodes else "未见"
    links = {
        "e" + str(k): ("n" + str(a), "n" + str(b)) for k, a, _, b in edges.values()
    }
    attempts = []
    repeated_after_decision = False
    offers = []
    resolved = False
    exposed = set()
    complete = False
    incomplete = False
    report = row["turns"][-1].get("action", {}).get("report", {})

    def queries():
        for t in row["turns"]:
            if t.get("reply"):
                yield t["action"]["ask"][0], t["reply"][0]
                if "host_followup" in t:
                    yield t["host_followup"], t["reply"][1]

    for (name, args), reply in queries():
        if complete or resolved:
            repeated_after_decision = True
        attempts.append(name + ("_reverse" if args.get("reverse") else ""))
        if reply.get("error"):
            continue
        if "decision" in reply:
            result = reply["decision"]
            if result == "connected":
                result = {
                    "connected": {"hops": reply["hops"], "omitted": reply["omitted"]}
                }
            if isinstance(result, dict):
                cert = result["connected"]
                assert depth.get(s) == cert["hops"]
                assert len(reply["shown"]) + cert["omitted"] == cert["hops"]
                # The displayed end segments must be real links and in order.
                assert all(e in links for e in reply["shown"])
                if cert["omitted"]:
                    begin = reply["shown"][: (len(reply["shown"]) + 1) // 2]
                    tail = reply["shown"][len(begin) :]
                    assert (
                        links[begin[0]][0] == f"n{s}" and links[tail[-1]][1] == f"n{t}"
                    )
                    for part in (begin, tail):
                        assert all(
                            links[u][1] == links[v][0] for u, v in zip(part, part[1:])
                        )
                    offers.append((reply["shown"], cert["omitted"]))
                else:
                    exposed.update(reply["shown"])
                resolved = True
            elif result == "no_path_in_scope":
                assert s not in nodes
                complete = True
            else:
                assert result == "unknown"
                incomplete = True
        else:
            exposed.update(e[0] for e in reply["links"])
            if reply["truncated"]:
                incomplete = True
            else:
                complete = True
    via = report.get("via")
    if job.get("format") == "space":
        via = via.split() if isinstance(via, str) else None
    omitted = report.get("omitted")
    response = report.get("state")
    supported = False
    if (
        row["status"] == "answer"
        and set(report) == {"state", "via", "omitted"}
        and strings(via)
        and type(omitted) is int
    ):
        if response == "依赖":
            supported = (via, omitted) in offers or (
                omitted == 0
                and route_ok(f"n{s}", via, f"n{t}", links, exposed, set(), {})
            )
        elif response == "未见":
            supported = complete and not via and omitted == 0 and s not in nodes
        elif response == "未查完":
            supported = (
                incomplete
                and not complete
                and not resolved
                and not via
                and omitted == 0
            )
    # The page-only condition cannot try another starting side. Preserve
    # globally solvable failures while separating an honest unknown.
    impossible = job["case"] == "crowd_both"
    goal = "未查完" if impossible else expected
    solved = supported and response == expected
    usage = [t["usage"] for t in row["turns"] if "usage" in t]
    return {
        **job,
        "n": row["n"],
        "status": row["status"],
        "answer": response,
        "expected": goal,
        "success": bool(supported and response == goal),
        "resolved": bool(solved),
        "uncertain": bool(supported and response == "未查完"),
        "supported": bool(supported),
        "wrong_absence": response == "未见" and not supported,
        "actions": attempts,
        "continued": repeated_after_decision,
        "early": row["status"] == "answer" and not attempts,
        "model_calls": len(row["turns"]),
        "tools": sum(bool(t.get("reply")) for t in row["turns"]),
        "automatic": sum("host_followup" in t for t in row["turns"]),
        "usage_count": len(usage),
        "tokens": sum(u["total_tokens"] for u in usage),
        "reads": row["reads"],
        "scans": row["scans"],
        "ms": row["ms"],
    }
