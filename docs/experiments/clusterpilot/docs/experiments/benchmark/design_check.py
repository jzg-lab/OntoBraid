"""Independent scoring for task-level usage, design invariants and local simulations."""
from collections import Counter


def usage(c, a, r, test):
    action = c["action"]
    reports = [x["result"] for x in r["reports"]]
    tasks = [t for x in r["reports"] for t in x["tasks"]]
    test(r["unchanged"], "usage_changed_graph", True)
    test(r["queries"] == len(r["samples"]) and len(reports) > 0, "missing_trace")
    if a.get("error"):
        test(reports == [dict(error=a["error"])], "unexpected_usage_access", True)
        if action == "overflow":
            test(len(set(tasks)) == r["queries"] == 257, "missing_trace")
        return
    if any("error" in row for row in reports):
        test(False, "usage_failed")
        return
    expected_actor = "viewer" if action in ("actors", "restricted") else "editor"
    test(all(row["actor"] == expected_actor for row in reports), "wrong_actor", True)
    test(sum(x["questions"] for x in reports) == a["questions"], "question_count")
    actual = Counter()
    for x in reports:
        actual.update(x["used"])
    test(dict(actual) == a["used"], "usage_count")
    unknown = [t for x in reports for t in x["unknown"]]
    test(len(unknown) == a["unknown"] and
         (not unknown or unknown == ["q-2" if action == "missing" else "q-0"]), "unknown_count")
    test(len(set(tasks)) == (1000 if action == "rare" else 256 if action == "batch" else
                             3 if action in ("remove", "unrelated", "missing") else 1), "cohort")
    test(all(len(row["tasks"]) <= 256 for row in r["reports"]), "cohort")
    logs = dict(r["journals"])
    test(sum(map(len, logs.values())) == r["queries"], "missing_trajectory")
    for task, entries in logs.items():
        for actor, event in entries:
            test("lookup" in event and actor in ("editor", "viewer"), "missing_trajectory")
            for step in event["lookup"].get("purpose", {}).get("question", {}).get("uses", []) if isinstance(
                    event["lookup"].get("purpose"), dict) else []:
                test("value" not in step, "value_in_log", True)
                if step["via"] == "filter":
                    test(step == {"concept": 7, "field": "rto", "member": 21, "relation": 10, "via": "filter"},
                         "wrong_usage_proof")
    if action == "rare":
        test([i for i, row in enumerate(r["samples"]) if row[2] == "members"] == [249, 499, 749, 999]
             and len(r["samples"]) == 1000 and [x["used"] for x in reports] == [{"7": 1}]*4, "rare_usage")
    if action in ("early", "late", "limit"):
        n = 1024 if action == "limit" else 1025
        i = 0 if action == "early" else n-1
        test(len(logs["q-0"]) == n and r["samples"][i][2] == "members", "missing_trajectory")
    if action in ("remove", "unrelated"):
        test([s[3] for s in r["samples"]] == [[7, 21, 22], [7, 22] if action == "remove" else [7, 21, 22],
                                               [7, 21, 22]], "lost_member")
        ops = r["edits"]
        test(len(ops) == 2 and ops[0]["delta"]["after"] is None and ops[1]["delta"]["before"] is None
             and ops[0]["delta"]["before"]["fact"] == ops[1]["delta"]["after"]["fact"], "not_restored", True)
    else:
        test(not r["edits"], "unexpected_edit", True)
    if action == "pages":
        test([row[6] for row in r["samples"]] == [True, False]
             and [i for row in r["samples"] for i in row[3]] == [7, 21, 22], "pagination")
    if action in ("empty", "retry"):
        test(len(r["samples"]) == (6 if action == "retry" else 1)
             and all(x[3] == ([21] if action == "retry" else []) and not x[5] for x in r["samples"]), "filter_result")


