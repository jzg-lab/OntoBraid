"""Scenario inputs for the standalone Kernel client. This module never loads the grade book."""
import json
import subprocess

from network import KERNEL

BINARY = KERNEL.with_name("usage")
BUDGET = {"scans": 64, "output": 32}
STAMP = "$stamp"


def node(i, cls, name=None):
    return dict(type="object", id=i, name=name or f"{cls}-{i}",
                **{"class": cls if cls in ("group", "concept") else {"entity": cls}})


def link(i, src, kind, dst, until=None):
    return dict(type="link", id=i, source=src, kind=kind, target=dst, until=until)


def ref(i):
    return dict(at=STAMP, id=i)


def query(op, **arguments):
    return dict(query=dict(op=op, **arguments))


def details(i):
    return query("details", object=ref(i), wiki=True)


def put(*facts):
    return dict(put=list(facts))


def fixture(facts, steps, **opts):
    return dict(facts=facts, steps=steps, **opts)


def responsibility(action):
    def owner(i=21):
        return query("owner", object=ref(i))

    def team(i=32, limit=32):
        return query("maintained_by", owner=ref(i), limit=limit)

    facts = [node(21, "device", "东京机 21"), node(22, "device", "首尔机"), node(23, "device", "大阪机"),
             node(4, "group", "海外组"), node(5, "group", "日本组"), node(6, "group", "研发组"),
             node(7, "concept", "海外机"), node(31, "person", "本人"), node(32, "group", "运维团队"),
             node(33, "group", "开发团队"), link(2, 4, "member", 22)]
    if action != "concept":
        facts.append(link(1, 5 if action == "nested" else 4, "member", 21,
                          150 if action == "membership-expires" else None))
    default = link(3, 32, "default_owner", 4)
    explicit = link(4, 31, "owner", 21, 150 if action == "temporary" else None)
    if action not in ("summary", "activate"):
        facts.append(default)
    else:
        facts.append(link(11, 32, "summary", 4))
    if action in ("nested", "cycle", "diamond"):
        facts.append(link(5, 4, "member", 5))
    if action == "diamond":
        facts.append(link(6, 5, "member", 21))
    if action in ("two-teams", "same-team", "override", "except-team"):
        facts.extend([link(7, 6, "member", 21), link(8, 32 if action == "same-team" else 33, "default_owner", 6)])
    if action in ("excluded", "except-team"):
        facts.append(link(9, 32, "excluded", 21))
    if action in ("exception", "override", "two-owners", "contradiction", "temporary"):
        facts.append(explicit)
    if action == "two-owners":
        facts.append(link(10, 32, "owner", 21))
    if action == "contradiction":
        facts.append(link(10, 31, "excluded", 21))
    if action == "concept":
        facts.append(link(12, 21, "concept_of", 7))
    steps = {
        "exception": [owner(), owner(22), team(), team(31)], "override": [owner(), team(), team(33)],
        "two-teams": [owner(), team()], "same-team": [owner(), team()], "diamond": [team()],
        "contradiction": [owner(), team(31)], "cut": [team(limit=1)], "limited": [dict(owner(), viewer=True)],
        "team-limited": [dict(team(), viewer=True)], "add": [team(), put(link(12, 4, "member", 23)), team()],
        "old": [owner(), put(explicit), dict(owner(), old=True), owner()],
        "cycle": [put(link(12, 5, "member", 4)), owner()],
        "preview": [dict(put(explicit), preview=True), owner()],
        "reopen": [put(explicit), {"reopen": True}, team(), team(31)],
        "activate": [owner(), put(default), owner()],
    }.get(action, [owner()])
    if action in ("temporary", "membership-expires"):
        steps = [dict(owner(), time=149), dict(owner(), time=150)]
    return fixture(facts, steps, scope=dict(objects=[4, 21, 32]))


def agreement(mixed=False):
    people = [(21, "承载"), (1, "服务"), (31, "应急"), (7 if mixed else 32, "复核")]
    return dict(type="agreement", id=91, meaning="值班期间提供服务", condition="周末",
                parties=[dict(object=i, role=role) for i, role in people])


