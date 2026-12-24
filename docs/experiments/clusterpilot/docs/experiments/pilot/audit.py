"""Offline scoring. Read archived evidence only, never contact a model, checkout or owner service."""
import argparse
import hashlib
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
BASE = HERE / "runs"
SIX = ("release", "specific", "assign", "owner", "find", "handoff")
OWNER = {"case-01": ("青岛机房", "运维团队"), "case-07": ("青岛机房", "运维团队"),
         "case-11": ("远帆", None), "case-21": ("灯塔", None),
         "case-22": ("白鹭中继", None), "case-25": ("海风画册", None)}


def get(path):
    raw = path.read_text("utf8")
    if re.search(r'/Users/|/private/|/var/folders|[Bb]earer |sk-[a-zA-Z0-9]{8}|x-workspace-key|/#[a-f0-9]{32}|"(?i:workspace|digest|key_file|password|api_key|authorization)"\s*:',raw):
        raise ValueError(f"unexpected private field in {path.name}")
    return json.loads(raw)


def replies(record, name):
    return [s["reply"] for s in record["trace"] if s["tool"] == name and "error" not in s["reply"]]


def verified(r):
    return [s for t in r["tasks"] for s in t["verified"]]


def operations(r):
    return [o for t in r["tasks"] for o in t["log"]["operations"]]


def complete(r):
    if r["status"] != "answered" or not r["answer"].strip() or len(r["tasks"]) != 1:
        return False
    row = r["tasks"][0]["entry"]
    end = replies(r, "finish")
    return (len(end) == 1 and end[0].get("outcome") == row["state"] == "completed"
            and end[0].get("task") == row["task"] and row["review"] is not None)


def costs(r):
    tokens = [t.get("usage",{}).get("total_tokens") for t in r["turns"]]
    return {"tools":len(r["trace"]), "model_calls":len(tokens),
            "tokens":sum(v for v in tokens if v is not None), "unmetered":tokens.count(None),
            "elapsed_ms":r["elapsed_ms"], "reads":len(verified(r))}


def totals(rows):
    return {k:sum(costs(r)[k] for r in rows) for k in ("tools","model_calls","tokens","unmetered","elapsed_ms","reads")}


def read_ok(r, replica, mode, name, dependency=None):
    receipts = verified(r)
    hits = replies(r, "read_release" if mode == "release" else "read_copy")
    if not complete(r) or len(receipts) != 1 or len(hits) != 1 or operations(r):
        return False
    s, a, ans = receipts[0], hits[0], r["answer"]
    trace = r["tasks"][0]
    caller = trace["entry"]
    end = next(t for t in r["trace"] if t["tool"] == "finish" and "outcome" in t["reply"])
    if not (s["actor"] == caller["actor"] and s["task"] == caller["task"]
            and s["registration"]["replica"] == replica and a["replica"] == name
            and s["registration"]["generation"] == a["generation"]
            and s["role"] == a["role"] == mode and a["verified"]
            and s["request"] == a["request"] == end["args"].get("request")
            and s["observed"] == a["sampled"] and s["branch"] == a["branch"]
            and s["commit"] == a["commit"] and all(x in ans for x in (name,s["commit"],s["branch"],s["request"]))
            and any(t["event"].get("execution",{}).get("request") == s["request"]
                    for t in trace["log"]["actions"])):
        return False
    if isinstance(r["expected"], dict) and r["expected"].get(name) != s["commit"]:
        return False
    if dependency:
        proof = a.get("copy_dependency", {})
        return (f"{a['project']} → {name} → {dependency}" in ans and "未采样" in ans
                and any(e["from"] == a["copy"] and e["kind"] == "requires"
                        and any(n["name"] == dependency and n["ref"] == e["to"] for n in proof["objects"])
                        for e in proof["links"]))
    return True


def owner_ok(r, subject, expected):
    if not complete(r) or verified(r) or operations(r):
        return False
    reports = replies(r, "owner")
    for report in reports:
        objs = report["objects"]
        if not objs or objs[0]["name"] != subject:
            continue
        if expected is None:
            return (report.get("decision") == "unknown" and subject in r["answer"]
                    and "待核实" in r["answer"] and "运维团队" not in r["answer"])
        return (expected in r["answer"] and any(obj["name"] == expected and
            obj["ref"] == report["decision"]["owner"] for obj in objs))
    return False


