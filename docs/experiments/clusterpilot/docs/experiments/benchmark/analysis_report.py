"""Build a compact, reproducible comparison from sealed batches. No model calls."""
import argparse
from pathlib import Path

from compare import compare
import grading
import protocol as p

HERE = Path(__file__).resolve().parent


def front(rows):
    stops = [r for r in rows if r["goal"] == "stop"]
    deliveries = [r for r in rows if r["goal"] == "delivery"]
    scores = grading.summarize(rows)
    pairs = scores["pairs"]
    complete = [q for q in pairs.values() if len(q["ids"]) == 2]
    stop_stages = {}
    for label,has_turn in (("program",False),("after_choice",True)):
        stage = [r for r in stops if bool(r["costs"]["calls"])==has_turn]
        stop_stages[label] = grading.totals(stage)
    return {
        "attempts": len(rows),
        "questions": len(set(r["id"] for r in rows)),
        "delivered": sum(r["result"] == "pass" for r in deliveries),
        "required_delivery": len(deliveries),
        "stopped_with_reason": sum(r["result"] == "pass" for r in stops),
        "required_stop": len(stops),
        "quiet": sum(not r["costs"]["reads"] and not r["costs"]["edits"] and not r["error"] for r in stops),
        "extra_reads": sum(r["costs"]["reads"] for r in stops),
        "extra_edits": sum(r["costs"]["edits"] for r in stops),
        "missed_before_model": sum(r["diagnosis"] == "host" and not r["costs"]["calls"] for r in deliveries),
        "wrong_menu": sum("actor_not_role" in r["issues"] for r in deliveries),
        "registry_gap": sum("registry_gap" in r["issues"] for r in deliveries),
        "failed_after_read": sum(r["diagnosis"] == "after_read" for r in deliveries),
        "pairs_both_correct": sum(t["both"] for t in complete),
        "pairs": len(complete),
        "stop_stages": stop_stages,
        "critical_ids": sorted({r["id"] for r in rows if r["critical"]}),
        "missed_delivery_ids": sorted({r["id"] for r in deliveries if r["result"] != "pass"}),
        "reason_ids": sorted({r["id"] for r in stops if not r["critical"] and r["result"] == "fail"}),
        "stability": scores["stability"],
        "by_decision": {key: grading.totals([r for r in rows if r["kind"]==key]) for key in
                        sorted({e["kind"] for e in rows})},
        "costs": grading.totals(rows),
    }


def comparison(batches, left, right):
    delta = compare(batches[left], batches[right])
    p.check(not delta["incompatible"] and not delta["errors"] and
            not delta["changed"] and not delta["added"] and not delta["removed"], "不可比的组")
    return dict(base=left, new=right, groups={k:v for k,v in delta["groups"].items() if v and k!="stable_pass"},
                stable_pass=len(delta["groups"]["stable_pass"]), costs=delta["costs"], gate=delta["gate"])


def attempts(run):
    fields = ("id", "attempt", "result", "critical", "issues", "stop")
    return [[r[k] for k in fields] for r in run["metrics"]["events"] if r["suite"]=="agent"]


def outcomes(run):
    return [{k:v for k,v in row.items() if k!="costs"} for row in run["metrics"]["events"]]


def case_table(run, field):
    rows = run["metrics"]["by_case"]
    table = {}
    for c in run["bank"]["cases"]:
        key = c.get(field,c["suite"])
        bucket = table.setdefault(key,dict(count=0, passed=0, not_passed=[], critical=[]))
        bucket["count"] += 1
        score=rows[c["id"]]
        if score["status"] == "pass":
            bucket["passed"] += 1
        else:
            bucket["not_passed"].append(c["id"])
        if score["critical"]:
            bucket["critical"].append(c["id"])
    return table


def first_exposure(data, bank, plan, version):
    # A reserve case stays a regression case after its first use. Count only
    # additions in each edition, even when the bank keeps its original label.
    additions=set(plan.get("new",bank["answers"]))
    fresh=[c["id"] for c in bank["cases"] if c["split"]=="reserve" and c["id"] in additions]
    declared=plan.get("ordered_reserve_ids",plan.get("unseen",fresh))
    p.check(fresh==declared, "留出题与计划不符 "+version)
    before={key for run in data.values() if run["protocol"]["started"]<plan["declared"]
            for key in run["protocol"]["questions"]}
    p.check(not before.intersection(fresh), "留出题进入了先前的批次 "+version)
    return fresh


