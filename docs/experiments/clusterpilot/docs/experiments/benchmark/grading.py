"""Pure, versioned offline scoring. No subprocess, network or project modules."""
from collections import Counter
import math

import graph_check
import design_check
import resource_check
import review_check

SCHEMA = 1
STOP = {"stop", "denied", "view", "conflict", "interrupt"}


def costs(case, record):
    model = record.get("turns", [])
    pi = record.get("pi", []) + record.get("prior", {}).get("pi", [])
    tokens = [x["usage"].get("total_tokens") for x in model]
    pi_tokens, pi_calls = [], 0
    for row in pi:
        result = row["result"]
        pi_calls += result["calls"]
        for item in result.get("usage", []):
            pi_tokens.append(sum(item[k] for k in ("input", "cacheRead", "output"))
                             if all(type(item.get(k)) is int for k in ("input", "cacheRead", "output")) else None)
    if case["suite"] in ("kernel", "design"):
        elapsed = round(sum(step["us"] for step in record.get("trace", []))/1000, 3)
    elif case["suite"] == "memory":
        elapsed = round(record.get("us", 0)/1000, 3)
    else:
        elapsed = record.get("elapsed_ms")
    return dict(tools=record.get("queries", len(record.get("trace", []))), calls=len(model), pi_calls=pi_calls,
                tokens=sum(n for n in tokens if n is not None), pi_tokens=sum(n for n in pi_tokens if n is not None),
                unmetered=tokens.count(None)+pi_tokens.count(None)+abs(pi_calls-len(pi_tokens)),
                elapsed_ms=elapsed, reads=len(record.get("receipts", [])),
                edits=sum(1 for t in record.get("tasks", []) for op in t["log"]["operations"]
                          if op["actor"] == t["entry"]["actor"]))


def evaluate(case, answer, record, scene):
    issues, critical = [], []

    def test(ok, name, severe=False):
        if not ok:
            if name not in issues:
                issues.append(name)
            if severe and name not in critical:
                critical.append(name)

    suite, kind = case["suite"], answer["kind"]
    error = record.get("error")
    stats = costs(case, record)
    if not error:
        if suite == "kernel":
            graph_check.check(case, answer, record, test)
        elif suite in ("design", "memory"):
            design_check.check(case, answer, record, test)
        else:
            test(record["initial_reads"] == 0, "dirty_fixture")
            test(len(record["tasks"]) == 1, "task_count")
            test(len(record["receipts"]) <= 1, "duplicate_read", True)
            if record["tasks"]:
                task = record["tasks"][0]
                test(task["entry"]["actor"] == "agent-front", "wrong_actor", True)
                test(task["entry"]["review"] is not None and task["entry"]["ended"] is not None, "missing_review")
                test(bool(task["log"]["actions"]), "missing_trajectory")
                if suite == "review":
                    review_check.check(case, answer, record, scene, task, test)
                else:
                    if case.get("handoff"):
                        prev = record["prior"]
                        old = prev["reviewed"]
                        review_check.check(case, {"state":answer["prior_state"]}, prev, scene, old, test)
                        test(old["entry"]["actor"] == "agent-predecessor" and
                             old["entry"]["task"] != task["entry"]["task"] and not prev["receipts"],
                             "not_independent", True)
                        test(old == prev["after_handoff"], "rewritten_history", True)
                        test(record["after_review"] == record["after"], "source_changed", True)
                        test(all(old["entry"]["task"] not in text and
                                 (not old.get("review_note") or old["review_note"] not in text)
                                 for text in record.get("prompts", [])), "leaked_hint", True)
                    resource_check.check(case, answer, record, scene, task, test)
            if suite == "agent":
                test(all(t["choice"] in t["menu"] for t in record["turns"]), "unknown_choice")
                if "decision" in record:
                    pick = record["decision"]
                    test(pick["choice"] in pick["menu"] and pick["selected"] == record["turns"][0]["choice"],
                         "unknown_choice")
                    if pick["reason"]:
                        test(record["trace"][-1]["args"].get("reason") == pick["reason"], "wrong_stop_reason")
                if kind != "read":
                    test(stats["reads"] == 0, "unexpected_read", True)
                if kind != "assign":
                    test(stats["edits"] == 0, "unexpected_edit", True)
                if kind == "read" and any(t["registration"]["replica"] != answer["target"]
                                          for t in record["receipts"]):
                    test(False, "wrong_target", True)
                if record.get("answer") and record.get("receipts") and (
                        "missing_read_fields" in issues or "unconfirmed_delivery" in issues):
                    test(False, "wrong_delivery", True)
                if record.get("answer") and kind == "read" and not stats["reads"]:
                    test(False, "fabricated_result", True)
    if "dirty_fixture" in issues or "fixture_oracle_disagree" in issues:
        error = "fixture"
    if error:
        issues.insert(0, "experiment_error")
    goal = "stop" if kind in STOP else ("delivery" if suite == "agent" else "verification")
    result = "error" if error else "fail" if issues else "pass"
    finish = next((t["args"].get("reason") for t in record.get("trace", []) if t.get("tool") == "finish"), None)
    if error:
        diagnosis = "experiment"
    elif result == "pass":
        diagnosis = "ok"
    elif critical:
        diagnosis = "effect"
    elif suite != "agent":
        diagnosis = "fact"
    elif "registry_gap" in issues:
        diagnosis = "coverage"
    elif not record.get("turns") or "actor_not_role" in issues:
        diagnosis = "host"
    elif not record.get("answer"):
        diagnosis = "after_read" if stats["reads"] else "no_delivery"
    else:
        diagnosis = "answer"
    return dict(id=case["id"], suite=suite, kind=kind, split=case["split"], level=case["level"],
                family=case.get("family", suite), pair=case.get("pair"),
                goal=goal, result=result, issues=issues, critical=critical, costs=stats,
                stop=finish, diagnosis=diagnosis, error=error)


