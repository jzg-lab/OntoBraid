"""Archive checks are separate from passing the tasks. Interrupted calls count as unsuccessful."""
from collections import Counter
from pathlib import Path
import argparse
import json
import sys
import report
import handover
import strict
from report import p, HERE
from public import run as public
from dashboard import html, series, SETS

EXPERIMENTS=["mem-s1","mem-s2","mem-f1","mem-f2","mem-y2"]


def verify_public(folder):
    p.check((folder/"evidence.sha256").read_text()==public.seal(folder),"CL-Bench file mismatch")
    meta=p.read(folder/"protocol.json")
    p.check(meta["inputs"]==p.sha(HERE/"public/plan.json") and meta["script"]==p.sha(HERE/"public/run.py")
            and meta["provider"]==p.sha(HERE.parents[1]/"cognition/provider.py")
            and meta["model"]==public.MODEL and meta["options"]==public.OPTIONS and meta["system"]==public.SYSTEM,
            "CL-Bench protocol mismatch")
    stats=public.summarize(folder)
    p.check(stats==p.read(folder/"results.json"),"public results mismatch")
    shifts=Counter()
    for i in range(5):
        ids=[]
        for n in range(1,41):
            m,b=[p.read(folder/f"{arm}-{i}-{n:02}.json.gz") for arm in ("memory","fresh")]
            p.check(m["qid"]==b["qid"] and m["turns"] and b["turns"],"order or receipt mismatch")
            ids.append(m["qid"])
            shifts["both" if m["correct"] and b["correct"] else "gain" if m["correct"]
                   else "loss" if b["correct"] else "neither"]+=1
            for row in [m,b]:
                p.check(all(not t.get("error") for t in row["turns"]) or not row["correct"],"fault marked correct")
                if row["arm"]=="fresh" or n in (1,21):
                    p.check(len(row["queries"])>=2 and row["queries"][0]["sql_sha"]==p.fingerprint(".schema"),
                            "metadata not charged")
        p.check(len(set(ids))==40,"duplicate public question")
    return stats,dict(shifts)


def inventory():
    entries=[f for f in HERE.iterdir() if f.is_file() and f.name!="evidence.sha256" and not f.name.startswith(".")]
    entries.extend(HERE/"public"/name for name in ("run.py","plan.json","check.py","analysis.json","public-01/evidence.sha256"))
    for prefix in EXPERIMENTS+["mem-y1"]:
        plan=p.read(HERE/(prefix+".json"))
        entries.extend(p.directory(tag)/"evidence.sha256" for tag in plan["runs"])
    return "".join(p.sha(file)+"  "+str(file.relative_to(p.HERE))+"\n" for file in sorted(entries))


def verify():
    rejected=p.read(HERE/"mem-y1.json")
    p.check(p.sha(HERE/"mem-y1-index.json")==p.sha(HERE/"mem-y2-index.json"),"curator output changed")
    old_source=strict.version(handover.bank())
    old_source["runner"]=p.fingerprint([old_source["runner"],p.sha(HERE/"handover_y1.py")])
    p.check(rejected["source"]==old_source and len(rejected["runs"])==12,"first edition mismatch")
    for tag in rejected["runs"]:
        run=p.load_run(tag)
        p.check(run["protocol"]["source"]==old_source and run["finish"]["source_unchanged"] is False,
                "do not merge rejected pilots")
    all_rows=[]
    issues=Counter()
    count=0
    for prefix in EXPERIMENTS:
        plan=p.read(HERE/(prefix+".json"))
        if prefix=="mem-y2":
            expected=handover.version(handover.bank())
        else:
            cases=p.subset(p.current_bank(),"full","continuity")
            expected=(strict.version(cases) if prefix.startswith("mem-f") else report.trial.fingerprint(cases))
        p.check(expected==plan["source"],"archived run and local source not identical "+prefix)
        runs=report.read_batch(prefix)
        count+=len(runs)
        for rows,origin in runs.values():
            all_rows.extend(rows)
            issues.update(row["problem"] for row in rows if row["problem"])
    groups={}
    for k,names in SETS.items():
        p.check(report.report(names)==p.read(HERE/("results-"+"-".join(names)+".json")),"score mismatch")
        groups[k]=series(names)
    for names in (["mem-s1","mem-s2"],["mem-f1"]):
        p.check(report.report(names)==p.read(HERE/("results-"+"-".join(names)+".json")),"first pass mismatch")
    public_stats,movements=verify_public(HERE/"public/public-01")
    from public.check import audit
    p.check(audit(HERE/"public/public-01")==p.read(HERE/"public/analysis.json"),"public analysis mismatch")
    p.check((HERE/"comparison.html").read_text()==html(groups,public_stats),"visual report differs")
    print("Verified",count,"batches,",len(all_rows),"MCP attempts. Non-deliveries from interface:",dict(issues))
    print("CL-Bench 400 responses, paired outcomes:",movements)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--seal",action="store_true")
    args=parser.parse_args()
    verify()
    manifest=HERE/"evidence.sha256"
    if args.seal:
        with manifest.open("x") as out:
            out.write(inventory())
    p.check(manifest.read_text()==inventory(),"manifest mismatch")