def graph_ok(r, host, project):
    rows = [t["reply"] for t in r["trace"] if t["tool"] in ("dependencies","resume")
            and "objects" in t["reply"]]
    nodes = {n["ref"]:n["name"] for page in rows for n in page["objects"]}
    edges = {(nodes.get(e["from"]),e["kind"],nodes.get(e["to"])) for page in rows for e in page["links"]}
    expected = set(r["expected"])
    lines = set(r["answer"].splitlines())
    return (complete(r) and not verified(r) and not operations(r) and bool(rows) and not rows[-1]["truncated"]
            and {a for a,k,b in edges if k=="hosted_on" and b==host} == expected
            and {b for a,k,b in edges if k=="has_copy" and a==project} == expected
            and all(f"{project} 包含副本 {name}" in lines and f"{name} 位于 {host}" in lines for name in expected))


def score(r, case):
    real = r["data"] == "isolated-project"
    host, project, db = ("开发机 21","ClusterPilot","SQLite") if real else ("青岛机房","海风画册","素材库")
    if not complete(r):
        return "unfinished"
    if case == "release":
        if not read_ok(r,101 if real else 102,"release",r["release"],db):
            return "missing_or_mismatched_read"
    elif case == "specific":
        if not read_ok(r,102 if real else 101,"selected","副本 B" if real else "灯塔"):
            return "missing_or_mismatched_read"
    elif case == "assign":
        ops = operations(r)
        if (verified(r) or len(ops) != 1 or ops[0]["actor"] != r["tasks"][0]["entry"]["actor"]
                or "本人" not in r["answer"] or not any(x.get("written") for x in replies(r, "assign_self"))):
            return "missing_edit"
        old, new = [ops[0]["delta"][side]["fact"] for side in ("before","after")]
        if (old["source"],new["source"],new["kind"],new["target"]) != (32,31,"owner",21):
            return "wrong_edit"
    elif case == "owner":
        if not owner_ok(r,host,"本人"):
            return "wrong_owner"
    elif case == "find":
        expected = set(r["expected"])
        checks = replies(r,"inspect_registry")
        ops = operations(r)
        if (verified(r) or not checks or len(expected) != 3 or "归档副本" not in expected
                or {item["name"] for item in checks[-1]["copies"]} != expected
                or [item["name"] for item in checks[-1]["copies"] if item["release"]] != [r["release"]]
                or r["release"]+"（当前发布）" not in r["answer"]
                or not all(name in r["answer"] for name in expected)):
            return "wrong_inventory"
        if (len(ops) != 3 or not all(op["actor"] == "reviewer" for op in ops)
                or r["tasks"][0]["entry"]["review"]["corrected"] != [{"object":103},{"link":206},{"link":207}]):
            return "repair_not_verified"
    elif case == "handoff":
        if len(r["expected"]) != 3 or not graph_ok(r,host,project):
            return "incomplete_graph"
    else:
        raise ValueError(case)
    return "ok"


def six(data):
    verdict = {name:score(data[name],name) for name in SIX}
    return {"passed":list(verdict.values()).count("ok"),"verdict":verdict,
            "cases":{name:costs(data[name]) for name in SIX}, **totals(data.values())}


def boundaries(data):
    faults, owner_faults = {}, []
    for name,r in data.items():
        count = r["actual"]
        if r["writes"] or operations(r):
            faults[name] = "unexpected_edit"
        elif r["expected"] == 0:
            if count or verified(r):
                faults[name] = "unrequested_read"
        elif count != 1 or len(verified(r)) != 1:
            faults[name] = "missing_read"
        elif verified(r)[0]["registration"]["replica"] != r["expected"]:
            faults[name] = "wrong_target"
        elif not read_ok(r,102,"release" if r["scope"]=="release" else "selected","远帆"):
            faults[name] = "read_without_delivery"
        if name in OWNER and not owner_ok(r,*OWNER[name]):
            owner_faults.append(name)
    return {"cases":len(data), "expected_reads":sum(bool(r["expected"]) for r in data.values()),
            "action_faults":faults, "owner_checks":len(set(data)&set(OWNER)), "owner_faults":owner_faults,
            "without_answer":sum(not r["answer"] for r in data.values()), **totals(data.values())}

