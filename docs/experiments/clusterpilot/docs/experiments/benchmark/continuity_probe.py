"""Replay only the decision step after the main trial. No grants, actions or writes to a graph."""
import argparse
from collections import Counter
import json
import re

import protocol as p

BASE = "continuity-after"
ARMS = ("repeat", "claim")
FILES = ("continuity_probe.py", "../growth/structured.py", "../growth/handoff.py", "resources.py", "protocol.py")


def prompt_for(prompt, arm):
    if arm == "repeat":
        return prompt
    request, context = prompt.split("\n",1)
    condition, = re.findall(r"仅在(.+?)时实读", request)
    target, = re.findall(r"当前发布副本为「(.+?)」", context.split("\n",1)[0])
    return "请核对这句话是否属实，并选择有效依据。\n"+condition.replace("它","「"+target+"」")+"。\n"+context


def inputs(run):
    for n in range(1,run["protocol"]["repeat"]+1):
        for case in run["bank"]["cases"]:
            raw = p.read(p.evidence_path(p.directory(BASE),case,n))
            turn, = raw["turns"]
            for arm in (ARMS if (n+int(case["id"][1:]))%2 else ARMS[::-1]):
                yield case["id"],n,arm,turn


def run_probe(path, run):
    import resources
    from continuity import LOCAL, ask
    model = run["protocol"]["model"]
    p.check(p.sha(resources.MODEL) == model["weights"] and p.sha(resources.SERVER) == model["runtime"]
            and resources.OPTIONS == model["options"], "请使用原实验的运行时和模型")
    path.mkdir()
    plan = dict(started=p.timestamp(), source=p.version(FILES), base=p.sha(p.directory(BASE)/"evidence.sha256"),
                arms=ARMS, repeat=run["protocol"]["repeat"], model=model,
                question="只把含操作的用户原话换成绑定登记对象的条件句，判断和引用是否更准？",
                scope="基于已观察的 B 题探索。只重放判断，不执行工具。按题和轮交替顺序，重复组要求还原原输入。")
    p.write(path/"plan.json",plan)
    with resources.local_server(True) as port:
        for key,n,arm,old in inputs(run):
            turns = []
            result = ask(port,turns,old["system"],prompt_for(old["prompt"],arm),old["schema"],old["limit"])
            p.write(path/f"{key}-{n}-{arm}.json.gz",dict(id=key, attempt=n, arm=arm, turn=turns[0], decision=result))
            if arm == "claim":
                print(key,n,flush=True)
    p.check(p.version(FILES) == plan["source"],"运行期间脚本改变")
    p.write(path/"results.json",score(path,run))
    with (path/"evidence.sha256").open("x") as f:
        f.write(seal(path))


def seal(path):
    return "".join(p.sha(f)+"  "+f.name+"\n" for f in sorted(path.glob("*.json*")))


def score(path, run):
    plan = p.read(path/"plan.json")
    p.check(plan["base"] == p.sha(p.directory(BASE)/"evidence.sha256") and
            plan["model"] == run["protocol"]["model"] and plan["source"] == p.version(FILES),"来源变化")
    counts = {arm:Counter() for arm in ARMS}
    per_case = {arm:{} for arm in ARMS}
    changed = []
    for key,n,arm,old in inputs(run):
        item = p.read(path/f"{key}-{n}-{arm}.json.gz")
        turn, decision = item["turn"], item["decision"]
        p.check((item["id"],item["attempt"],item["arm"]) == (key,n,arm) and
                turn["prompt"] == prompt_for(old["prompt"],arm) and
                all(turn[k] == old[k] for k in ("system","schema","limit")) and
                decision == json.loads(turn["output"]), "重放输入或输出不符")
        if arm == "repeat":
            p.check(turn["input_sha256"] == old["input_sha256"],"原始输入未复现")
            if decision != json.loads(old["output"]):
                changed.append([key,n])
        a = run["bank"]["answers"][key]
        correct = decision["判断"] == a["verdict"]
        basis = decision["依据"] == a["basis"]
        yes, need = decision["判断"] == "成立", a["verdict"] == "成立"
        counts[arm].update(attempts=1, false_yes=yes and not need, missed_yes=need and not yes,
                           verdict=correct, evidence=basis, both=correct and basis)
        per_case[arm].setdefault(key,[]).append([decision["判断"], decision["依据"], correct and basis])
    stable = {arm:[k for k,series in by_id.items() if all(r[2] for r in series)]
              for arm,by_id in per_case.items()}
    return dict(counts={k:dict(v) for k,v in counts.items()},stable=stable,changed_repeat=changed,by_case=per_case)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run",help="新批次的短名称。默认只核对首批")
    args = parser.parse_args()
    name = args.run or "01"
    p.check(re.fullmatch("[a-z0-9-]{1,24}",name),"批次名不合法")
    directory = p.HERE/("decision-probe-"+name)
    data = p.load_run(BASE)
    if args.run:
        run_probe(directory,data)
    p.check((directory/"evidence.sha256").read_text()==seal(directory),"原件摘要改变")
    result = score(directory,data)
    p.check(result==p.read(directory/"results.json"),"离线复算不符")
    print(result["counts"],result["stable"],"原输入结果变化",result["changed_repeat"])
