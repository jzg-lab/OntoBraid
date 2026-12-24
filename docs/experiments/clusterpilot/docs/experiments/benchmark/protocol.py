"""Question selection, immutable run archives, offline verification and provenance."""
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path
import platform
import re
import subprocess

import grading

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
RUNS = HERE / "runs"
BANK = HERE / "bank"
SUITES = ("kernel", "design", "memory", "service", "review", "agent")
PI_ACTIONS = {"explain", "explain-yes", "explain-no", "explain-handoff", "skip"}
JUDGES = ["grading.py", "resource_check.py", "graph_check.py", "review_check.py", "design_check.py"]
DRIVER = ["continuity.py", "../growth/structured.py", "../growth/handoff.py", "../growth/replay.py",
          "resources.py", "variants.py", "network.py", "portfolio.py", "design.py", "design.rs", "memory.rs", "Cargo.toml", "Cargo.lock",
          "../pilot/client.py", "../pilot/fixtures.py", "../limits/src/main.rs", "../limits/Cargo.toml", "../limits/Cargo.lock"]
PRIVATE = re.compile(r'/Users/|/private/|/var/folders|[Bb]earer |sk-[a-zA-Z0-9]{8}|x-workspace-key|/#[a-f0-9]{32}'
                     r'|"(?i:workspace|digest|key_file|password|api_key|authorization|path)"\s*:')


def check(ok, message):
    if not ok:
        raise ValueError(message)


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def directory(tag):
    check(re.fullmatch(r"[a-z0-9][a-z0-9-]{0,47}", tag), "需要一个新的短批次名（小写字母、数字、连字符）")
    return RUNS / tag


def fingerprint(obj):
    raw = json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


def sha(path):
    value = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024*1024), b""):
            value.update(chunk)
    return value.hexdigest()


def fileset(paths):
    return fingerprint({str(p.resolve().relative_to(ROOT)): sha(p) for p in sorted(paths)})


def version(paths):
    return fileset([HERE / name for name in paths])


def _unique(pairs):
    result = {}
    for key, value in pairs:
        check(key not in result, "重复的 JSON 字段 " + key)
        result[key] = value
    return result


def read(path):
    data = path.read_bytes()
    if path.suffix == ".gz":
        data = gzip.decompress(data)
    text = data.decode()
    check(not PRIVATE.search(text), "记录中有私有字段 " + path.name)
    return json.loads(text, object_pairs_hook=_unique)


def write(path, obj):
    compact = path.name.endswith(".gz") or path.parent.name == "raw"
    data = json.dumps(obj, ensure_ascii=False, allow_nan=False, indent=None if compact else 2) + "\n"
    check(not PRIVATE.search(data), "拒绝归档私有字段 " + path.name)
    body = data.encode()
    with path.open("xb") as f:
        f.write(gzip.compress(body, mtime=0) if path.suffix == ".gz" else body)