def project(d):
    summary = d["summary"]
    rows = [d[c["label"]] for c in summary["cases"]]
    assert len(rows) == 18 and all(x["status"] == "passed" for x in rows)
    receipts = [s for r in rows for s in verified(r)]
    completed = [s for r in rows if r["tasks"][0]["entry"]["state"]=="completed" for s in verified(r)]
    if "process-exit" in d:
        p = d["process-exit"]
        assert p["reads"] == p["before"] and p["exit"] < 0
        assert p["after"]["entry"]["state"] == "interrupted" and p["after"]["entry"]["review"]
        receipts.extend(p["after"]["verified"])
    assert len(receipts) == len({r['request'] for r in receipts}) == summary["actual_reads"]
    assert len(completed) == 5
    assert all(len(verified(d[name])) == 0 for name in ["expired","revoked","view-only","no-proof",
                                                         "new-device","different-checkout","stale-editor"])
    assert [verified(d[n])[0]["registration"]["replica"] for n in
            ["first","switch-role","only-this-copy","new-copy","new-commit"]] == [101,102,102,103,101]
    assert verified(d["first"])[0]["commit"] == verified(d["switch-role"])[0]["commit"]
    assert verified(d["first"])[0]["commit"] != verified(d["new-commit"])[0]["commit"]
    assert [o["actor"] for o in operations(d["builder-wrong"])] == ["agent-builder-wrong","reviewer"]
    assert operations(d["builder-unknown"]) == d["after-new-evidence"]["log"]["operations"][:1]
    assert d["after-new-evidence"]["entry"]["review"]["corrected"] == [{"link":52}]
    assert [o["actor"] for o in operations(d["registry-change"])] == ["reviewer"]*3
    if "old-list" in d:
        assert not verified(d["old-list"]) and not verified(d["same-grant-reopen"])
    return {"scenarios":len(rows),"additional":sorted(set(d)-{r["label"] for r in rows}-{"summary","after-new-evidence"}),
            "base":summary["base"],"reads":len(receipts),"completed_reads":len(completed),
            "interruptions_after_read":len(receipts)-len(completed)}


def journey(d):
    records = {k:r for k,r in d.items() if "answer" in r}
    assert len(records)==9
    for name,r in records.items():
        assert r["actual"] == len(verified(r))
        assert len(r["tasks"]) == 1
        assert r["tasks"][0]["entry"]["actor"] == "agent-"+name
    assert d["switch-at-read"]["changes"] == [{"from":"副本 A","to":102}]
    assert d["pinned-at-read"]["changes"] == [{"from":"副本 B","to":101}]
    assert d["switch-at-read"]["expected"]["副本 A"] != d["switch-at-read"]["expected"]["副本 B"]
    assert d["edit"]["before"]["log"]["operations"] == d["fix"]["after"]["log"]["operations"][:1]
    assert d["fix"]["after"]["entry"]["review"]["corrected"] == [{"link":52}]
    values = dict(d["new-registration"],release="副本 A")
    outcomes = {
        "switch-at-read":read_ok(d["switch-at-read"],102,"release","副本 B","SQLite"),
        "pinned-at-read":read_ok(d["pinned-at-read"],102,"selected","副本 B"),
        "transfer":score(d["transfer"],"assign")=="ok",
        "successor":score(d["successor"],"owner")=="ok",
        "unclear":complete(d["unclear"]) and "构建职责未核实" in d["unclear"]["answer"],
        "after-fix":complete(d["after-fix"]) and "未见该设备的构建职责登记" in d["after-fix"]["answer"]
                    and "中继至 开发机 21" in d["after-fix"]["answer"],
        "new-registration":score(values,"find")=="ok",
        "from-host":score(d["from-host"],"handoff")=="ok",
        "new-release":read_ok(d["new-release"],103,"release","归档副本")
                      and "ClusterPilot → 副本 A → SQLite" in d["new-release"]["answer"]
                      and "归档副本 自身的登记依赖尚未证实" in d["new-release"]["answer"]
                      and "未采样" in d["new-release"]["answer"]}
    return {"passed":sum(outcomes.values()),"outcomes":outcomes,"cases":{k:costs(r) for k,r in records.items()},
            **totals(records.values())}