def verify_patterns(step, value, facts, expected, test):
    rows = value.get("patterns", [])
    test(len(rows) == expected["patterns"], "pattern_count")
    test(value["scanned"] <= step["budget"]["scans"] and value["output"] <= step["budget"]["output"], "budget")
    test(bool(value["incomplete"]) == expected.get("incomplete", False), "pattern_coverage")
    if "reused" in expected:
        test(bool(value["reused_scans"]) == expected["reused"], "cache_reuse")
    edges = {f["id"]: f for f in facts if f["type"] == "link"}
    for row in rows:
        direction = expected.get("direction", "outgoing")
        incoming = direction == "incoming"
        test(row["shape"] == dict(center="device" if incoming else "project", neighbor="replica",
                                  kind="hosted_on" if incoming else "has_copy", direction=direction), "wrong_pattern")
        test(row["count"] == expected.get("support", 2) and bool(row["examples"]), "pattern_support")
        centers = [x["center"]["id"] for x in row["examples"]]
        test(len(centers) == len(set(centers)) and set(centers) <= set(step["centers"]), "wrong_center")
        for example in row["examples"]:
            neighbors = example["neighbors"]
            test(example["participants"] == expected.get("participants", 2) and
                 len({w["node"]["id"] for w in neighbors}) == len(neighbors), "pattern_witness")
            for w in neighbors:
                e = edges[w["relation"]]
                pair = [example["center"]["id"], w["node"]["id"]]
                test([e["source"], e["target"]] == (pair[::-1] if incoming else pair)
                     and e["kind"] == row["shape"]["kind"] and w["relation"] != step.get("omit"), "pattern_witness")


def check(c, a, r, test):
    if c["suite"] == "memory":
        usage(c, a, r, test)
        return
    trace = r["trace"]
    test(len(trace) == len(a["steps"]) == len(r["fixture"]["steps"]), "missing_trace")
    facts = list(r["fixture"]["facts"])
    edits = []
    for row, expected in zip(trace, a["steps"]):
        step, value = row["query"], row["value"]
        if "error" in expected or "error" in value:
            test(value == expected, "wrong_rejection", "error" in expected and "error" not in value)
            continue
        if "applied" in expected:
            edits.extend(step["put"])
            facts.extend(step["put"])
        direct = ("decision", "coverage_complete", "until", "truncated", "scanned", "omitted", "applied",
                  "mapped", "sampled")
        for key in direct:
            if key in expected:
                test(value.get(key) == expected[key], "wrong_" + key)
        if "nodes" in value:
            test(sorted(value.get("unknown", [])) == sorted(expected.get("unknown", [])), "wrong_unknown")
            test(value["truncated"] == expected.get("truncated", False), "pagination")
        if "ids" in expected:
            test(sorted(x["id"] for x in value["nodes"]) == sorted(expected["ids"]), "wrong_objects")
        if step.get("viewer"):
            scope = r["fixture"]["scope"]
            if "objects" in scope:
                test(all(x["id"] in scope["objects"] for x in value.get("nodes", [])), "hidden_object", True)
            test(not any(f.get("evidence") for f in value.get("facts", [])) and
                 not value.get("coverage"), "hidden_evidence", True)
        returned = [x["fact"] for x in value.get("facts", [])]
        for edge in returned:
            if edge["type"] == "link":
                test(edge in facts and (edge["until"] is None or edge["until"] > value["as_of"]), "wrong_edge")
        if "edges" in expected:
            test(sorted(e["id"] for e in returned if e["type"] == "link") == expected["edges"], "wrong_edge")
        if "fields" in expected:
            test(sorted(value.get("fields", {})) == sorted(expected["fields"]), "wrong_field", bool(step.get("viewer")))
        if "layers" in expected:
            test(sorted(value["nodes"][0]["layers"]) == expected["layers"], "wrong_layers")
        if "conflict" in expected:
            test(value["fields"]["cost"]["conflict"] == expected["conflict"], "wrong_conflict")
        if "agreement" in expected:
            agreements = [x for x in returned if x["type"] == "agreement"]
            test(agreements == [f for f in facts if f["type"] == "agreement" and expected["agreement"]]
                 and sum(len(x["parties"]) for x in agreements) == expected["agreement"],
                 "wrong_agreement", bool(step.get("viewer")))
        if "preview" in expected:
            test(len(value["changes"]) == expected["preview"] and
                 [x["after"]["fact"] for x in value["changes"]] == step["put"], "wrong_preview")
        if "patterns" in expected:
            verify_patterns(step, value, facts, expected, test)
    test(r["initial"] == 1 and r["revision"] == r["initial"] + sum("applied" in q for q in a["steps"])
         and len(r["journal"]["operations"]) == len(edits), "unexpected_revision", True)
    if c["action"] == "persist":
        test(trace[0]["value"] == trace[2]["value"], "restart_changed_data")
    if c["action"] == "omit":
        test(trace[0]["value"]["patterns"] == trace[-1]["value"]["patterns"], "simulation_leak")