def impact(action):
    facts = [node(21, "device"), node(1, "project"), node(2, "replica"), node(3, "service"), node(4, "service"),
             node(31, "person"), node(32, "person")]
    direct = link(1, 2, "hosted_on", 21, {"expired-link": 110, "window": 140}.get(action))
    if action in ("partial", "chain", "loop", "limit", "limited", "limited-hit", "expired-link", "window"):
        facts.append(direct)
    if action in ("chain", "loop", "limit", "limited-hit"):
        facts += [link(2, 3, "requires", 2), link(3, 4, "requires", 3)]
    if action == "loop":
        facts.append(link(4, 3, "requires", 4))
    if action == "relay":
        facts.append(link(5, 3, "relay", 21))
    if action == "build":
        facts.append(link(6, 21, "builds", 1))
    if action == "agreement":
        facts.append(agreement())
    options = dict(scope=dict(objects=[21, 2] if action == "limited-hit" else [21]))
    if action in ("proof", "expire", "chain", "limit", "change", "version", "limited", "window",
                  "expired-link", "limited-hit"):
        options["coverage"] = 21
    budget = {"scans": 1, "output": 1} if action == "limit" else BUDGET
    step = query("impact", object=ref(21), budget=budget)
    steps = {
        "expire": [dict(step, time=149), dict(step, time=150)], "window": [step, dict(step, time=140)],
        "expired-link": [dict(step, time=120)],
        "change": [step, put(direct), step], "version": [put(link(7, 3, "requires", 4)), step],
    }.get(action, [dict(step, viewer=action.startswith("limited"))])
    return fixture(facts, steps, **options)


def attr(i, value, unit="CNY", field="cost"):
    return dict(type="attribute", object=i, value=value, field=field, unit=unit)


def define(i, meaning="月租", unit="CNY"):
    return dict(type="define", object=i, field="cost",
                definition=dict(meaning=meaning, unit=unit, format="number", required=True))


def filtering(action):
    candidates = {
        "budget": [21, 22, 23], "duplicate": [21, 21, 21], "currency": [21, 22],
        "split": [21, 22], "short": [21, 22], "names": [21, 22], "large": [21, 22], "decimal": [21, 22],
        "max": list(range(21, 149)), "overflow": list(range(21, 150)),
    }.get(action, [21])
    facts = [node(i, "device", "构建机" if action == "names" else None) for i in sorted(set(candidates))]
    facts += [node(7, "concept", "租用机器"), node(8, "concept", "预付设备"), define(7),
              link(1, 21, "concept_of", 7)]
    if action in ("same", "meaning", "units", "conflict", "expiry"):
        facts += [link(2, 21, "concept_of", 8, 150 if action == "expiry" else None),
                  define(8, "押金" if action in ("meaning", "conflict", "expiry") else "月租",
                         "USD" if action == "units" else "CNY")]
    if action == "wiki":
        facts.append(dict(type="wiki", object=21, text="上次报价 99 元"))
    for i in sorted(set(candidates)):
        if action in ("no-value", "wiki") or action == "budget" and i == 23:
            continue
        value = {"large": 9007199254740992+int(i == 21), "text": "100", "currency": 100,
                 "decimal": 99.99 if i == 21 else 100.01, "names": 122 if i == 21 else 100,
                 "max": 100 if i == 148 else 888, "overflow": 100 if i == 149 else 888}.get(
                     action, 100 if i == 21 else 150)
        unit = None if action == "missing-unit" else ("USD" if action == "currency" and i == 22 else "CNY")
        facts.append(attr(i, value, unit))
    if action in ("details", "split"):
        facts.append(attr(21, 8, "GB", "ram"))
    if action == "split":
        facts.append(attr(22, 64, "GB", "ram"))
    conditions = [dict(field="cost", unit="CNY", test=dict(at_most=9007199254740992 if action == "large" else 100))]
    if action in ("split", "short"):
        conditions.insert(0, dict(field="ram", unit="GB", test=dict(at_least=32)))
    if action == "no-value":
        # Recovery time is defined on a class, but no observation exists.
        facts[1]["name"] = "热备"
        definition = next(f for f in facts if f["type"] == "define")
        definition.update(field="rto")
        definition["definition"].update(meaning="恢复耗时", unit="min")
        conditions = [dict(field="rto", unit="min", test=dict(at_most=1))]
    step = query("filter", at=STAMP, conditions=conditions, candidates=candidates)
    steps = {"expiry": [step, dict(step, time=150)], "details": [dict(details(21), viewer=True)],
             "conflict": [details(21), step], "denied": [dict(step, viewer=True)]}.get(action, [step])
    return fixture(facts, steps, scope=dict(fields=["ram"]))


