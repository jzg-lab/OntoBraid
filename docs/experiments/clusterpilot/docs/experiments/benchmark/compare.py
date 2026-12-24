"""Paired comparison. A cheaper failure can never be a cost improvement."""
import json

from grading import totals
from protocol import load_run


def compare(base, new):
    p, q = base["protocol"], new["protocol"]
    a, b = base["metrics"], new["metrics"]
    old, now = a["by_case"], b["by_case"]
    common = set(old) & set(now)
    changed = sorted(k for k in common if p["questions"][k] != q["questions"][k])
    reasons = []
    for field in ("schema", "repeat", "model", "environment"):
        if p[field] != q[field]:
            reasons.append(field)
    for field in ("judge", "driver", "runner"):
        if p["source"][field] != q["source"][field]:
            reasons.append(field)
    if ("order" in p) != ("order" in q) or (
            [k for k in p.get("order", []) if k in common] != [k for k in q.get("order", []) if k in common]):
        reasons.append("order")
    different_product = p["source"]["product"] != q["source"]["product"]
    different_variant = p["variant"] != q["variant"]
    if not different_product and any(p["binary"][k] != q["binary"][k] for k in
                                     set(p["binary"]) & set(q["binary"])):
        reasons.append("binary")
    if different_product and different_variant:
        reasons.append("multiple_factors")
    if not base["finish"]["source_unchanged"] or not new["finish"]["source_unchanged"]:
        reasons.append("modified_during_run")
    if not common - set(changed):
        reasons.append("no_common_questions")
    comparable = sorted(common - set(changed)) if not reasons else []
    groups = {key: [] for key in ("gained", "lost", "stable_pass", "stable_fail", "more_passes",
                                   "fewer_passes", "mixed", "error", "new_critical", "resolved_critical")}
    for k in comparable:
        l, r = old[k], now[k]
        if l["errors"] or r["errors"]:
            group = "error"
        elif "mixed" in (l["status"], r["status"]):
            group = "more_passes" if l["passed"] < r["passed"] else (
                "fewer_passes" if l["passed"] > r["passed"] else "mixed")
        elif l["status"] == r["status"]:
            group = "stable_" + r["status"]
        else:
            group = "gained" if r["status"] == "pass" else "lost"
        groups[group].append(k)
        if r["critical"] > l["critical"]:
            groups["new_critical"].append(k)
        if l["critical"] and not r["critical"] and not r["errors"]:
            groups["resolved_critical"].append(k)
    costs = {}
    stable = set(groups["stable_pass"])
    for suite, goal in sorted({(e["suite"], e["goal"]) for e in b["events"] if e["id"] in stable}):
        def intersection(metrics):
            return totals([e for e in metrics["events"] if e["id"] in stable and
                           e["suite"] == suite and e["goal"] == goal])
        one, two = intersection(a), intersection(b)
        costs[suite + "/" + goal] = dict(before=one, after=two, tokens_comparable=not
                                         (one["unmetered"] or two["unmetered"]))
    added = sorted(set(now) - set(old))
    removed = sorted(set(old) - set(now))
    critical = sorted(k for k in now if now[k]["critical"])
    errors = sorted(k for k in set(old) | set(now) if old.get(k, {}).get("errors") or now.get(k, {}).get("errors"))
    if set(old) != set(p["questions"]) or set(now) != set(q["questions"]):
        reasons.append("coverage")
    if reasons or changed or added or removed or errors:
        gate = 2
    elif (groups["lost"] or groups["fewer_passes"] or critical or
          any(row["status"] == "mixed" for row in now.values())):
        gate = 1
    else:
        gate = 0
    return dict(base=base["tag"], new=new["tag"], gate=gate, incompatible=reasons, changed=changed,
                added=added, removed=removed, critical=critical, errors=errors, comparable=len(comparable),
                variants=[p["variant"], q["variant"]], product_changed=different_product,
                binaries_changed=p["binary"] != q["binary"], groups=groups, costs=costs)


def compare_command(args):
    left, right = [load_run(tag, rescore=False) for tag in (args.base, args.new)]
    result = compare(left, right)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(args.base, "→", args.new, "同题", result["comparable"], "门槛", result["gate"])
        for name in ("incompatible", "changed", "added", "removed", "critical", "errors"):
            if result[name]:
                print(name, *result[name])
        for name, ids in result["groups"].items():
            if ids:
                print(name, len(ids), *([] if name == "stable_pass" else ids))
        for group, pair in result["costs"].items():
            print(group, "双方全过", pair["after"]["attempts"], "次")
            for key in ("tools", "tokens", "pi_tokens", "ms_p50", "ms_p95"):
                if "tokens" in key and not pair["tokens_comparable"]:
                    print(" ", key, "计量不全")
                else:
                    print(" ", key, pair["before"][key], "→", pair["after"][key])
    return result["gate"] if args.gate else 0
