"""Produce a standalone, read-only comparison. Never embed arbitrary API text or private logs."""
from pathlib import Path
import argparse
import json
from report import HERE, p, read_batch, report
from trial import MODELS

SETS={"strict":["mem-f1","mem-f2"],"held":["mem-y2"],"basic":["mem-s1"]}


def series(names):
    data=report(names)
    batches=[read_batch(prefix) for prefix in names]
    first=next(iter(data["hashes"]))
    bank=p.read(p.directory(first)/"bank.json")
    cases=[dict(id=c["id"],focus=c["focus"],question=c["question"],day=c["day"],record=c["history"],
                target=bank["scenes"][c["scene"]]["copies"][bank["answers"][c["id"]]["target"]-101],
                verdict=bank["answers"][c["id"]]["verdict"],basis=bank["answers"][c["id"]]["basis"])
           for c in bank["cases"]]
    if names==["mem-y2"]:
        notes=p.read(HERE/"mem-y2-index.json")
        for item in cases:
            item["notes"]=notes[p.fingerprint([item["day"],item["record"]])]["notes"]
    models=[]
    for m,model in MODELS.items():
        for arm in ("full","dated","brief","clerk"):
            group=m+"-"+arm
            if group not in data["summary"]:
                continue
            s=data["summary"][group]
            cells={c["id"]:[] for c in cases}
            for name,batch in zip(names,batches):
                for r in batch[m,arm][0]:
                    kind=("error" if r["error"] else "extra" if r["extra"] else "miss" if r["miss"] else
                          "pass" if r["passed"] else "answer")
                    cells[r["id"]].append([kind,r["judgment"].get("判断"),r["judgment"].get("依据"),r["read"],
                                           r["problem"],name+"-"+group,r["attempt"]])
            models.append(dict(model=model,arm=arm,points=s["full"],total=s["attempts"],stable=len(s["stable"]),
                               extra=s["extra"],miss=s["miss"],invalid=s["attempts"]-s["valid"],
                               pair=len(s["paired"]),cells=cells))
    return dict(cases=cases,rows=models)


def html(groups,public):
    doc=(HERE/"matrix.template").read_text()
    payload=json.dumps(dict(groups=groups,public=public),ensure_ascii=False,separators=(",",":")).replace("<","\\u003c")
    return doc.replace("/*RESULTS*/",payload)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--preview",action="store_true")
    args=parser.parse_args()
    if args.preview:
        groups={k:series(v) for k,v in SETS.items()}
        print(html(groups,{}))
    else:
        groups={k:series(v) for k,v in SETS.items()}
        chart=html(groups,p.read(HERE/"public/public-01/results.json"))
        file=HERE/"comparison.html"
        if not file.exists():
            with file.open("x") as stream:
                stream.write(chart)
        p.check(file.read_text()==chart,"dashboard out of date")
        print("Verified",file.name)
