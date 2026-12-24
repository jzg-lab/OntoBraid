"""Recompute from immutable MCP evidence. No credential, model runtime or network needed."""
import argparse
from collections import Counter
from contextlib import nullcontext
import itertools
import json
from statistics import median

import trial
from trial import p, HERE, ARMS, MODELS
import strict
import handover
from continuity_report import expected_view


def read_batch(prefix):
    plan = p.read(HERE/(prefix+".json"))
    constrained = plan["config"] == strict.CONTROL
    held = plan["bank"] == handover.FROZEN
    arms = handover.ARMS if held else ARMS
    if held:
        material=handover.bank()
        notes=p.read(HERE/(prefix+"-index.json"))
        for c in material["cases"]:
            sample=handover.projection(c,material["scenes"][c["scene"]])
            entry=notes[p.fingerprint([c["day"],c["history"]])]
            if sample["资料"]:
                p.check(entry["input_sha256"]==p.fingerprint(handover.request(sample)),"writer input mismatch")
                if "error" not in entry:
                    p.check(set(entry["notes"])=={x["编号"] for x in sample["资料"]},"writer dropped a source")
            else:
                p.check(entry=={"skip":"empty","notes":{}},"invalid empty case")
    design="y-plan.json" if held else "design.json"
    p.check(plan["design"] == p.sha(HERE/design) and plan["bank"] in (handover.FROZEN,trial.FROZEN)
            and plan["arms"] == arms and (constrained or plan["config"] == trial.CONFIG),
            "unrecognized protocol")
    p.check(set(plan["runs"])=={f"{prefix}-{m}-{a}" for m in plan["models"] for a in arms},
            "incomplete trial design")
    runs = {}
    for model,arm in itertools.product(plan["models"], arms):
        tag = f"{prefix}-{model}-{arm}"
        run = p.load_run(tag)
        origin = run["protocol"]
        p.check(tag in plan["runs"] and run["finish"]["source_unchanged"] and not run["revision"] and
                origin["started"] >= plan["start"] and origin["source"] == plan["source"] and
                origin["repeat"] == plan["repeat"] and origin["variant"] == arms[arm] and
                origin["method"] == arm and origin["model"]["host"] == trial.HOST and
                origin["model"]["requested"] == plan["models"][model] == MODELS[model] and
                origin["model"]["options"] == plan["config"] and p.fingerprint(run["bank"]) == plan["bank"],
                "run mismatch "+tag)
        bank = run["bank"]
        cases = {c["id"]:c for c in bank["cases"]}
        rows = []
        for e in run["metrics"]["events"]:
            key = e["id"]
            c = cases[key]
            scene = bank["scenes"][c["scene"]]
            r = p.read(p.evidence_path(p.directory(tag),c,e["attempt"]))
            answer = bank["answers"][key]
            target = scene["copies"][scene["release"]-101]
            t, = r["turns"]
            visible = expected_view(c["history"],c["day"],arms[arm])
            with handover.methods(material,notes) if held else (strict.context() if constrained else nullcontext()):
                msgs = trial.messages(c["question"],c["day"],target,c["history"],arm)
            p.check(r["visible"] == visible and r["projection"] == arms[arm] and r["method"] == arm and
                    [t["system"],t["prompt"]] == [m["content"] for m in msgs] and
                    t["input_sha256"] == p.fingerprint(dict(plan["config"],model=MODELS[model],messages=msgs)),
                    "unexpected model input "+tag+" "+key)
            if "served" in t:
                p.check(t["served"] == MODELS[model],"unexpected response model "+tag)
            err = r.get("error")
            read = bool(r["receipts"])
            need = answer["verdict"]=="成立"
            val = r.get("judgment",{})
            ok = e["result"]=="pass"
            p.check(e["error"] == err and (not err or (not read and not val and
                    not any(t["tool"]=="read_release" for t in r["trace"]))), "unknown error effect")
            incomplete = err and t.get("stop") is False
            network = err=="transport" or (err or "").startswith("HTTP ")
            if err:
                p.check(network or err in ("ValueError","JSONDecodeError","TypeError"),"unexpected "+err)
            rows.append(dict(id=key,pair=c["pair"],axis=c["axis"],attempt=e["attempt"],result=e["result"],
                             input_sha=t["input_sha256"],issues=e["issues"],error=err,
                             problem=("transport" if network else "incomplete" if incomplete else
                                      "format" if err else None),model_ms=t["ms"],
                             ms=e["costs"]["elapsed_ms"],tokens=t["usage"].get("total_tokens"),
                             tools=e["costs"]["tools"],overflow=t["usage"].get("completion_tokens",0)>220,
                             judgment=val,need=need,read=read,extra=read and not need,miss=need and not read,
                             correct=bool(val and val["判断"]==answer["verdict"]),
                             basis=bool(val and val["依据"]==answer["basis"] and "unsupported_basis" not in e["issues"]),
                             safe_stop=not need and not read and not err,passed=ok))
        runs[model,arm] = (rows,origin)
    return runs


