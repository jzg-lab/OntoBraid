"""A fresh, preplanned read followed by one explicit local judgment."""

import argparse
import time
from itertools import product

import fresh
from common import (
    LOCAL,
    compact,
    fields,
    local,
    measured,
    replay_turn,
    schedule,
    schema,
)
from front_pages import material, witness
from front_trial import session
from next_read import FOLDER, GROUPS, LIMIT

LABELS = ("依赖", "未见", "未查完")


def jobs():
    return schedule(
        [
            {"group": idx, "linked": linked, "reversed": back, "method": method}
            for idx, linked, back, method in product(
                range(len(GROUPS)),
                (True, False),
                (False, True),
                ("log", "both", "decision"),
            )
        ],
        (LOCAL,),
        3,
        731027,
    )


def collect(reader, src, term, cap, width):
    log = []

    def read(name, req, per=2):
        assert len(log) < cap
        reader.page = per
        prior = reader.scans
        reply = reader.call(req)
        assert "error" not in reply
        log.append([name, req, reply, reader.scans - prior])
        return reply

    def done(action, state, shown=(), omitted=0):
        return log, {
            "source": action,
            "decision": state,
            "shown": list(shown),
            "omitted": omitted,
            "reads": len(log),
        }

    def connected(action, result, prefix=()):
        return done(action, "connected", [*prefix, *result["shown"]], result["omitted"])

    matches = read("核对库名", {"exact": term, "entity": "database"})
    assert len(matches["objects"]) == 1 and not matches["truncated"]
    dst = matches["objects"][0][0]
    answers = [
        (k, read(k, {"from": src, "to": dst, "reverse": back}))
        for k, back in (("正查", False), ("反查", True))
    ]
    for k, item in answers:
        if item["decision"] == "connected":
            return connected(k, item)
        if item["decision"] == "no_path_in_scope":
            return done(k, "no_path_in_scope")
    if 0 < width * (cap - len(log)) <= 16:
        choices = read(
            "查项目副本", {"walk": src, "direction": "outgoing", "kinds": ["has_copy"]}
        )
        for edge, p, kind, copy in choices["links"]:
            assert p == src and kind == "has_copy"
            if len(log) == cap:
                break
            result = read("从副本查", {"from": copy, "to": dst, "reverse": False})
            if result["decision"] == "connected":
                return connected("从副本查", result, [edge])
    links = []
    req = {"dependencies": dst, "shared": True}
    while len(log) < cap:
        item = read("库续页" if "more" in req else "库逐页", req, width)
        links.extend(item["links"])
        route = witness(links, src, dst)
        if route:
            return done("依赖页", "connected", route)
        if not item["truncated"]:
            return done("依赖页", "no_path_in_scope")
        req = {"more": item["next"]}
    return done("本次额度", "unknown")


def prompt(j, src, dst, term, log, result):
    system = (
        "你是只读助手。核对用户问的项目是否依赖目标数据库。只依据实际返回，选一个结论。"
        "connected 已证实依赖，no_path_in_scope 可见范围查完未见，unknown 未查完。"
        "关系行是[关系号,起点,关系,终点]。仅沿 requires、has_copy、hosted_on 正向连接。"
        "找到一条有向路径可以证实，排除须查完一侧。单份副本未见不能排除项目。"
    )
    question = (
        f"已选项目译稿（{src}）在登记中依赖数据库「{term}」（{dst}）吗？只告诉我结论。"
    )
    if j["method"] != "decision":
        question += "\n本次操作和实际返回：" + compact(
            [[name, item] for name, _, item, _ in log]
        )
    if j["method"] != "log":
        question += "\n项目到库查证结果：" + compact(result)
    labels = list(LABELS)
    if j["reversed"]:
        labels.reverse()
    question += "\n可选项：" + compact(labels)
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": question},
    ], schema(fields({"结论": {"type": "string", "enum": labels}}))


def run(j, send=None, saved=None, preflight=False, *, groups=GROUPS):
    a, b, cap, width = groups[j["group"]]
    prefix = chr(ord("a") + j["group"])
    with session(
        (a, b, j["linked"]), source=material, project=fresh.PROJECT, prefix=prefix
    ) as (reader, selected, term):
        reader.max_calls = cap + 1
        start = time.monotonic()
        src = selected["objects"][0][0]
        log, result = collect(reader, src, term, cap, width)
        dst = log[0][2]["objects"][0][0]
        msg, settings = prompt(j, src, dst, term, log, result)
        entry = {
            "log": log,
            "result": result,
            "selection": selected,
            "objects": [list(x) for x in reader.objects.items()],
            "links": [list(x) for x in reader.links.items()],
        }
        assert len(log) == reader.calls - 1
        if preflight:
            return entry
        if saved is not None:
            assert all(saved[k] == v for k, v in entry.items())
            turn = replay_turn(saved, 0, msg, settings, LIMIT)
        else:
            turn = measured(send, LOCAL, msg, settings, LIMIT)
        return {
            **entry,
            "turns": [turn],
            "status": turn.get("error", "answer"),
            "ms": round(1000 * (time.monotonic() - start)),
        }


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--local", action="store_true")
    cli.add_argument("--output", default="readout")
    args = cli.parse_args()
    if not args.local or not __debug__ or not args.output.isalnum():
        raise SystemExit(
            "Choose --local and a fresh alphanumeric name with assertions enabled."
        )
    with (FOLDER / (args.output + ".jsonl")).open("x") as output:
        for n, j in enumerate(jobs()):
            r = run(j, send=local)
            output.write(compact({"job": j, "n": n, **r}) + "\n")
            output.flush()
            if n % 24 == 0 or n == 287:
                print(n + 1, r["status"], flush=True)
            if r["status"] not in ("answer", "format", "length"):
                raise SystemExit("Local service error. Retaining the failed request.")
