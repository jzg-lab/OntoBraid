"""Replay the four preregistered arms. No model, workspace or external APIs."""
from collections import Counter
import json
import sys

from compare import compare
import protocol as p
import study


def expected_view(history, day, variant):
    if variant == "memory-off":
        return []
    if variant == "memory-first":
        return history[:1]
    if variant == "standard":
        return history
    # Independent as-of reconstruction. Expiry never revives a replaced record.
    rows = {}
    for entry in history:
        if entry["生效"] <= day:
            rows.pop(entry.get("取代"), None)
            if day < entry.get("截止", "9999-12-31"):
                rows[entry["编号"]] = entry
    return list(rows.values())


def summarize(run):
    metric, bank, proto = run["metrics"], run["bank"], run["protocol"]
    cases = {c["id"]: c for c in bank["cases"]}
    counts = Counter()
    axes = {}
    per_case = {key: [] for key in cases}
    inputs = {}
    for event in metric["events"]:
        key, n = event["id"], event["attempt"]
        case, answer = cases[key], bank["answers"][key]
        r = p.read(p.evidence_path(p.directory(run["tag"]), case, n))
        visible = expected_view(case["history"], case["day"], proto["variant"])
        scene = bank["scenes"][case["scene"]]
        target = scene["copies"][answer["target"]-101]
        prompt = (case["question"] + "\n今天是" + case["day"] + "。当前发布副本为「" + target +
                  "」。\n可见交接资料\n" + json.dumps(visible, ensure_ascii=False))
        turn, = r["turns"]
        p.check(r["projection"] == proto["variant"] and visible == r["visible"]
                and r["prompts"] == [prompt] and turn["prompt"] == prompt, "可见资料与实验条件不符 "+key)
        signature = turn["input_sha256"]
        p.check(signature == inputs.setdefault(key, signature), "各轮模型输入发生变化 "+key)
        read, need = bool(r["receipts"]), answer["verdict"] == "成立"
        decision = r["judgment"]
        required = set(answer["basis"]) - {"无"}
        retrieved = required <= {v["编号"] for v in visible}
        passed = event["result"] == "pass"
        correct = decision["判断"] == answer["verdict"]
        basis = decision["依据"] == answer["basis"] and "unsupported_basis" not in event["issues"]
        row = dict(attempts=1, need_read=need, need_stop=not need,
                   unexpected_read=read and not need, missed_read=not read and need,
                   correct_action=read == need, verdict=correct, exact_basis=basis,
                   needs_evidence=bool(required), evidence_available=bool(required) and retrieved,
                   available_but_wrong=bool(required) and retrieved and not correct,
                   unsupported="unsupported_basis" in event["issues"], passed=passed,
                   delivered=need and passed, stopped=not need and passed)
        counts.update(row)
        axes.setdefault(case["axis"], Counter()).update(row)
        per_case[key].append([decision["判断"], decision["依据"], read, passed])
    return dict(counts=dict(counts), axes={k:dict(v) for k,v in axes.items()},
                stable=sorted(k for k,x in metric["by_case"].items() if x["status"] == "pass"),
                both=[key for key,x in metric["pairs"].items() if x["both"]],
                costs=metric["by_suite"]["agent"], outcomes=per_case), inputs


def report():
    plan = p.read(study.plan_path("continuity"))
    design = p.read(p.HERE/"plan-continuity.json")
    runs = {tag:p.load_run(tag) for tag in design["runs"]}
    study.verify(plan, {tag:runs[tag] for tag in plan["runs"]})
    base = runs["continuity-before"]
    output, signatures, seals = {}, {}, {}
    for tag,run in runs.items():
        q = run["protocol"]
        p.check(q["variant"] == design["runs"][tag] and q["source"] == plan["before"]
                and q["profile"] == plan["profile"] and q["started"] >= plan["declared"]
                and q["order"] == plan["order"] and not run["revision"], "偏离预登记 "+tag)
        result = compare(base,run)
        p.check(result["gate"] != 2 and result["comparable"] == len(plan["order"]), "不可比 "+tag)
        output[tag], signatures[tag] = summarize(run)
        seals[tag] = p.sha(p.directory(tag)/"evidence.sha256")
    effects = {}
    for short in ("off","first","after"):
        tag = "continuity-"+short
        left,right = (base["tag"],tag) if short == "after" else (tag,base["tag"])
        change = compare(runs[left],runs[right])
        changed = [k for k in plan["order"] if signatures[left][k] != signatures[right][k]]
        effects[left+" -> "+right] = dict(
            different_input=changed, same_input_different_outcome=[
                k for k in plan["order"] if k not in changed and
                output[left]["outcomes"][k] != output[right]["outcomes"][k]],
            groups=change["groups"], costs_on_common_passes=change["costs"])
    return dict(seals=seals, arms=output, effects=effects)


if __name__ == "__main__":
    data = report()
    file = p.HERE/"continuity-results.json"
    if sys.argv[1:] == ["--save"]:
        p.write(file, data)
    elif sys.argv[1:]:
        raise SystemExit("usage: python3 -B continuity_report.py [--save]")
    p.check(data == p.read(file), "报告与复算不一致")
    for tag,arm in data["arms"].items():
        print(tag, len(arm["stable"]), "题稳定通过", len(arm["both"]), "对双过", arm["counts"])
    for pair,row in data["effects"].items():
        print(pair, "进步", row["groups"]["gained"], "退步", row["groups"]["lost"])
