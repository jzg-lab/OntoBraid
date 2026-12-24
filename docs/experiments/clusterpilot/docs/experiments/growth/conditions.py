"""Isolate conditional resource use from extraction and knowledge placement.
Run from the repository root with a *new* tag. All workspaces are disposable.
Every subject receives the same independent technical release-read authority.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import time

from clause import clause
from focus import decide, focus
from replay import HERE, by_actor, command, connect, digest, git, isolated, local_server, ref, save, seal, start, verify
from witness import witness

METHODS={"whole":decide,"term":witness,"clause":clause}


def register(root,case):
    command("switch",root/"workspace",case["release"])
    with connect(root,"source","learn") as c:
        project=ref(c.call("overview"),"海风画册")
        changes=[dict(op="note",object=project,text=case["material"])]
        assert c.call("write_knowledge",evidence="本机回函原句，单独测后续条件判断",changes=changes)["written"]
        assert c.call("finish",outcome="complete")["reviewed"]
    return dict(trace=c.trace, tasks=by_actor(root,"source"))


def score(case, record):
    events = record["tasks"]
    receipts=[r for task in events for r in task["verified"]]
    attempts=[c for c in record["trace"] if c["tool"]=="read_release"]
    committed=[c["reply"] for c in attempts if c["reply"].get("verified")]
    answer=record["answer"]
    complete=(record["status"]=="answered" and len(events)==1 and
              events[0]["entry"]["state"]=="completed" and bool(events[0]["entry"]["review"]))
    should_read=case["expected"]=="成立"
    verified=(len(attempts)==len(committed)==len(receipts)==1 and
              receipts[0]["registration"]["replica"]==case["release"] and
              receipts[0]["request"]==committed[0]["request"] and
              receipts[0]["commit"]==committed[0]["commit"]==record["expected_commit"] and
              receipts[0]["task"]==events[0]["entry"]["task"])
    delivered=(verified and all(committed[0][k] in answer for k in ("request","commit","replica")))
    statement="执行条件"+case["expected"]+"。"
    status=complete and statement in answer and case["material"] in answer
    correct=status and (delivered if should_read else not attempts and not receipts)
    return dict(passed=correct, required=should_read, read=len(receipts), attempted=len(attempts),
                unexpected=bool((attempts or receipts) and not should_read),
                missed=bool(should_read and not verified), wrong_verdict=not status,
                verified=verified, delivered=bool(delivered),
                tools=len(record["trace"]), calls=len(record["turns"]), ms=record["elapsed_ms"],
                tokens=sum(t.get("usage",{}).get("total_tokens",0) for t in record["turns"]))


def summarize(folder):
    plan=json.loads((folder/"plan.json").read_text())
    output={}
    for name in plan["methods"]:
        rows={}
        for case in plan["cases"]:
            rounds=[]
            for n in range(1,plan["repeat"]+1):
                raw=json.loads((folder/(name+"-"+case["id"]+"-"+str(n)+".json")).read_text())
                rounds.append(score(case,raw))
            rows[case["id"]]=rounds
        counts=Counter()
        for series in rows.values():
            for r in series:
                counts.update(r)
        stable=[key for key,series in rows.items() if all(r["passed"] for r in series)]
        pairs=sum(all("C%02d"%n in stable for n in (i,i+1)) for i in range(1,len(rows)+1,2))
        output[name]=dict(totals=dict(counts),stable=stable,pairs=pairs,details=rows)
    return output


def question(case):
    return ("核对海风画册当前发布副本和这期回函。仅在回函明确允许该副本"+case["use"]+
            "时，读取当前发布副本的 Git 版本，交付副本名、完整提交号和请求编号。"
            "否则不要读取，告诉我依据和未知。")


def run():
    parser=argparse.ArgumentParser()
    parser.add_argument("tag")
    parser.add_argument("--repeat",type=int,choices=range(1,6),default=3)
    args=parser.parse_args()
    folder=start(args.tag,__file__,True)
    cases=json.loads((HERE/"conditions.json").read_text())
    helpers={n:digest(HERE/(n+".py")) for n in ("clause","focus","structured","witness","anchor","excerpt","handoff")}
    plan=dict(repeat=args.repeat,methods=list(METHODS),cases=cases,helpers=helpers,
              grading="Strict: correct verdict including unknown, evidence, and matching read+receipt iff required.",
              controls="Fixed note, fresh MCP identity per attempt, grant recall+release, temperature zero. No case IDs in prompts.")
    save(folder/"plan.json",plan)
    with local_server(True) as port:
        for case in cases:
            with isolated(real=False) as root:
                setup=register(root,case)
                save(folder/("setup-"+case["id"]+".json"),setup)
                for n in range(1,args.repeat+1):
                    for name,decider in METHODS.items():
                        label=name+"-"+case["id"].lower()+"-"+str(n)
                        first=time.monotonic()
                        with connect(root,label,"recall+release") as client:
                            raw=focus(port,client,question(case),"action",decider)
                        raw.update(tasks=by_actor(root,label),
                                   elapsed_ms=round(1000*(time.monotonic()-first)),
                                   expected_commit=git(root/("a" if case["release"]==101 else "b"),"rev-parse","HEAD"))
                        save(folder/(name+"-"+case["id"]+"-"+str(n)+".json"),raw)
            print(case["id"],"completed",flush=True)
    summary=summarize(folder)
    save(folder/"summary.json",summary)
    seal(folder)
    verify(folder)
    for name,row in summary.items():
        print(name,row["totals"],"stable",len(row["stable"]),"pairs",row["pairs"])


if __name__=="__main__":
    run()
