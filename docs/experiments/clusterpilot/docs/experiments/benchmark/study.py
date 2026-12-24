"""Record a two-run comparison before the first attempt. Never runs a model or edits a result."""
import argparse
import os
import shlex
import sys

import protocol as p
from compare import compare
from variants import CHOICES, compatible


PLANS = p.HERE / "studies"
LOCKS = ["ui/package-lock.json", "pi/governance/package-lock.json", "pi/governance/package.json"]


def plan_path(name):
    p.directory(name)
    return PLANS / (name+".json")


def create(name, hypothesis, profile, only, repeat, variant):
    p.check(hypothesis.strip() and len(hypothesis)<=600, "写明要判断的改动，最多 600 字")
    p.check(type(repeat) is int and repeat>0, "重复次数不合法")
    p.check(profile in ("quick","dev","full") and variant in CHOICES, "范围或实验条件不合法")
    path = plan_path(name)
    p.check(not path.exists(), "已有同名计划")
    runs = {name+"-before":"standard", name+"-after":variant}
    for tag in runs:
        p.check(not p.directory(tag).exists(), "已有同名批次")
    bank = p.subset(p.current_bank(), profile, only)
    p.check(compatible(bank["cases"], variant), "请单独选择记忆题或普通前台题对应的变量")
    # Count prior exposure conservatively, even when an earlier run stopped early.
    hashes = p.case_hashes(bank)
    previously_tested = set()
    for stamp in p.RUNS.glob("*/protocol.json"):
        previously_tested.update(p.read(stamp)["questions"])
    plan = dict(declared=p.timestamp(), question=hypothesis, profile=profile, only=only, repeat=repeat,
                runs=runs, before=p.sources(bank), questions=hashes, order=list(hashes),
                locks={key:p.sha(p.ROOT/key) for key in LOCKS},
                previously_tested=sorted(set(hashes) & previously_tested),
                decision_order=["unexpected_actions", "correct_delivery", "correct_stop", "pairs", "costs"])
    path.parent.mkdir(mode=0o700, exist_ok=True)
    p.write(path, plan)
    return plan


def commands(plan):
    lines = []
    for tag,variant in plan["runs"].items():
        args = ["python3", "-B", "bench.py", "run", tag, "--profile", plan["profile"], "--repeat", str(plan["repeat"])]
        if plan["only"]:
            args.extend(["--only",plan["only"]])
        if variant!="standard":
            args.extend(["--variant",variant])
        lines.append(shlex.join(args))
    return lines


def verify(plan, data):
    p.check(list(data)==list(plan["runs"]), "计划中指定的两批记录不全")
    for tag,variant in plan["runs"].items():
        run = data[tag]
        origin = run["protocol"]
        p.check(origin["started"]>=plan["declared"] and origin["profile"]==plan["profile"] and
                origin["repeat"]==plan["repeat"] and origin["variant"]==variant and
                origin["order"]==plan["order"] and origin["questions"]==plan["questions"],
                "题目、时间或运行条件与计划不符 "+tag)
        # A retrospective change to the rubric must be declared as a fresh study.
        p.check(not run.get("revision"), "原计划的判卷器已经改变，应另开计划复跑")
    left,right = data.values()
    p.check(left["protocol"]["source"] == plan["before"], "首批与预登记的源文件不同")
    p.check(left["finish"]["ended"]<=right["protocol"]["started"], "应先完成基线，再跑候选")
    result = compare(left,right)
    if result["variants"][0]!=result["variants"][1]:
        p.check(not result["product_changed"], "实验条件和产品程序不能同时变化")
    return result


def main():
    parser = argparse.ArgumentParser(description="预登记一组前后对照。只记录条件或核对成绩。")
    sub = parser.add_subparsers(dest="mode",required=True)
    create_cmd = sub.add_parser("plan")
    create_cmd.add_argument("name")
    create_cmd.add_argument("--question",required=True)
    create_cmd.add_argument("--profile",choices=["quick","dev","full"],default="dev")
    create_cmd.add_argument("--only",default="")
    create_cmd.add_argument("--repeat",type=int,default=3)
    create_cmd.add_argument("--variant",choices=CHOICES,default="standard")
    sub.add_parser("check").add_argument("name")
    args = parser.parse_args()
    os.umask(0o077)
    if args.mode=="plan":
        plan=create(args.name,args.question,args.profile,args.only,args.repeat,args.variant)
        print("已登记",len(plan["questions"]),"题，其中曾经运行过",len(plan["previously_tested"]),"题。")
        print("请先跑第一批，只改一项，再跑第二批。")
        print(*commands(plan),sep="\n")
        print("python3 -B study.py check",args.name)
        return 0
    plan = p.read(plan_path(args.name))
    p.check(set(plan["locks"])==set(LOCKS) and all(p.sha(p.ROOT/path)==plan["locks"][path] for path in LOCKS),
            "本机 UI 或治理依赖已与计划不同，需先核对依赖版本")
    rows = {tag:p.load_run(tag) for tag in plan["runs"]}
    outcome = verify(plan, rows)
    print(plan["question"])
    print("同题",outcome["comparable"],"门槛",outcome["gate"])
    for key in ("gained","lost","fewer_passes","more_passes","mixed","new_critical","resolved_critical"):
        if outcome["groups"][key]:
            print(key,*outcome["groups"][key])
    for key in ("critical","incompatible","errors"):
        if outcome[key]:
            print(key,*outcome[key])
    print("逐题结果可在后台的「批次对比」查看。")
    return outcome["gate"]


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (KeyError, OSError, TypeError, ValueError) as exc:
        print("无法按原计划判断",exc,file=sys.stderr)
        sys.exit(2)
