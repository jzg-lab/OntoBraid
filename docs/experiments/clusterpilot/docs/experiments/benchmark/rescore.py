"""Independent grading revisions. Keep the original result, reference every original by digest.

A new rubric does not justify calling a model again. Only changed judgments are
saved, together with the digest of the complete recomputed score sheet.
"""
import copy
import re

import grading
import protocol as p

REVISIONS = p.HERE / "revisions"


def revision_path(tag, judge):
    p.directory(tag)
    p.check(re.fullmatch("[a-f0-9]{64}", judge), "判卷器摘要")
    return REVISIONS / judge / (tag + ".json")


def rescore(tag, reason):
    p.check(reason.strip(), "请说明为什么需要重新判卷")
    run = p.load_run(tag, rescore=False, original=True)
    old = run["protocol"]["source"]["judge"]
    current = p.judge_version(run["bank"])
    p.check(old != current, "本批次已使用当前判卷器，可直接 audit")
    rows = p.replay(tag, run["bank"], run["protocol"]["repeat"])
    previous = run["metrics"]["events"]
    p.check(len(previous) == len(rows), "新旧尝试数不一致")
    changed = []
    for before, after in zip(previous, rows):
        p.check((before["id"],before["attempt"]) == (after["id"],after["attempt"]), "题号或轮次改变")
        # Newly added display fields need no copies of old rows.
        if any(before[k] != after.get(k) for k in before):
            changed.append(dict(id=after["id"], attempt=after["attempt"], before=before, after=after))
    metrics = grading.summarize(rows)
    p.check(not metrics["stability"].get("error"), "复算有异常，保留原判")
    rev = dict(tag=tag, reason=reason, created=p.timestamp(), original=old, judge=current,
               seal=p.sha(p.directory(tag)/"evidence.sha256"), changed=changed,
               results=p.fingerprint(metrics))
    file = revision_path(tag, current)
    file.parent.mkdir(parents=True, exist_ok=True)
    p.write(file, rev)
    print(tag, "原件不变，判分变化", len(changed), "次", sorted({row["id"] for row in changed}))


def adopt(tag, bank, original, protocol):
    current = p.judge_version(bank)
    old = protocol["source"]["judge"]
    if current == old:
        return original, None
    path = revision_path(tag, current)
    if not path.is_file():
        return original, None
    rev = p.read(path)
    p.check((rev["tag"],rev["original"],rev["judge"]) == (tag, old, current)
            and rev["seal"] == p.sha(p.directory(tag)/"evidence.sha256"), "复算版本与原件不符")
    rows = copy.deepcopy(original["events"])
    cases = {c["id"]: c for c in bank["cases"]}
    by_key = {(r["id"], r["attempt"]):r for r in rows}
    for change in rev["changed"]:
        key = change["id"],change["attempt"]
        row = by_key[key]
        p.check(row == change["before"] and (change["after"]["id"], change["after"]["attempt"]) == key,
                "复算记录与原判不符")
        row.update(change["after"])
    for row in rows:
        c = cases[row["id"]]
        row.setdefault("family", c.get("family", c["suite"]))
        row.setdefault("pair", c.get("pair"))
    result = grading.summarize(rows)
    p.check(p.fingerprint(result) == rev["results"], "复算摘要不符")
    return result, rev