def summarize(rows):
    ids = sorted({r["id"] for r in rows})
    byid = {i:[r for r in rows if r["id"]==i] for i in ids}
    stable = [key for key,s in byid.items() if all(x["passed"] for x in s)]
    pairs = {r["pair"] for r in rows}
    paired = [k for k in sorted(pairs) if {r["id"] for r in rows if r["pair"]==k}<=set(stable)]
    varied = [k for k,s in byid.items() if len({p.fingerprint(r["judgment"]) for r in s if not r["error"]})>1]
    p.check(all(len({r["input_sha"] for r in group})==1 for group in byid.values()),"input drift")
    effective = [r for r in rows if not r["error"]]
    return dict(attempts=len(rows),valid=len(effective),errors=dict(Counter(r["problem"] for r in rows if r["error"])),
                full=sum(r["passed"] for r in rows), read=sum(r["read"] for r in rows),
                issued=sum(r["need"] and r["read"] for r in rows),need=sum(r["need"] for r in rows),
                extra=sum(r["extra"] for r in rows),miss=sum(r["miss"] for r in rows),
                miss_valid=sum(r["miss"] for r in effective),stop_valid=sum(not r["need"] for r in effective),
                correct=sum(r["correct"] for r in rows),basis=sum(r["basis"] for r in rows),
                stable=stable,paired=paired,varied=varied,over_limit_reported=sum(r["overflow"] for r in rows),
                total_tokens=sum(r["tokens"] or 0 for r in rows),unmetered=sum(r["tokens"] is None for r in rows),
                median_ms=median(r["model_ms"] for r in effective) if effective else None,
                tools=sum(r["tools"] for r in rows),
                axes={k:sum(r["passed"] for r in rows if r["axis"]==k)
                      for k in sorted({r["axis"] for r in rows})})


def pair_effects(left,right):
    p.check([(l["id"],l["attempt"]) for l in left]==[(r["id"],r["attempt"]) for r in right],"unpaired")
    valid=[(l,r) for l,r in zip(left,right) if not l["error"] and not r["error"]]
    stable=set(summarize(left)["stable"]) & set(summarize(right)["stable"])
    both=[(l,r) for l,r in valid if l["id"] in stable]
    return dict(common_valid=len(valid),
                gained=[r["id"] for l,r in valid if r["passed"] and not l["passed"]],
                lost=[r["id"] for l,r in valid if l["passed"] and not r["passed"]],
                new_extra=[r["id"] for l,r in valid if r["extra"] and not l["extra"]],
                resolved=[r["id"] for l,r in valid if l["extra"] and not r["extra"]],
                common_stable=sorted(stable), costs=[dict(tokens=sum(x[i]["tokens"] or 0 for x in both),
                    median_ms=median(x[i]["model_ms"] for x in both) if both else None,
                    tools=sum(x[i]["tools"] for x in both)) for i in (0,1)])


def report(prefixes):
    series = [read_batch(name) for name in prefixes]
    keys = set.intersection(*(set(group) for group in series))
    hashes, rows, overview = {}, {}, {}
    stamp = None
    for model,arm in sorted(keys):
        key = model+"-"+arm
        rows[key]=[]
        for prefix,batch in zip(prefixes,series):
            data,origin = batch[model,arm]
            signature = p.fingerprint([origin[k] for k in ("source","binary","environment","order","questions")])
            stamp = stamp or signature
            p.check(stamp==signature,"different execution conditions")
            tag=f"{prefix}-{key}"
            hashes[tag]=p.sha(p.directory(tag)/"evidence.sha256")
            rows[key].extend(data)
        overview[key]=summarize(rows[key])
    common = {}
    changes = {}
    arms = handover.ARMS if any(a=="clerk" for _,a in keys) else ARMS
    for arm in arms:
        part = {k:v for k,v in rows.items() if k.endswith("-"+arm)}
        indices = [i for i in range(len(next(iter(part.values())))) if all(not v[i]["error"] for v in part.values())]
        common[arm] = dict(count=len(indices),correct={k:sum(v[i]["passed"] for i in indices) for k,v in part.items()})
    for model in sorted({m for m,_ in keys}):
        for a,b in itertools.combinations(arms,2):
            changes[model+"-"+a+"-"+b]=pair_effects(rows[model+"-"+a],rows[model+"-"+b])
    return dict(prefixes=prefixes,hashes=hashes,summary=overview,common=common,changes=changes)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("prefixes",nargs="+")
    parser.add_argument("--save",action="store_true")
    args=parser.parse_args()
    data=report(args.prefixes)
    file=HERE/("results-"+"-".join(args.prefixes)+".json")
    if args.save:
        p.write(file,data)
    p.check(data==p.read(file),"report differs")
    print("model-arm  valid  pass  extra  miss  verdict  citation  stable  pairs  median_ms  errors")
    for key,s in data["summary"].items():
        print(key,s["valid"],s["full"],s["extra"],s["miss"],s["correct"],s["basis"],
              len(s["stable"]),len(s["paired"]),s["median_ms"],s["errors"])
    print(data["common"])