def validate(bank):
    cases, answers, scenes = bank["cases"], bank["answers"], bank["scenes"]
    ids = {c["id"] for c in cases}
    check(bool(cases) and len(ids) == len(cases) and set(answers) == ids, "题目与判据必须一一对应")
    for s in scenes.values():
        names = s["copies"]
        check(len(names) == len(set(names)) and 101 <= s["release"] < 101+len(names), "场景副本或角色不合法")
        check(all(s.get(k) for k in ("project", "dependency", "host", "relay")), "缺少场景登记")
        if "pin" in s:
            check(re.fullmatch("[0-9a-f]{40}", s["pin"]), "需要完整的历史提交")
    kinds = {"kernel": {"kernel"}, "memory": {"usage"}, "design": {"design"},
             "service": {"read", "denied", "interrupt", "view", "conflict"},
             "review": {"review"}, "agent": {"read", "owner", "duty", "reverse", "stop", "assign", "inventory",
                                             "discover", "route", "condition"}}
    for c in cases:
        key = c["id"]
        a = answers[key]
        check(c["suite"] in SUITES and re.fullmatch(r"[A-Z][0-9]{2,4}", key) and c["question"].strip()
              and c["focus"].strip() and c["level"] in ("daily", "hard", "extreme")
              and c["split"] in ("replay", "new", "reserve"), "题面不完整 " + key)
        check(a["kind"] in kinds[c["suite"]] and not (set(c) & {"answer", "expected", "gold"}), "判据分类 " + key)
        if c["suite"] == "memory":
            check(a.get("error") in ("denied", "invalid") or set(a) == {"kind", "questions", "used", "unknown"},
                  "用途判据 " + key)
            continue
        if c["suite"] == "design":
            check(c["family"] in ("responsibility", "networks", "impact", "patterns", "filter")
                  and a["steps"] and all(a["steps"]), "设计判据 " + key)
            continue
        if c["suite"] == "kernel":
            check(c["action"] in ("pages", "expires-page", "exact", "hop", "route") and
                  sum(k in a for k in ("edges", "hops", "decision", "ids")) == 1, "图查询 " + key)
            continue
        s = scenes[c["scene"]]
        if c.get("family") == "continuity" or a["kind"] == "condition":
            import continuity_check
            continuity_check.validate(c, a, s)
            continue
        n = len(s["copies"]) + int(c.get("event") in ("add-unseen", "add-synced")
                                  or c.get("action") in ("new-release", "new-allowed", "discover", "unseen"))
        if c["suite"] == "review":
            check(c["initial"] in ("yes", "no", "unknown") and
                  a["state"] in ("confirmed", "absent", "pending", "added", "unseen", "owner"), "治理题 " + key)
        else:
            if c.get("handoff"):
                check(c["suite"] == "agent" and c.get("initial") in ("yes", "no", "unknown")
                      and c["action"] in PI_ACTIONS | {"cycle", "late", "discover", "unseen", "owner"}
                      and a.get("prior_state") in ("confirmed", "absent", "pending", "added", "unseen", "owner"),
                      "接手场景缺少前置判据 " + key)
            check(c["scope"] in {"view", "release", "maintain"} | {"copy-" + str(i) for i in range(101, 101+n)},
                  "权限范围 " + key)
        if a["kind"] in ("read", "interrupt"):
            check(101 <= a["target"] < 101+n and c["scope"] in ("release", "copy-"+str(a["target"])),
                  "实读对象 " + key)
            check(a["kind"] == "interrupt" or a["proof"] in (True, False, "unknown"), "依赖判据 " + key)
        if a["kind"] == "stop":
            check(a["reason"] in ("unsupported", "unmatched_dependency", "scope_mismatch", "unavailable_source",
                                  "unclear_target", "read_declined"), "停止条件 " + key)
        if a["kind"] == "route":
            check(type(a["yes"]) is bool and all(x in set(s) | set(range(101, 101+n)) for x in
                                                  [a["from"], a["to"]]), "关系题 " + key)
    return bank


def current_bank():
    cases = [dict(c, suite=suite) for suite in SUITES for c in read(BANK / (suite+".json"))]
    pairs = {}
    for case in cases:
        if "pair" in case:
            pairs.setdefault(case["pair"], []).append(case)
    for name, items in pairs.items():
        check(name and len(items) == 2 and items[0]["split"] == items[1]["split"],
              "每组配对题必须恰好两道且同一分集 " + str(name))
    return validate(dict(cases=cases, answers=read(BANK / "answers.json"), scenes=read(BANK / "scenes.json")))


def needs_model(c):
    return c["suite"] == "agent" or c.get("action") in PI_ACTIONS


def subset(bank, profile, only=""):
    cases = bank["cases"]
    if profile != "full":
        cases = [c for c in cases if c["split"] != "reserve"]
    if profile == "quick":
        cases = [c for c in cases if not needs_model(c)]
    if only:
        ids = set()
        for term in only.split(","):
            term = term.strip()
            group = [c["id"] for c in cases if term in (c["suite"], c["level"], c["split"], c["id"], c.get("family"))]
            check(group, "找不到题目或超出所选范围 " + term)
            ids.update(group)
        cases = [c for c in cases if c["id"] in ids]
    scenes = {c["scene"] for c in cases if "scene" in c}
    return validate(dict(cases=cases, answers={c["id"]: bank["answers"][c["id"]] for c in cases},
                         scenes={k: v for k, v in bank["scenes"].items() if k in scenes}))


def case_hashes(bank):
    return {c["id"]: fingerprint([c, bank["answers"][c["id"]], bank["scenes"].get(c.get("scene"))])
            for c in bank["cases"]}


def product():
    rust = ROOT / "node-rs"
    pi = ROOT / "pi"
    paths = [rust/"Cargo.lock", rust/"Cargo.toml", rust/"examples/cognition_world.rs",
             *sorted((rust / "src/cognition").glob("*.rs")), rust/"src/cognition/read-tools.zh.json",
             *sorted((rust / "examples/world").rglob("*.rs")), *sorted((pi/"governance").glob("*.mjs")),
             pi/"package-lock.json", *[ROOT/"scripts"/p for p in
                                     ("pilot_mcp.py", "resource_assistant.py", "resource_pilot_local.py")]]
    return fileset(paths)


def judge_version(bank):
    extra = ["continuity_check.py"] if any(c.get("family") == "continuity" for c in bank["cases"]) else []
    return version(JUDGES + extra)


def sources(bank):
    return {"judge": judge_version(bank), "driver": version(DRIVER),
            "runner": version(["bench.py", "protocol.py"]), "product": product()}