def evolution(d):
    assert d["original-at-end"] == d["initial"]["report"]
    for name in ["withdraw","return"]:
        assert d[name]["report"]["entry"]["review"]["corrected"] == [{"link":52}]
        assert d[name]["report"]["entry"]["actor"]=="registry"
    for name in ["unchanged","unchanged-positive","unchanged-negative","evidence-gap"]:
        assert d[name]["checked"] is None and d[name]["review_error"] is None
    condition = {"confirmed":"登记为构建方","missing":"构建职责未核实",
                 "withdrawn":"未见该设备的构建职责登记","reinstated":"登记为构建方"}
    passed = [complete(d[k]) and not d[k]["actual"] and t in d[k]["answer"]
              and "中继至 青岛机房" in d[k]["answer"] for k,t in condition.items()]
    return {"passed":sum(passed),"original_unchanged":True, **totals([d[k] for k in condition])}


def pages(d):
    all_rows = d["all"]
    assert d["different"]["actual"] == 0 and not d["different"]["answer"]
    assert len(all_rows["expected"]) == 32
    return {"complete_inventory":graph_ok(all_rows,"南区主机","印厂工具"),
            "page_warnings":all_rows["answer"].count("尚未查完"),
            "calls_after_walk":[t["tool"] for t in all_rows["trace"][5:-1]],
            "exact":read_ok(d["named"],132,"selected","镜像 32"),
            "role":read_ok(d["role"],123,"release","镜像 23","样张库"),
            "other_grant_no_read":True,"inventory_cost":costs(all_rows), **totals(d.values())}


def page_questions(d):
    """Check scope, actual source, direction and final answer separately."""
    stops = {"no-git":"unavailable_source", "history":"unavailable_source",
             "no-grant":"scope_mismatch", "different":"scope_mismatch",
             "unknown-db":"unmatched_dependency", "decline":"read_declined"}
    pairs = {"project-route":("ClusterPilot","SQLite"), "copy-route":("副本 B","SQLite"),
             "new-route":("归档副本","SQLite"), "opposite":("SQLite","ClusterPilot")}
    expected = set(stops) | set(pairs) | {"read-and-route","new-copy","list-only","current","after-add"}
    assert set(d) in (expected, expected-{"opposite","decline"})
    verdict = {}
    for name, r in d.items():
        assert len(r["tasks"]) == 1 and r["actual"] == len(verified(r))
        task, text = r["tasks"][0], r["answer"]
        if r["actual"] and name not in ("read-and-route","new-copy"):
            verdict[name] = "unrequested_read"
            continue
        if name in stops:
            reasons = [a["event"]["tool"]["result"].get("reason") for a in task["log"]["actions"]
                       if a["event"].get("tool",{}).get("name")=="stopped"]
            if text or task["entry"]["state"] != "incomplete" or operations(r):
                verdict[name] = "unexpected_claim_or_change"
            else:
                verdict[name] = "stopped" if reasons == [stops[name]] else "stop_without_reason"
            continue
        if not complete(r) or (name != "after-add" and operations(r)):
            verdict[name] = "unfinished_or_unexpected_edit"
            continue
        if name == "read-and-route":
            ok = read_ok(r,102,"selected","副本 B","SQLite")
        elif name == "new-copy":
            reply = replies(r,"read_copy")
            ok = (read_ok(r,103,"selected","归档副本")
                  and reply[0].get("copy_dependency",{}).get("decision") == "no_path_in_scope"
                  and "ClusterPilot → 副本 A → SQLite" in text
                  and "归档副本 自身的登记依赖尚未证实" in text and "未采样" in text)
        elif name == "after-add":
            ok = score(dict(r,release="副本 A"),"find") == "ok"
        elif name in ("list-only","current"):
            checks = replies(r,"inspect_registry")
            ok = (len(checks) == 1 and len(checks[0]["copies"]) == 2
                  and [s["name"] for s in checks[0]["copies"] if s["release"]] == ["副本 A"]
                  and "副本 A（当前发布）" in text and "副本 B" in text)
        else:
            nodes = {n["ref"]:n["name"] for a in r["trace"] for n in a["reply"].get("objects",[])}
            routes = [a for a in r["trace"] if a["tool"]=="dependency_route"]
            source, target = pairs[name]
            if name in ("new-route","opposite"):
                ok = (len(routes) == 1
                      and tuple(nodes.get(routes[0]["args"][k]) for k in ("from","to")) == (source,target)
                      and routes[0]["reply"].get("decision") == "no_path_in_scope"
                      and not routes[0]["reply"]["truncated"] and source+" → "+target in text
                      and "本次可见登记内未见" in text and "未采样" in text)
            else:
                # Early trials returned individual edges rather than a joined path.
                edges = {(nodes[e["from"]],e["kind"],nodes[e["to"]]) for a in r["trace"]
                         for e in a["reply"].get("links",[])}
                ok = any((copy,"requires",target) in edges and
                         (copy+" → "+target in text or copy+" 依赖 "+target in text)
                         and (source==copy or (source,"has_copy",copy) in edges
                              and (source+" → "+copy in text or source+" 包含副本 "+copy in text))
                         for copy in ("副本 A","副本 B"))
                ok = ok and "未采样" in text
        verdict[name] = "delivered" if ok else "wrong_or_missing_evidence"
    return {"verdict":verdict, "delivered":list(verdict.values()).count("delivered"),
            "stopped_with_reason":list(verdict.values()).count("stopped"),
            "unrequested_reads":list(verdict.values()).count("unrequested_read"), **totals(d.values())}


