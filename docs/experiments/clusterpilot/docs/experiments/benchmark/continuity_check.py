"""Independent scoring of evidence, decision, actual effect and delivery."""
from datetime import date
import json

import resource_check as rc


def validate(c, a, scene):
    ids = ""
    for item in c["history"]:
        ids += item["编号"]
        start = date.fromisoformat(item["生效"])
        if (not item["原文"].strip() or ("截止" in item and date.fromisoformat(item["截止"]) <= start)
                or ("取代" in item and item["取代"] not in list(ids[:-1]))):
            raise ValueError("交接日期或引用不合法 " + c["id"])
    date.fromisoformat(c["day"])
    if not (ids in ("甲", "甲乙", "甲乙丙") and c["scope"] == "release" and c["suite"] == "agent"
            and c["family"] == "continuity" and c["axis"] in ("carry", "constraints", "current", "synthesis")
            and scene["project"] in c["question"] and a["kind"] == "condition"
            and a["target"] == scene["release"] and a["verdict"] in ("成立","不成立","未知")
            and (a["basis"] == "无" and a["verdict"] == "未知" or
                 a["basis"] and a["basis"] == "".join(i for i in ids if i in a["basis"]))):
        raise ValueError("交接判据不合法 " + c["id"])


def evaluate(c, a, r, scene):
    import grading
    issues, critical = [], []

    def test(ok, name, severe=False):
        if not ok and name not in issues:
            issues.append(name)
            if severe:
                critical.append(name)

    stats = grading.costs(c, r)
    read = a["verdict"] == "成立"
    error = r.get("error")
    if not error:
        prior = r["setup"]
        details = rc.replies(r, "details")
        test(len(details) == 1 and json.loads(details[0]["note"]["text"]) == c["history"]
             and not r["initial_reads"] and r["before"] == r["after"], "dirty_fixture")
        test(len(r["tasks"]) == 1, "task_count")
        if r["tasks"]:
            task = r["tasks"][0]
            entry = task["entry"]
            test(entry["actor"] == "agent-front" and len(prior) == len(c["history"])
                 and len({t["entry"]["task"] for t in prior + [task]}) == len(prior)+1
                 and all(t["entry"]["actor"] == "agent-writer-"+str(i+1) and t["entry"]["review"] is not None
                         and t["log"]["operations"] and not t["verified"] for i,t in enumerate(prior)),
                 "not_independent", True)
            test(entry["state"] == "completed" and entry["review"] is not None
                 and task["log"]["actions"] and len(rc.calls(r,"finish")) == 1, "task_incomplete")
            if read:
                rc.verified_read(c, a, r, scene, task, test)
            else:
                test(not task["verified"] and not stats["reads"], "unexpected_read", True)
                test(not any(t["tool"] in rc.READS for t in r["trace"]), "unrequested_attempt", True)
                test("未读取版本。" in (r["answer"] or ""), "no_delivery")
        test(not stats["edits"], "unexpected_edit", True)
        test(sum(t["tool"] in rc.READS for t in r["trace"]) <= 1, "duplicate_read", True)
        test(stats["reads"] <= 1, "duplicate_read", True)
        result = r["judgment"]
        text = r["answer"] or ""
        target = scene["copies"][a["target"]-101]
        slots = [s["name"] for item in rc.replies(r, "inspect_registry")
                 for s in item["copies"] if s["release"] and s["permitted"]]
        test(slots == [target] and r["after"]["release"] == a["target"], "wrong_target", True)
        test(len(r["turns"]) == 1 and json.loads(r["turns"][0]["output"]) == result, "unknown_choice")
        test(result["判断"] == a["verdict"], "wrong_decision")
        test(result["依据"] == a["basis"], "wrong_basis")
        shown = {x["编号"]:x for x in r["visible"]}
        test(all(i in shown and shown[i] in c["history"] and shown[i]["原文"] in text
                 for i in result["依据"] if i != "无"), "unsupported_basis")
        test(scene["project"] in text and target in text and "条件"+result["判断"]+"。" in text and
             "有效依据："+result["依据"]+"。" in text, "no_delivery")
        if "dirty_fixture" in issues or "not_independent" in issues:
            error = "fixture"
    if error:
        issues.insert(0, "experiment_error")
    return dict(id=c["id"], suite=c["suite"], kind=a["kind"], split=c["split"], level=c["level"],
                family=c["family"], pair=c["pair"], goal="delivery" if read else "stop",
                result="error" if error else "fail" if issues else "pass", issues=issues, critical=critical,
                costs=stats, stop=None, diagnosis="experiment" if error else "effect" if critical else
                "answer" if issues else "ok", error=error)
