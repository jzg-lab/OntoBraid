"""Check the public schedule against the pinned task and aggregate saved scores without model calls."""
import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
from statistics import mean

if __package__:
    from .run import HERE,p,pinned,summarize,seal,LIMIT,connection,lookup,scalar
else:
    from run import HERE,p,pinned,summarize,seal,LIMIT,connection,lookup,scalar


def audit(folder,root=None):
    p.check((folder/"evidence.sha256").read_text()==seal(folder),"archive mismatch")
    stats=summarize(folder)
    p.check(stats==p.read(folder/"results.json"),"score mismatch")
    groups={arm:[] for arm in stats}
    if root:
        paths,env,questions=pinned(root)
    for i in range(5):
        if root:
            sequence=env["_build_schema_drift_question_sequence"](pre_questions=questions[0],post_questions=questions[1],
                     pre_drift_count=20,post_drift_count=20,seed=42,run_index=i)
        for n in range(1,41):
            for arm in groups:
                row=p.read(folder/f"{arm}-{i}-{n:02}.json.gz")
                if root:
                    p.check(row["qid"]==sequence[n-1]["question_id"],"upstream item mismatch")
                p.check(0<=len(row["queries"])<=LIMIT and 0<len(row["turns"])<=LIMIT+1,"invalid budget")
                if row["submitted"]==p.fingerprint(""):
                    p.check(not row["correct"],"missing answer")
                for t in row["turns"]:
                    p.check("error" in t or t["action"] in ("answer","inspect","scalar"),"missing action")
                groups[arm].append(row)
    out={}
    for name,rows in groups.items():
        out[name]={}
        for stage,chosen in (("before",[r for r in rows if r["num"]<=20]),("after",[r for r in rows if r["num"]>20]),
                             ("all",rows)):
            turns=[t for row in chosen for t in row["turns"]]
            probes=[row["queries"][:2] for row in chosen if name=="fresh" or row["num"] in (1,21)]
            p.check(all(len(pair)==2 and pair[0]["sql_sha"]==p.fingerprint(".schema")
                        and not any(q["error"] for q in pair) for pair in probes),"metadata incomplete")
            out[name][stage]=dict(attempts=len(chosen),correct=sum(row["correct"] for row in chosen),
                average_queries=mean(len(row["queries"]) for row in chosen),calls=len(turns),
                queries=sum(len(row["queries"]) for row in chosen),metadata_queries=2*len(probes),
                sql_errors=sum(q["error"] for row in chosen for q in row["queries"]),
                exhausted=sum(len(row["queries"])==LIMIT for row in chosen),
                errors=dict(Counter(t["error"] for t in turns if t.get("error"))),
                tokens=sum(t.get("tokens") or 0 for t in turns),unmetered=sum(t.get("tokens") is None for t in turns),
                mean_reward=round(sum(r["reward"] for r in chosen)/5,5))
    pairs=list(zip(groups["memory"],groups["fresh"]))
    p.check(all(a["qid"]==b["qid"] and a["index"]==b["index"] for a,b in pairs),"unpaired trials")
    out["paired"]=paired(pairs)
    for stage,nums in (("before",range(1,21)),("after",range(21,41))):
        out["paired"][stage]=paired([(a,b) for a,b in pairs if a["num"] in nums])
    out["hard_cases"]=hard_cases(groups)
    if root:
        for key in out["hard_cases"]["consistent_wrong"]:
            stage,q=next((i,q) for i,items in enumerate(questions) for q in items if q["question_id"]==int(key))
            with closing(connection(paths[stage])) as db:
                # Offline after the experiment only. Never feed references to an agent.
                # A single SQLite column can have a multiline name. Check the row itself,
                # independently from the experiment's optional three-line table shortcut.
                cur=db.execute(q["sql"])
                rows=cur.fetchmany(2)
                p.check(len(rows)==len(cur.description)==1 and
                        env["_evaluate_answer"](None,str(rows[0][0]),q),"reference failed")
                parsed=scalar(lookup(env,db,q["sql"],[]))
            print("Verified reference query, question",key,"three-line shortcut accepted:",parsed is not None)
    return out


def hard_cases(groups):
    rows=[row for group in groups.values() for row in group]
    ids=sorted({row["qid"] for row in rows})
    misses={}
    consistent=[]
    for key in ids:
        items=[row for row in rows if row["qid"]==key]
        p.check(len(items)==10,"expected two groups of five attempts")
        if any(row["correct"] for row in items):
            continue
        faults=sum("error" in t for row in items for t in row["turns"])
        sql_errors=sum(q["error"] for row in items for q in row["queries"])
        submissions=Counter(row["submitted"] for row in items if row["submitted"]!=p.fingerprint(""))
        top=max(submissions.values(),default=0)
        misses[str(key)]=dict(interface_errors=faults,sql_errors=sql_errors,most_frequent_submission=top)
        if not faults and not sql_errors and top==10:
            consistent.append(str(key))
    return dict(no_success=misses,consistent_wrong=consistent)


def paired(pairs):
    clean=[(a,b) for a,b in pairs if not any("error" in t for row in (a,b) for t in row["turns"])]
    # Descriptive only. This split uses the observed answers, not a replay with the cache disabled.
    both=[(a,b) for a,b in pairs if a["correct"] and b["correct"]]
    only=[(a,b) for a,b in pairs if a["correct"]!=b["correct"]]
    def delta(subset):
        return round(sum(a["reward"]-b["reward"] for a,b in subset)/5,5)
    p.check(round(delta(both)+delta(only),5)==delta(pairs),"paired decomposition mismatch")
    gains=[round(sum(a["reward"]-b["reward"] for a,b in pairs if a["index"]==i),4) for i in range(5)]
    return dict(gains=gains,
                      no_faults=len(clean),correct=[sum(pair[i]["correct"] for pair in clean) for i in [0,1]],
                      both_correct=len(both),reward_delta_both_correct=delta(both),reward_delta_only_one_correct=delta(only),
                      clean_changes=[sum(pair[i]["correct"] and not pair[1-i]["correct"] for pair in clean) for i in [0,1]],
                      improved=sum(a["correct"] and not b["correct"] for a,b in pairs),
                      lost=sum(b["correct"] and not a["correct"] for a,b in pairs))


def inspect_shortcut(folder):
    """Bound possible effects from saved action/query pairs. Raw SQL and tables were not retained."""
    for arm in ("memory","fresh"):
        candidates=[]
        for file in sorted(folder.glob(arm+"-*.json.gz")):
            row=p.read(file)
            skip=2 if arm=="fresh" or row["num"] in (1,21) else 0
            earlier=row["turns"][:-1]
            queries=row["queries"][skip:]
            p.check(len(queries)>=len(earlier),"missing observation")
            if any(turn["action"]=="scalar" and not query["error"] for turn,query in zip(earlier,queries)):
                candidates.append(row)
        print(arm,"nonterminal successful SQL in scalar mode, affected task upper bound",len(candidates),
              "correct",sum(r["correct"] for r in candidates),"includes q18",any(r["qid"]==18 for r in candidates))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--inputs",type=Path)
    parser.add_argument("--save",action="store_true")
    args=parser.parse_args()
    result=audit(HERE/"public-01",args.inputs)
    file=HERE/"analysis.json"
    if args.save:
        p.check(args.inputs,"first verify the upstream ordering")
        p.write(file,result)
    p.check(result==p.read(file),"aggregate mismatch")
    inspect_shortcut(HERE/"public-01")
    print(json.dumps(result,indent=2))