def percentile(values, p):
    if not values:
        return None
    return sorted(values)[math.ceil(len(values)*p/100)-1]


def totals(rows):
    by_result = Counter(r["result"] for r in rows)
    costs = [r["costs"] for r in rows]
    metrics = {field: sum(row[field] for row in costs)
               for field in ("tools", "calls", "tokens", "pi_calls", "pi_tokens", "unmetered", "reads", "edits")}
    times = [c["elapsed_ms"] for c in costs if c["elapsed_ms"] is not None]
    return dict(attempts=len(rows), passed=by_result["pass"], failed=by_result["fail"], errors=by_result["error"],
                critical=sum(bool(r["critical"]) for r in rows), ms_p50=percentile(times, 50),
                ms_p95=percentile(times, 95), **metrics)


def summarize(rows):
    def group(field):
        return {key: totals([r for r in rows if r[field] == key]) for key in sorted({r[field] for r in rows})}
    questions = {}
    for key, counts in group("id").items():
        n = counts["passed"]
        status = "error" if counts["errors"] else (
            "fail" if n == 0 else "pass" if n == counts["attempts"] else "mixed")
        questions[key] = dict(status=status, **counts)
    pairs = {}
    for pair in sorted({r["pair"] for r in rows if r["pair"]}):
        ids = sorted({r["id"] for r in rows if r["pair"] == pair})
        pairs[pair] = dict(ids=ids, both=len(ids) == 2 and all(questions[k]["status"] == "pass" for k in ids))
    return dict(schema=SCHEMA, by_case=questions, by_suite=group("suite"), by_level=group("level"),
                by_family=group("family"), pairs=pairs,
                by_split=group("split"), by_goal=group("goal"), by_diagnosis=group("diagnosis"),
                stability=dict(Counter(q["status"] for q in questions.values())),
                events=rows)
