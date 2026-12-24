"""Remote model crossover on frozen synthetic B tasks only. No raw replies or keys on disk."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import getpass
import itertools
import json
import os
from pathlib import Path
import re
import sys
import time
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[1]/"cognition")]
import protocol as p
import resources
import continuity
import grading
from fixtures import portable
from provider import HOST, RemoteError, transport

FROZEN = "fb4f79eef9f5c275d56acaff26aeea809b596a78dfe2c86a2769e4aeb45e24cb"
MODELS = {"1214":"deepseek-v4.1-flash-1214", "1017":"deepseek-v4.1-flash-1017",
          "pro":"deepseek-v4-pro-0813", "0731":"deepseek-v4-flash-0731"}
ARMS = {"full":"standard", "dated":"memory-current", "brief":"memory-current"}
FORMAT = ('仅返回 JSON 对象，恰含“判断”和“依据”两个字段，值都是字符串。'
          '判断只能是成立、不成立、未知。依据按甲乙丙的顺序拼接编号，不加分隔符，没有选无。')
GUIDE = ("按当前任务使用记忆。先锁定登记中的对象，再找支撑或阻止本次操作的原句。"
         "偏好不等于许可。逐项核对请求的必要条件，缺少其中一项就不能确认成立。"
         "区分已明确否定与材料不足。有分歧但没有明确取代关系时保留未知。"
         "给后来的助手留下足以复核的最小完整依据，跨条推断要带上各条原文的编号。")
CONFIG = dict(temperature=0, thinking={"type":"disabled"}, max_tokens=220,
              response_format={"type":"json_object"})
WORKERS = 10


def project(question, day, target, visible, arm):
    if arm == "brief":
        # Compact, lossless source excerpts, with identity resolved against the live registry.
        return ("任务\n"+question+"\n本次登记\n"+day+"，发布副本「"+target+"」。\n有效交接原句\n"+
                ("\n".join(row["编号"]+"　"+row["原文"] for row in visible) or "无"))
    return (question+"\n今天是"+day+"。当前发布副本为「"+target+"」。\n可见交接资料\n"
            +json.dumps(visible,ensure_ascii=False))


def messages(question, day, target, history, arm):
    visible = continuity.project_history(history,day,ARMS[arm])
    prompt = project(question,day,target,visible,arm)
    system = continuity.SYSTEM + (GUIDE if arm=="brief" else "") + FORMAT
    return [dict(role="system",content=system),dict(role="user",content=prompt)]


def parse(raw):
    obj = json.loads(raw, object_pairs_hook=p._unique)
    if not isinstance(obj,dict) or set(obj)!=set(continuity.OPTIONS) or any(
            v not in continuity.OPTIONS[k] for k,v in obj.items()):
        raise ValueError("invalid choice")
    return obj


def query(send, model, msgs, turn):
    body = dict(CONFIG, model=model, messages=msgs)
    turn.update(system=msgs[0]["content"],prompt=msgs[1]["content"],input_sha256=p.fingerprint(body),usage={})
    start = time.monotonic()
    try:
        data = send(body)
        label = data.get("model","")
        turn["served"] = label if label in MODELS.values() else "unconfirmed"
        usage = data.get("usage") or {}
        turn["usage"] = {k:usage[k] for k in ("prompt_tokens","completion_tokens","total_tokens")
                         if type(usage.get(k)) is int}
        item = data["choices"][0]
        turn["stop"] = item.get("finish_reason") == "stop"
        if not turn["stop"]:
            raise ValueError("incomplete")
        value = parse(item["message"]["content"])
        turn["output"] = json.dumps(value,ensure_ascii=False)
        return value
    finally:
        turn["ms"] = round((time.monotonic()-start)*1000)


def dispatch(context, turns, system, prompt, schema, limit):
    # Reject unexpected local content before any outbound request. No answers or IDs.
    send, model, arm, question, day, target, history = context
    original = messages(question,day,target,history, "full" if arm=="full" else "dated")
    p.check(prompt == original[1]["content"] and system == continuity.SYSTEM and not turns
            and schema == continuity.SCHEMA and limit==160,"unexpected input")
    turn = {}
    turns.append(turn)
    return query(send,model,messages(question,day,target,history,arm),turn)


def fingerprint(bank):
    src = p.sources(bank)
    src["runner"] = p.fingerprint([src["runner"],p.version(["transfer/trial.py","../cognition/provider.py"])])
    return src


def one(send, folder, case, scene, model, arm, n):
    r = dict(id=case["id"],attempt=n,started=p.timestamp(),method=arm)
    start = time.monotonic()
    try:
        context = (send,model,arm,case["question"],case["day"],scene["copies"][scene["release"]-101],case["history"])
        with resources.sandbox() as cache:
            resources.run(cache,case,scene,r,context,ARMS[arm])
    except RemoteError as e:
        r["error"] = str(e) if re.fullmatch("HTTP [0-9]{3}",str(e)) else "transport"
    except Exception as e:
        r["error"] = type(e).__name__
    r["wall_ms"] = round(1000*(time.monotonic()-start))
    p.write(p.evidence_path(folder,case,n),portable(r))
    return r.get("error")


def prepare(tag, bank, origin, model, arm, repeat):
    folder = p.directory(tag)
    folder.mkdir()
    (folder/"raw").mkdir()
    q = dict(origin, started=p.timestamp(),source=fingerprint(bank),variant=ARMS[arm],method=arm,repeat=repeat,
             model=dict(requested=model,host=HOST,options=CONFIG))
    p.write(folder/"protocol.json", q)
    p.write(folder/"bank.json", bank)
    return folder


def finish(tag, bank, repeat, before):
    rows = p.replay(tag, bank, repeat)
    folder = p.directory(tag)
    p.write(folder/"metrics.json",grading.summarize(rows))
    p.write(folder/"finish.json",dict(ended=p.timestamp(),attempts=len(rows),source_unchanged=fingerprint(bank)==before))
    with (folder/"evidence.sha256").open("x") as stream:
        stream.write(p.seal(folder,bank,repeat))
    data = p.load_run(tag)
    print(tag,data["metrics"]["by_suite"]["agent"],flush=True)


def run(prefix, models, repeat):
    p.directory(prefix)
    bank = p.subset(p.current_bank(),"full","continuity")
    p.check(p.fingerprint(bank)==FROZEN and HOST=="api.ciyuan.fast","frozen materials only")
    p.check(not os.getenv("CLUSTERPILOT_PILOT_BINARY") and sys.stdin.isatty(),"use built example and hidden input")
    origin = p.origin(bank,"full","standard",repeat)
    p.check(origin["binary"]==p.read(p.directory("continuity-after")/"protocol.json")["binary"],"build differs")
    before = fingerprint(bank)
    combos = list(itertools.product(models,ARMS))
    tags = [prefix+"-"+m+"-"+arm for m,arm in combos]
    plan = HERE/(prefix+".json")
    p.check(len(tags)==len(set(tags)) and all(not p.directory(t).exists() for t in tags)
            and not plan.exists(),"new unique tag required")
    send = transport(getpass.getpass("hidden: ").strip())
    os.umask(0o077)
    p.write(plan,dict(start=p.timestamp(),models={m:MODELS[m] for m in models},arms=ARMS,config=CONFIG,
                     source=before,repeat=repeat,bank=FROZEN,runs=tags,workers=WORKERS,
                     design=p.sha(HERE/"design.json")))
    folders = {pair:prepare(t,bank,origin,MODELS[pair[0]],pair[1],repeat) for t,pair in zip(tags,combos)}
    errors = 0
    with patch.object(continuity,"ask",dispatch), ThreadPoolExecutor(max_workers=WORKERS) as pool:
        for n in range(1,repeat+1):
            jobs = {}
            for i,c in enumerate(bank["cases"]):
                start = (i+n-1)%len(combos)
                for model,arm in combos[start:]+combos[:start]:
                    future = pool.submit(one,send,folders[model,arm],c,bank["scenes"][c["scene"]],MODELS[model],arm,n)
                    jobs[future] = model,arm,c["id"]
            for index,future in enumerate(as_completed(jobs),1):
                error = future.result()
                if error:
                    errors += 1
                    print("issue",jobs[future],error,flush=True)
                if index%24==0:
                    print("round",n,index,"/",len(jobs),"errors",errors,flush=True)
    for tag in tags:
        finish(tag,bank,repeat,before)


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("tag")
    parser.add_argument("models",nargs="+",choices=MODELS)
    parser.add_argument("--repeat",type=int,choices=[1,2,3],default=1)
    args = parser.parse_args()
    run(args.tag,args.models,args.repeat)
