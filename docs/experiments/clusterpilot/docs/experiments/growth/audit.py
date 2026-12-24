"""Offline checks of immutable growth runs. No model or resource access."""
import json
from pathlib import Path

import conditions
import handoff
import headroom
import interop
import transitions
from replay import HERE, digest, verify

SCRIPTS = {
    "native":"handoff", "structured":"structured", "excerpt":"excerpt",
    "headroom":"headroom",
    "anchor":"anchor", "focus":"focus", "witness":"witness", "clause":"clause",
    "conditions":"conditions", "replay":"replay", "transitions":"transitions", "interop":"interop",
}


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def protocol(folder, mode):
    verify(folder)
    data=load(folder/"protocol.json")
    assert data["helpers"]==digest(HERE/"replay.py"), folder
    assert data["harness"]==digest(HERE/(SCRIPTS[mode]+".py")), folder
    if mode not in ("replay", "transitions"):
        plan=load(folder/"plan.json")
        if mode=="interop":
            assert plan["client"]==digest(interop.CLIENT)
        elif mode=="conditions":
            assert plan["cases"]==load(HERE/"conditions.json")
            for file,sha in plan["helpers"].items():
                assert sha==digest(HERE/(file+".py"))
        else:
            assert plan["pilot"]==digest(Path(handoff.agent_trial.__file__))
            assert plan["handoff"]==digest(HERE/"handoff.py")
    return data


def review_replay(folder):
    rows=load(folder/"summary.json")
    for label,row in rows.items():
        raw=load(folder/(label+".json"))
        report=raw["report"]
        assert row==dict(state=report["entry"]["state"],calls=len(raw["calls"]),
                         operations=len(report["log"]["operations"]),reads=len(report["verified"]))
        assert report["entry"]["review"] is not None
    assert rows["successor"]["reads"]==rows["fresh"]["reads"]==1
    assert rows["interrupted"]["state"]=="interrupted"
    assert rows["old"]["operations"]==rows["revoked"]["operations"]==0
    assert len(load(folder/"recheck.json")["knowledge"]["superseded"])==3
    if (folder/"pi.json").exists():
        pi=load(folder/"pi.json")
        assert pi["note"]["calls"]==1 and pi["repeat"]["calls"]==pi["other"]["calls"]==0
        assert pi["note"]["note"]==pi["repeat"]["note"] and not pi["note"]["changed_by_model"]
        assert pi["after"]["log"]==load(folder/"organize.json")["report"]["log"]
    return len(rows)


def review_handoff(folder):
    rows=handoff.summarize(folder)
    assert rows==load(folder/"summary.json"),folder
    for case in load(folder/"plan.json")["cases"]:
        writer=load(folder/(case+"-writer.json"))
        reader=load(folder/(case+"-reader.json"))
        assert writer["question"]==handoff.WRITE+handoff.CASES[case][0]
        assert reader["question"]==handoff.CASES[case][1]
        assert writer["scope"]=="learn" and reader["scope"]=="recall"
        assert not rows[case+"-reader"]["writes"] and not rows[case+"-writer"]["reads"]
        if writer["mode"]=="headroom":
            print(case, "first generation", *headroom.check(writer), "writes", rows[case+"-writer"]["writes"])
        if case in ("multi","swapped"):
            action=load(folder/(case+"-action.json"))
            assert action["question"]==handoff.ACTION and action["scope"]=="recall+release"
    return len(rows)


def run():
    if not __debug__:
        raise ValueError("run without optimization")
    for folder in sorted(p.parent for p in HERE.glob("*/evidence.sha256")):
        if (folder/"plan.json").exists():
            plan=load(folder/"plan.json")
            mode=plan.get("mode","conditions")
        elif (folder/"observations.json").exists():
            mode="transitions"
        else:
            mode="replay"
        info=protocol(folder,mode)
        if mode=="conditions":
            data=conditions.summarize(folder)
            assert data==load(folder/"summary.json")
            count=sum(len(series) for batch in data.values() for series in batch["details"].values())
            for method,metrics in data.items():
                print(method,"pairs",metrics["pairs"],"unexpected",metrics["totals"]["unexpected"],
                      "missed",metrics["totals"]["missed"])
        elif mode=="interop":
            rows=interop.score(folder)
            assert rows==load(folder/"summary.json")
            count=len(rows)
        elif mode=="replay":
            count=review_replay(folder)
        elif mode=="transitions":
            records=load(folder/"observations.json")
            assert transitions.score(records)==load(folder/"summary.json")
            count=len(records)
        else:
            count=review_handoff(folder)
        print(folder.name,info["product"][:12],count,"sessions")


if __name__=="__main__":
    run()