def patterns(action):
    count, n = (12, 5) if action == "sample" else (2, 2)
    centers = list(range(1, count+1))
    incoming = action == "incoming"
    facts = [node(i, "device" if incoming else "project", "期刊" if action == "names" else None)
             for i in centers]
    if action == "duplicate":
        centers = [1, 1]
    for j in range(count*n):
        center = j//n + 1
        target = 100 + j
        facts.append(node(target, "replica", "主刊" if action == "names" else None))
        if action == "parallel":
            target = 100 + (j//n)*n
        if action == "shared":
            target = 100 + j%n
        kind = "requires" if action == "kind" and center == 2 else "has_copy"
        if action == "relay":
            kind = "relay" if center == 1 else "builds"
        edge = (link(j+1, target, "hosted_on", center) if incoming else
                link(j+1, center, kind, target, 150 if action == "expiry" and j == 3 else None))
        if action != "add" or j != 3:
            facts.append(edge)
    budget = dict(BUDGET, scans=1) if action == "budget" else BUDGET
    if action == "sample":
        budget = dict(scans=128, output=8)
    step = dict(centers=centers, budget=budget)
    steps = {
        "hidden": [dict(step, viewer=True)], "reuse": [step, step], "different": [step, dict(step, task="second")],
        "omit": [step, dict(step, omit=4), step], "expiry": [step, dict(step, time=150)],
        "add": [step, put(edge), step],
    }.get(action, [step])
    return fixture(facts, steps, scope=dict(relations=[1, 2, 3]))


def networks(action):
    facts = [node(1, "project"), node(2, "replica"), node(7, "concept", "设备"),
             node(8, "concept", "服务器"), node(21, "device"), node(31, "person"), node(32, "person")]
    edge = link(1, 21, "concept_of", 7)
    wrong = link(9, 7, "concept_of", 21)
    plain = link(1, 21, "requires", 1)
    layer = dict(type="layer", object=21, layer="devices")

    def walk(i, kind=None, direction="outgoing", width=16):
        step = dict(kind=kind, direction=direction)
        return query("explore", walk={"root": ref(i), "steps": [step], "repeat": False},
                     budget=dict(BUDGET, output=width))

    route = query("dependency_route", reverse=False, budget=BUDGET, **{"from": ref(1), "to": ref(21)})
    more = query("resume", cursor="$cursor", budget=BUDGET)
    reopen = dict(reopen=True)
    relation = query("relation", at=STAMP, id=1)
    if action.startswith("cursor-"):
        facts += [plain, link(2, 21, "requires", 2)]
    extras = {
        "levels": [layer, dict(layer, layer="rooms"), dict(layer, layer="services")],
        "concepts": [link(1, 7, {"related": "包含"}, 8)], "membership": [edge],
        "category": [edge, link(2, 1, "concept_of", 7)], "agreement": [agreement()],
        "private-agreement": [agreement()], "relation-time": [dict(plain, until=150)],
        "persist": [layer, edge, attr(21, 8, "GB", "ram"), dict(type="wiki", object=21, text="备份设备")],
    }
    facts.extend(extras.get(action, []))
    series = {
        "levels": [details(21)], "concept-layer": [put(dict(layer, object=7)), details(7)],
        "concepts": [walk(7)], "bridge": [put(link(1, 21, {"related": "部署"}, 7)), walk(21)],
        "membership": [walk(7, "concept_of", "incoming"), walk(21, "concept_of")],
        "reverse-link": [put(wrong)], "category": [route], "agreement": [details(21)],
        "private-agreement": [dict(details(21), viewer=True)], "mixed-agreement": [put(agreement(True))],
        "subject": [dict(details(21), old=True, viewer=True)],
        "cursor-task": [walk(21, width=1), dict(more, task="other"), more],
        "cursor-change": [walk(21, width=1), put(link(3, 21, "requires", 31)), more],
        "cursor-reopen": [walk(21, width=1), reopen, more, walk(21)],
        "atomic": [put(plain, wrong), walk(21)], "hosted-concept": [put(link(2, 7, "hosted_on", 21))],
        "bad-copy": [put(link(2, 21, "has_copy", 2))], "relation-time": [relation, dict(relation, time=150)],
        "persist": [details(21), reopen, details(21)], "zero": [walk(21, width=0)],
    }
    return fixture(facts, series[action], scope=dict(objects=[21]))


BUILD = dict(responsibility=responsibility, impact=impact, filter=filtering, patterns=patterns, networks=networks)


def run(case, r):
    if case["suite"] == "design":
        config = BUILD[case["family"]](case["action"])
    else:
        config = {"action": case["action"]}
    config["suite"] = case["suite"]
    r["fixture"] = config
    raw = subprocess.check_output([BINARY], input=json.dumps(config), text=True, timeout=40)
    r.update(json.loads(raw))