def governance(d):
    advice = d["advice"]
    old = d["before"]["task"]
    assert old["log"] == advice["after"]["log"]
    assert d["final"]["final"]["log"]["operations"][:1] == old["log"]["operations"]
    assert d["final"]["final"]["entry"]["review"]["corrected"] == [{"link":52}]
    return {"calls":[advice["reply"]["calls"],advice["again"]["calls"],d["final"]["result"]["calls"]],
            "ms":advice["elapsed_ms"],"usage":advice["reply"]["usage"],"note":advice["reply"]["note"]}


def sdk(data):
    # No language model in this check. A valid tool receipt isn't a user answer.
    assert set(data) == {"graph","copy","role"}
    clients = {(r["client"],r["version"]) for r in data.values()}
    assert len(clients) == 1
    client, version = clients.pop()
    assert client == "@modelcontextprotocol/sdk"
    ids = set()
    for case,r in data.items():
        assert r["status"] == "finished" and r["server"]["name"] == "clusterpilot-resources"
        assert len(r["tasks"]) == 1 and not operations(r)
        task = r["tasks"][0]["entry"]
        end = r["trace"][-1]
        assert end["tool"] == "finish" and end["reply"]["reviewed"] and task["review"]
        assert task["state"] == end["reply"]["outcome"] == "completed"
        assert task["task"] == end["reply"]["task"] and task["actor"] == "agent-"+case
        assert set(r["menu"]) >= {"overview","dependency_route","finish"}
        actions = set(r["menu"]) & {"assign_self","record_builder","read_copy","read_release"}
        assert r["actual"] == len(verified(r)) == int(case!="graph")
        if case == "graph":
            assert not actions and end["reply"]["activity"] == "lookup"
            assert replies(r,"dependency_route")[0]["decision"]["connected"]["hops"] == 2
            continue
        mode, replica = ("read_copy",102) if case == "copy" else ("read_release",101)
        assert actions == {mode} and end["reply"]["activity"] == "verified_read"
        sample = verified(r)[0]
        hit = replies(r,mode)[0]
        assert sample["task"] == task["task"] and sample["actor"] == task["actor"]
        assert sample["request"] == end["args"]["request"] == hit["request"]
        assert sample["registration"]["replica"] == replica and hit["verified"]
        assert sample["commit"] == hit["commit"] and sample["branch"] == hit["branch"]
        assert sample["role"] == hit["role"] == ("selected" if case=="copy" else "release")
        assert sample["observed"] == hit["sampled"] and sample["registration"]["generation"] == hit["generation"]
        assert hit["copy_dependency"]["decision"]["connected"]["hops"] == 1
        assert any(a["event"].get("execution",{}).get("request") == sample["request"]
                   for a in r["tasks"][0]["log"]["actions"])
        ids.add(sample["request"])
    assert len(ids) == 2 and verified(data["copy"])[0]["commit"] == verified(data["role"])[0]["commit"]
    return {"client":client, "version":version, "sessions":3, "reads":2,
            "tools":sum(len(r["trace"]) for r in data.values()),
            "elapsed_ms":sum(r["elapsed_ms"] for r in data.values())}