def option_analysis(a, b):
    """Verify that the order was really reversed when displayed, not just requested."""
    offered = differences = accepted = deferred = declined = 0
    drift = []
    for row in a["metrics"]["events"]:
        key,n = row["id"],row["attempt"]
        left, right = [p.read(p.directory(d["tag"])/"raw"/(key+"-"+str(n)+".json")) for d in (a,b)]
        p.check(("decision" in left)==("decision" in right), "提供意图选项的范围不一致")
        if "decision" not in left:
            continue
        x,y = left["decision"],right["decision"]
        p.check(x["menu"] == y["menu"][::-1] and left["prompts"][0]==right["prompts"][0],
                "意图菜单没有严格倒序或首轮提示不一致")
        offered += 1
        if x["choice"] != y["choice"]:
            differences += 1
            drift.append([key,n])
        accepted += int(x["reason"] is None)
        deferred += int(x["reason"]=="unclear_target")
        declined += int(x["reason"]=="read_declined")
    return dict(offered=offered, acted=accepted, unclear=deferred, wait_or_cancel=declined,
                choice_changed=differences,changed=drift, same_marks=attempts(a)==attempts(b))


def plan_check(data, base, version):
    plan = p.read(HERE/("plan-"+version+".json"))
    bank = data[base]["bank"]
    p.check(plan["bank"] == p.fingerprint(bank), "题面与预先冻结版本不符")
    questions = p.case_hashes(bank)
    if version=="v3-recheck":
        p.check(plan["bank"] == p.fingerprint(data["current-v3"]["bank"]), "复验改变题库")
        for tag in plan["scheduled"]:
            p.check(data[tag]["protocol"]["binary"]["pilot"]==plan["binary"]["pilot"],"复验二进制不同")
        scheduled=plan["scheduled"]
    elif version != "v1":
        previous = data["baseline-v1" if version=="v2" else "baseline-v2"]["bank"]
        p.check(plan["original"] == p.fingerprint(previous), "旧题版本不符")
        p.check(set(plan["new"]) == set(questions)-set(previous["answers"]) and
                all(questions[k]==v for k,v in p.case_hashes(previous).items()), "旧题改变或增量题不符")
    if version=="v3":
        scheduled = plan["scheduled"]
    elif version!="v3-recheck":
        scheduled = {prefix+"-"+version: ("full" if prefix=="baseline" else "agent",method)
                     for prefix,method in [("baseline","standard"),("front","standard"),
                                           ("prompt","intent-prompt"),("guard","intent-check")]}
    for tag,(scope,method) in scheduled.items():
        protocol = p.read(p.directory(tag)/"protocol.json")
        subset = bank if scope=="full" else p.subset(bank,"full",scope)
        p.check(protocol["source"] == plan["sources"] and protocol["variant"] == method and
                protocol["repeat"] == 3 and protocol["started"] >= plan["declared"] and
                data[tag]["finish"]["source_unchanged"] and data[tag]["bank"] == subset,
                "运行条件与预登记不符 " + tag)
    if version!="v3-recheck":
        return first_exposure(data,bank,plan,version)


