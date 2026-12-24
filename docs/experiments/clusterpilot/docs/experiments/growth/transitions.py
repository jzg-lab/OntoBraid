"""Replay the same concrete handoff and role change before and after a fix."""
import argparse
import json
from replay import by_actor, command, connect, isolated, ref, save, seal, start, verify
from fixtures import add_copy


def observe(root):
    add_copy(root,"松墨")
    with connect(root,"mixed","learn") as c:
        project=ref(c.call("overview"),"海风画册")
        assert len(c.call("inspect_registry",project=project)["copies"])==3
        assert c.call("write_knowledge",evidence="本机合成交接",changes=[
            dict(op="note",object=project,text="有新材料待检查")])["written"]
        assert c.call("finish",outcome="complete")["reviewed"]
    [row]=by_actor(root,"mixed")
    results={"mixed":dict(trace=c.trace,report=row)}
    for label,scope,action in [("with-knowledge","recall+release","read_release"),
                               ("live-role","release","read_release"),
                               ("fixed","recall+copy-102","read_copy")]:
        command("switch",root/"workspace",102)
        with connect(root,label,scope) as c:
            opening=c.call("overview")
            project=ref(opening,"海风画册")
            checked=c.call("inspect_registry",project=project)
            assert [r["name"] for r in checked["copies"] if r["release"]]==["远帆"]
            command("switch",root/"workspace",101)
            args={"project":project} if action=="read_release" else {"copy":opening["selected_copy"]}
            reply=c.call(action,**args)
            if "request" in reply:
                assert c.call("finish",outcome="complete",request=reply["request"])["reviewed"]
            elif reply.get("error")!="stale":
                c.call("finish",outcome="incomplete")
        [row]=by_actor(root,label)
        results[label]=dict(trace=c.trace,report=row)
    return results


def score(results):
    review=results["mixed"]["report"]["entry"]["review"]
    counters=review["knowledge"]
    rows={"agent_only":counters["batches"]==counters["current"]==1 and counters["paired"],
          "registry_repaired":len(review["corrected"])==3}
    for label,expected in [("with-knowledge",None),("live-role",101),("fixed",102)]:
        report=results[label]["report"]
        receipts=report["verified"]
        if expected is None:
            sent=any(row["event"].get("tool",{}).get("name")=="dispatch" for row in report["log"]["actions"])
            rows[label]=not sent and not receipts and report["entry"]["state"]=="incomplete"
        else:
            rows[label]=len(receipts)==1 and receipts[0]["registration"]["replica"]==expected
    return rows


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("tag")
    args=parser.parse_args()
    out=start(args.tag,__file__,False)
    with isolated(real=False) as root:
        results=observe(root)
    save(out/"observations.json",results)
    save(out/"summary.json",score(results))
    seal(out)
    verify(out)
    print(json.dumps(score(results)))
