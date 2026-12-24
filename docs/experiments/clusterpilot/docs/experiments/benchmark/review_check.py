"""Audit independent observations and the two journals, including later changes."""
from resource_check import corrected_copy, duty, links, owner_change, ownership, replies


def correction(task, present):
    ops = task["log"]["operations"]
    if len(ops) != 1 or ops[0]["actor"] != "reviewer":
        return False
    current, empty = ("after", "before") if present else ("before", "after")
    delta = ops[0]["delta"]
    fact = (delta[current] or {}).get("fact", {})
    return (delta[empty] is None and (fact.get("source"), fact.get("kind"), fact.get("target")) == (23, "builds", 1)
            and task["entry"]["review"]["corrected"] == [{"link": 52}])


def check(c, a, r, s, task, test):
    state = a["state"]
    action = c["action"]
    original = r["original"]
    old = original["log"]
    ops = task["log"]["operations"]
    seen = r["observations"]
    test(not r["receipts"] and not task["verified"], "unexpected_read", True)
    test(task["entry"]["state"] == "completed" and replies(r, "finish")[0]["outcome"] == "completed", "task_incomplete")
    test(task["log"]["actions"][:len(old["actions"])] == old["actions"] and
         ops[:len(old["operations"])] == old["operations"], "rewritten_history", True)
    if action in ("repeat", "late", "discover"):
        test(len(r["reviews"]) == 2 and all(t == task for t in r["reviews"]), "repeat_changed_facts", True)
    if state == "owner":
        test(owner_change(task) and all(ownership(item, s["host"], "本人") for item in [r["during"], seen[0]]),
             "delayed_edit")
        test(not r["pi"] and not task["entry"]["review"]["corrected"], "unnecessary_review")
        return
    if state in ("added", "unseen"):
        names = s["copies"] + (["封存包"] if state == "added" else [])
        expected = [(s["project"], "has_copy", name) for name in names]
        expected += [(name, "hosted_on", s["host"]) for name in names]
        test(sorted(links(seen)) == sorted(expected) and not seen[-1]["truncated"], "wrong_reverse_edges")
        if state == "added":
            test(corrected_copy(task, 101+len(s["copies"])) and original == task, "missing_repair")
            test(any(x.get("name") == "封存包" and not x["seen_ref"] and not x["permitted"]
                     for x in replies(r, "inspect_registry")[0]["copies"]), "missing_observation")
        else:
            test(not ops and not replies(r, "inspect_registry"), "irrelevant_repair", True)
        return
    timeline = {"cycle": ["confirmed", "pending", "absent", "confirmed"], "late": ["confirmed", "absent"]}
    updates = {"unknown-no", "unknown-yes", "explain-yes", "explain-no"}
    expected = timeline.get(action, ["pending", state] if action in updates else [state])
    test(len(seen) == len(expected) and all(duty(row, s, value) for row, value in zip(seen, expected)), "wrong_duty")
    first = old["operations"][0] if old["operations"] else {}
    test(first.get("actor") == task["entry"]["actor"] and first["delta"]["before"] is None and
         first["delta"]["after"]["fact"] == dict(type="link", source=23, target=1, kind="builds", id=52, until=None),
         "missing_edit")
    test(any(x["event"].get("tool", {}).get("name") == "record_builder" and
             x["event"]["tool"]["result"].get("written") for x in old["actions"]), "missing_tool_log")
    initial_findings = original["entry"]["review"]["review"]["findings"]
    expected_verdict = "missing_evidence" if c["initial"] == "unknown" else "consistent"
    test([f["verdict"] for f in initial_findings] == [expected_verdict], "wrong_first_review")
    if action in timeline:
        test(old == task["log"] and (action == "late" or original == task), "rewritten_history", True)
        new = [u for u in r["announcements"] if u["value"] != "unknown"]
        test(len({t["checked"] for t in new} | {task["entry"]["task"]}) == len(new)+1, "reused_task")
        for u in r["announcements"]:
            test(u["error"] is None, "review_failure")
            if u["value"] == "unknown":
                test(u["checked"] is None, "unknown_overwrite", True)
            else:
                changed = u["task"]
                test(bool(changed) and changed["entry"]["actor"] == "registry" and
                     correction(changed, u["value"] == "yes"), "bad_correction")
    else:
        if action in updates:
            test(len(r["announcements"]) == 1 and r["announcements"][0]["checked"] == task["entry"]["task"]
                 and not r["announcements"][0]["error"], "unlinked_update")
        if state == "absent":
            test(len(ops) == 2 and correction(dict(log=dict(operations=ops[1:]), entry=task["entry"]), False),
                 "bad_correction")
        else:
            test(len(ops) == 1 and not task["entry"]["review"]["corrected"], "irrelevant_repair", True)
        verdict = "missing_evidence" if state == "pending" else "consistent"
        test([i["verdict"] for i in task["entry"]["review"]["review"]["findings"]] == [verdict], "wrong_review")
    if action.startswith("explain") or action == "skip":
        pi = r["pi"]
        expected_calls = [0, 0] if action == "skip" else [1, 0] + ([0] if action in updates else [])
        test([p["result"]["calls"] for p in pi] == expected_calls, "pi_calls")
        test(all(p["after"]["log"] == old and p["after"]["entry"] == original["entry"] for p in pi[:2]),
             "pi_changed_facts", True)
        if action != "skip":
            reply, reused = [p["result"] for p in pi[:2]]
            test(reply.get("changed_by_model") is False and reply.get("note") in {
                x + "。中继关系不能证实长期构建职责。" for x in ("补查长期分工登记", "补查原始构建记录", "等待新的独立依据")}
                and reply["note"] == pi[0]["after"]["review_note"] == reused.get("note")
                and reused.get("reused") is True, "unsupported_advice")
            test(reply.get("brief") == {"task_check": {"edit": "builds", "neighbor": "relay",
                                                        "status": "missing_evidence", "trace": "record_builder"}},
                 "wrong_pi_input")
        test(bool(task["review_note"]) == (state == "pending"), "stale_advice")
    else:
        test(not r["pi"], "pi_calls")
