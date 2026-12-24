"""Transfer test: one independent curator, then four interchangeable readers."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
import getpass
import json
import os
import sys
from unittest.mock import patch

import trial as t
from trial import HERE, MODELS, p, continuity
import strict

FROZEN="775ebb4f503cf1915e60f69308bf65ca05f3da82f16457ac0d866d4303008ba5"
ARMS={"full":"standard","dated":"memory-current","clerk":"memory-current"}
TYPES=["事实","一般规则","偏好","明确允许","明确禁止","结果未定","其他"]
NOTE=("你负责按原句为共享交接资料加索引，暂时没有具体任务。每条分别选择主要涉及对象和资料类型。"
      "同一条涉及多个对象或无法定位时选不明确。不要把前缀相似的名称混为一谈，意愿不当作许可。"
      "按给定编号返回 JSON，值是包含对象和类型的对象。")
OLD_MESSAGES=t.messages


def bank():
    material=p.read(HERE/"y-material.json")
    data=p.validate(dict(material,answers=p.read(HERE/"y-rubric.json")))
    p.check(p.fingerprint(data)==FROZEN and t.HOST=="api.ciyuan.fast","frozen synthetic inputs required")
    return data


def projection(c,s):
    return dict(项目=s["project"],候选=sorted(s["copies"]),日期=c["day"],
                资料=continuity.project_history(c["history"],c["day"],"memory-current"))


def request(data):
    objects=data["候选"]+["项目整体","不明确"]
    def shape(fields):
        return dict(type="object",properties=fields,required=list(fields),additionalProperties=False)
    entry=shape({"对象":{"type":"string","enum":objects},"类型":{"type":"string","enum":TYPES}})
    schema=shape({d["编号"]:entry for d in data["资料"]})
    messages=[dict(role="system",content=NOTE+"可选对象和类型分别是"+json.dumps([objects,TYPES],ensure_ascii=False)),
              dict(role="user",content=json.dumps(data,ensure_ascii=False))]
    return dict(strict.CONTROL,model=MODELS["1214"],messages=messages,response_format={"type":"json_schema",
        "json_schema":{"name":"classification","strict":True,"schema":schema}})


def annotate(send,data):
    if not data["资料"]:
        return {"skip":"empty","notes":{}}
    body=request(data)
    turn=dict(input_sha256=p.fingerprint(body),notes={})
    try:
        result=send(body)
        turn["tokens"]=result["usage"]["total_tokens"]
        item=result["choices"][0]
        p.check(item["finish_reason"]=="stop" and result["model"]==body["model"],"invalid response")
        v=json.loads(item["message"]["content"],object_pairs_hook=p._unique)
        p.check(isinstance(v,dict) and set(v)=={row["编号"] for row in data["资料"]} and
                all(isinstance(x,dict) and set(x)=={"对象","类型"} and x["类型"] in TYPES and
                    x["对象"] in data["候选"]+["项目整体","不明确"] for x in v.values()),"invalid classes")
        turn["notes"]=v
    except (KeyError,ValueError,TypeError,IndexError,t.RemoteError) as exc:
        turn["error"]=type(exc).__name__
    return turn


def version(data):
    src=strict.version(data)
    src["runner"]=p.fingerprint([src["runner"],p.sha(HERE/"handover.py")])
    return src


@contextmanager
def methods(data,notes):
    def annotated(q,day,target,history,arm):
        out=OLD_MESSAGES(q,day,target,history,"dated" if arm=="clerk" else arm)
        if arm=="clerk":
            index=notes[p.fingerprint([day,history])]["notes"]
            if index:
                out[1]["content"]+="\n共享索引（仅作定位线索，按原句核实）\n"+json.dumps(index,ensure_ascii=False)
        return out
    with strict.context(),patch.multiple(t,ARMS=ARMS,messages=annotated,fingerprint=version):
        yield


def run(name):
    data=bank()
    p.directory(name)
    plan_file=HERE/(name+".json")
    index_file=HERE/(name+"-index.json")
    combos=[(m,a) for m in MODELS for a in ARMS]
    labels=[name+"-"+m+"-"+a for m,a in combos]
    p.check(not plan_file.exists() and not index_file.exists() and all(not p.directory(k).exists() for k in labels)
            and not os.getenv("CLUSTERPILOT_PILOT_BINARY") and sys.stdin.isatty(),"new tag and local binary required")
    origin=p.origin(data,"full","standard",1)
    p.check(origin["binary"]==p.read(p.directory("continuity-after")/"protocol.json")["binary"],"pilot changed")
    os.umask(0o077)
    send=t.transport(getpass.getpass("hidden: ").strip())
    before=version(data)
    p.write(plan_file,dict(start=p.timestamp(),bank=FROZEN,source=before,models=MODELS,config=strict.CONTROL,
                           repeat=1,arms=ARMS,runs=labels,design=p.sha(HERE/"y-plan.json")))
    samples={p.fingerprint([c["day"],c["history"]]):projection(c,data["scenes"][c["scene"]]) for c in data["cases"]}
    # A fresh reader run with an identical clerk. No second call to the curator.
    notes=p.read(HERE/"mem-y1-index.json")
    p.check(set(samples)==set(notes),"different handoff materials")
    for key,data_item in samples.items():
        if data_item["资料"]:
            p.check(notes[key]["input_sha256"]==p.fingerprint(request(data_item)), "curator input mismatch")
        else:
            p.check(notes[key]=={"skip":"empty","notes":{}}, "empty handoff mismatch")
    p.write(index_file,notes)
    print("curator",len(notes),"errors",sum("error" in n for n in notes.values()),flush=True)
    with methods(data,notes),patch.object(continuity,"ask",t.dispatch),ThreadPoolExecutor(max_workers=8) as pool:
        folders={pair:t.prepare(name+"-"+"-".join(pair),data,origin,MODELS[pair[0]],pair[1],1) for pair in combos}
        jobs=[]
        for i,c in enumerate(data["cases"]):
            k=i%len(combos)
            for m,a in combos[k:]+combos[:k]:
                jobs.append(pool.submit(t.one,send,folders[m,a],c,data["scenes"][c["scene"]],MODELS[m],a,1))
        for i,job in enumerate(as_completed(jobs),1):
            err=job.result()
            if err or not i%24:
                print(i,len(jobs),err,flush=True)
    # The sealing path must use the same version function as preparation.
    with patch.object(t,"fingerprint",version):
        for label in labels:
            t.finish(label,data,1,before)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("tag")
    run(parser.parse_args().tag)