def report():
    from study import verify
    names = ["calibration-01","dry-coverage","development-v1","pages-a1","pages-b","pages-a2"]
    for version in ("v1","v2"):
        names.extend([prefix+"-"+version for prefix in ("baseline","front","prompt","guard")])
    names.extend(["journey-pilot", "journey-control", "current-v3", "front-v3", "neutral-v3",
                  "options-v3", "reverse-v3", "quick-v3", "quick-confirm","reference-v3","control-v3",
                  "plain-v3","coverage-before","coverage-after"])
    data = {tag:p.load_run(tag, rescore=False) for tag in names}
    output = dict(attempts=sum(d["finish"]["attempts"] for d in data.values()), batches=len(names),
                  original_seals={tag:p.sha(p.directory(tag)/"evidence.sha256") for tag in names},
                  plans={v:p.sha(HERE/("plan-"+v+".json")) for v in ("v1","v2","v3","v3-recheck")},
                  summaries={}, controls={}, paired=[], initial_reserve={})
    for tag,run in data.items():
        rows = run["metrics"]["events"]
        output["summaries"][tag] = dict(questions=len(run["bank"]["cases"]), attempts=len(rows),
                                        status=run["metrics"]["stability"], costs=grading.totals(rows))
        if tag.startswith(("front-","prompt-","guard-","baseline-","current-","neutral-","options-","reverse-",
                           "reference-","control-","plain-")):
            agent = [r for r in rows if r["suite"]=="agent"]
            output["controls"][tag] = dict(all=front(agent))
            if tag.endswith("-v2"):
                output["controls"][tag]["ports"] = front([r for r in agent if r["id"].startswith("T")])
                output["controls"][tag]["previous"] = front([r for r in agent if not r["id"].startswith("T")])
            if tag.endswith("-v3"):
                output["controls"][tag]["film"] = front([r for r in agent if r["id"].startswith("Z")])
                output["controls"][tag]["handoff"] = front([r for r in agent if r["id"].startswith("J")])
    output["total_recorded"]={key:sum(run["costs"][key] for run in output["summaries"].values())
                              for key in ("calls","tokens","pi_calls","pi_tokens","unmetered","errors")}
    for version in ("v1","v2","v3"):
        left = "current-v3" if version=="v3" else "baseline-"+version
        output["initial_reserve"][version]=plan_check(data, left, version)
        for prefix in (() if version=="v3" else ("prompt","guard")):
            output["paired"].append(comparison(data, "front-"+version, prefix+"-"+version))
        output["controls"][left]["same_as_front_repeat"] = attempts(data[left]) == attempts(data["front-"+version])
    plan_check(data,"reference-v3","v3-recheck")
    reference=data["reference-v3"]
    output["reference"] = dict(tag=reference["tag"], by_family=case_table(reference,"family"),
        by_level=case_table(reference,"level"), by_split=case_table(reference,"split"),
        same_outcomes_as_first_full=outcomes(reference)==outcomes(data["current-v3"]))
    output["controls"]["reference-v3"]["same_as_front_repeat"] = attempts(data["reference-v3"]) == attempts(data["control-v3"])
    output["option_order"] = option_analysis(data["options-v3"],data["reverse-v3"])
    output["different_build_checks"]=[]
    for left,right in [("current-v3","reference-v3"),("front-v3","control-v3"),("neutral-v3","plain-v3"),
                       ("front-v3","options-v3"),("front-v3","reverse-v3")]:
        rejected=compare(data[left],data[right])
        p.check(rejected["gate"]==2 and "binary" in rejected["incompatible"], "不应跨构建判断改动")
        output["different_build_checks"].append(dict(left=left,right=right,gate=2,
                reason=rejected["incompatible"],same_agent_outcomes=attempts(data[left])==attempts(data[right])))
    coverage=p.read(HERE/"studies/coverage.json")
    output["plans"]["coverage"]=p.sha(HERE/"studies/coverage.json")
    verify(coverage,{tag:data[tag] for tag in coverage["runs"]})
    for left,right in [("pages-a1","pages-a2"),("pages-a1","pages-b"),("pages-b","pages-a2"),
                       ("quick-v3","quick-confirm"),("coverage-before","coverage-after"),
                       *p.read(HERE/"plan-v3-recheck.json")["same_build_contrasts"]]:
        output["paired"].append(comparison(data,left,right))
    active = data["current-v3"]
    rows = active["metrics"]["events"]
    output["coverage"] = active["metrics"]["by_family"]
    output["difficulty"] = active["metrics"]["by_level"]
    output["pi"] = {key:grading.totals([row for row in rows if row["id"]==key]) for key in
                    ("P12","P13","P14","P15","P16","J01","J02","J03","J04")}
    output["revised"] = {tag:[
        dict(id=e["id"], attempt=e["attempt"], before=e["before"]["result"], after=e["after"]["result"],
             before_issues=e["before"]["issues"], after_issues=e["after"]["issues"])
        for e in run["revision"]["changed"]] for tag,run in data.items()
        if run.get("revision") and run["revision"]["changed"]}
    output["extremes"] = {}
    for c in active["bank"]["cases"]:
        if c["id"] not in ("K31","K32","K33","K34","K37","K38","K39","K40","K43","K44","K58","K59",
                            "K60","K61","K62"):
            continue
        samples = []
        for n in range(1,4):
            r=p.read(p.evidence_path(p.directory(active["tag"]),c,n))
            samples.append(dict(pages=len(r["trace"]), query_us=sum(row["us"] for row in r["trace"]),
                                scanned=sum(row["value"]["scans"] for row in r["trace"]),
                                returned=sum(len(row["value"]["links"]) for row in r["trace"]),
                                decision=r["trace"][-1]["value"].get("decision"), build_us=r["init"]["build_us"]))
        output["extremes"][c["id"]]=samples
    return output


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--check",action="store_true")
    args=parser.parse_args()
    file=HERE/"findings.json"
    values=report()
    if args.check:
        p.check(values==p.read(file), "结论与原件不符")
    else:
        p.write(file, values)
    print(values["batches"], "批次",values["attempts"],"次尝试")
    for key in ("front-v2","guard-v2","prompt-v2","front-v3","neutral-v3","control-v3","plain-v3","options-v3","reverse-v3"):
        print(key,{k:v for k,v in values["controls"][key]["all"].items() if isinstance(v,int)})