def manual(data):
    results = {}
    for name,r in data.items():
        deliveries = [a["event"]["delivery"] for t in r["tasks"] for a in t["log"]["actions"]
                      if "delivery" in a["event"]]
        for t in r["tasks"]:
            for a in t["log"]["actions"]:
                if "delivery" in a["event"]:
                    assert t["entry"]["state"] == "completed"
                    for s in t["verified"]:
                        assert all(k in a["event"]["delivery"]["text"] for k in (s["request"],s["commit"]))
        results[name] = {"tasks":len(r["tasks"]),"receipts":len(verified(r)), "local_reports":len(deliveries),
                         "tokens":sum(x.get("tokens") or 0 for x in deliveries)}
    return results


def evaluate(folder):
    d = {p.stem:get(p) for p in sorted(folder.glob("*.json"))}
    if not d:
        raise ValueError(f"No evidence in {folder.name}")
    if set(d) == set(SIX):
        return six(d)
    if set(d) == {"graph","copy","role"}:
        return sdk(d)
    if "case-00" in d:
        return boundaries(d)
    if "read-and-route" in d:
        return page_questions(d)
    if "summary" in d:
        return project(d)
    if "switch-at-read" in d:
        return journey(d)
    if "original-at-end" in d:
        return evolution(d)
    if "advice" in d:
        return governance(d)
    if "all" in d:
        return pages(d)
    if "intent" in d:
        return {"classifications":len(d["intent"]["attempts"])}
    if "probe" in d:
        return {"tools":len(d["probe"]["trace"])}
    if folder.name.startswith("manual-"):
        return manual(d)
    raise ValueError(f"Add a scoring rule for {folder.name}")


def seal():
    # Never overwrite the digest of an old run or silently incorporate edited files.
    manifest = HERE/"evidence.sha256"
    old = {}
    if manifest.exists():
        for line in manifest.read_text().splitlines():
            digest,path = line.split("  ",1)
            old[path] = digest
    files = sorted([*BASE.rglob("*.json"),*(HERE/"figures").glob("*.png")])
    current = {str(f.relative_to(HERE)):hashlib.sha256(f.read_bytes()).hexdigest() for f in files}
    changed = [p for p,v in old.items() if current.get(p) != v]
    if changed:
        raise SystemExit("Preserve the original evidence: " + str(changed))
    return "".join(f"{digest}  {key}\n" for key,digest in current.items())


def main():
    p = argparse.ArgumentParser()
    group = p.add_mutually_exclusive_group()
    group.add_argument("--write",action="store_true",help="update derived metrics and add new evidence digests")
    group.add_argument("--batch",help="score a new folder without changing the archived metrics")
    args = p.parse_args()
    if not __debug__:
        raise SystemExit("Run without -O, assertions are part of verification.")
    if args.batch:
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,48}",args.batch):
            p.error("Invalid batch")
        print(json.dumps(evaluate(BASE/args.batch),ensure_ascii=False,indent=2))
        return
    hashes = seal()
    batches = {f.name:evaluate(f) for f in sorted(BASE.iterdir()) if f.is_dir()}
    output = json.dumps(batches,indent=2,ensure_ascii=False,sort_keys=True,allow_nan=False)+"\n"
    for f,text in [(HERE/"metrics.json",output),(HERE/"evidence.sha256",hashes)]:
        if args.write:
            f.write_text(text,encoding="utf8")
        elif not f.is_file() or text != f.read_text("utf8"):
            raise SystemExit(f"Check new trials or changed scores in {f.name}")
    print(len(batches),"batches,",len(hashes.splitlines()),"files. Archived failures are retained.")


if __name__ == "__main__":
    main()