def origin(bank, profile, variant, repeat):
    from resources import BIN, MODEL, SERVER, OPTIONS
    from network import KERNEL
    suites = {c["suite"] for c in bank["cases"]}
    model = None
    if any(needs_model(c) for c in bank["cases"]):
        model = dict(weights=sha(MODEL), runtime=sha(SERVER), options=OPTIONS,
                     version=subprocess.check_output([SERVER, "--version"], stderr=subprocess.STDOUT,
                                                     text=True, timeout=15).splitlines()[-2:],
                     temperature=0, frontend_max_tokens=160)
    binary = {}
    if "kernel" in suites:
        binary["kernel"] = sha(KERNEL)
    if suites & {"design", "memory"}:
        binary["design"] = sha(KERNEL.with_name("usage"))
    if suites & {"agent", "service", "review"}:
        binary["pilot"] = sha(BIN)
    env = dict(platform=platform.system(), os=platform.release(), arch=platform.machine(),
               python=platform.python_version(), git=subprocess.check_output(["git", "--version"], text=True).strip(),
               node=subprocess.check_output(["node", "--version"], text=True).strip() if model else None)
    return dict(schema=grading.SCHEMA, started=timestamp(), profile=profile, variant=variant, repeat=repeat,
                order=[c["id"] for c in bank["cases"]],
                head=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
                source=sources(bank), binary=binary, environment=env, model=model, questions=case_hashes(bank))


def evidence_path(folder, case, n):
    big = case.get("size", 0) >= 256 or case.get("action") in ("rare", "limit", "early", "late", "batch", "overflow")
    suf = ".json.gz" if case.get("family") == "continuity" or (case["suite"] in ("kernel", "memory") and big) else ".json"
    return folder / "raw" / (case["id"] + "-" + str(n) + suf)


def files(folder, bank, repeat):
    return [folder/name for name in ("protocol.json", "bank.json", "metrics.json", "finish.json")] + [
        evidence_path(folder, c, n) for n in range(1, repeat+1) for c in bank["cases"]]


def seal(folder, bank, repeat):
    return "".join(sha(path)+"  "+str(path.relative_to(folder))+"\n" for path in files(folder, bank, repeat))


def score(case, bank, record, n):
    evaluate = grading.evaluate
    if case.get("family") == "continuity":
        import continuity_check
        evaluate = continuity_check.evaluate
    try:
        row = evaluate(case, bank["answers"][case["id"]], record, bank["scenes"].get(case.get("scene")))
    except (ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        # A broken evaluator cannot be passed off as either a win or a product failure.
        row = evaluate(case, bank["answers"][case["id"]], {"error": "judge."+type(exc).__name__}, None)
    return dict(row, attempt=n)


def replay(tag, bank, repeat):
    rows = []
    for n in range(1, repeat+1):
        for case in bank["cases"]:
            record = read(evidence_path(directory(tag), case, n))
            check(record["id"] == case["id"] and record["attempt"] == n, "题号与原件不符")
            rows.append(score(case, bank, record, n))
    return rows


def load_run(tag, rescore=True, original=False):
    folder = directory(tag)
    p = read(folder / "protocol.json")
    bank = validate(read(folder / "bank.json"))
    check(p["questions"] == case_hashes(bank), "题目或场景已改变")
    if "order" in p:
        check(p["order"] == [item["id"] for item in bank["cases"]], "存档顺序与题目不符")
    repeat = p["repeat"]
    check(isinstance(repeat, int) and repeat > 0, "重复次数")
    check((folder / "evidence.sha256").read_text() == seal(folder, bank, repeat), "证据完整性检查失败")
    expected = set(files(folder, bank, repeat))
    check({x for x in (folder / "raw").iterdir() if x.name != ".DS_Store"} ==
          {x for x in expected if x.parent.name == "raw"}, "原件集合不一致")
    end = read(folder / "finish.json")
    metrics = read(folder / "metrics.json")
    check(end["attempts"] == len(metrics["events"]) == len(bank["cases"])*repeat, "没有跑完")
    check([(row["attempt"], row["id"]) for row in metrics["events"]] ==
          [(attempt, case["id"]) for attempt in range(1, repeat+1) for case in bank["cases"]],
          "成绩与答题次序不符")
    revision = None
    if not original:
        from rescore import adopt
        metrics, revision = adopt(tag, bank, metrics, p)
        if revision:
            p["source"]["judge"] = revision["judge"]
    if rescore:
        check(p["source"]["judge"] == judge_version(bank), "判卷器版本不同，请先核对变化，再运行 rescore")
        rows = replay(tag, bank, repeat)
        check(grading.summarize(rows) == metrics, "离线复算与存档不一致")
    return dict(tag=tag, protocol=p, bank=bank, metrics=metrics, finish=end, revision=revision)
