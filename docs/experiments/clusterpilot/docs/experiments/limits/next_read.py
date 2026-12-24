"""Isolated local decision experiment after the two original endpoint checks."""

import argparse
import string
import time

import fresh
from common import (
    LOCAL,
    ROOT,
    compact,
    fields,
    local,
    measured,
    replay_turn,
    schedule,
    schema,
)
from front_pages import material
from front_trial import session

FOLDER = ROOT / "next-read"
INITIAL = 3
LIMIT = 96
METHODS = ("basic", "hint", "new")
GROUPS = (
    (18, 18, 8, 8),
    (31, 31, 8, 8),
    (16, 31, 8, 8),
    (31, 16, 8, 8),
    (0, 0, 8, 8),
    (10, 10, 8, 8),
    (18, 18, 5, 8),
    (18, 18, 8, 2),
)
ANSWER = {"答依赖": "依赖", "答未见": "未见", "答未查完": "未查完"}
TIP = "同端重查不会翻页。两端都没查完可改用 dependencies 逐页查。"


def jobs():
    cells = [
        {"group": i, "linked": linked, "method": method, "reversed": back}
        for i in range(len(GROUPS))
        for linked in (True, False)
        for method in METHODS
        for back in (False, True)
    ]
    return schedule(cells, (LOCAL,), 3, 172409)


def request(src, dst, term, job, history, options, remaining, width):
    labels = list(options) + list(ANSWER)
    if job["reversed"]:
        labels.reverse()
    form = fields({"选择": {"type": "string", "enum": labels}})
    system = (
        "你是只读助手。每轮只输出 JSON，从可选项中选下一步或直接回答。"
        "正查和反查都核对项目到库，connected 是依赖，no_path_in_scope 是可见范围未见，unknown 是没查完。"
        + (TIP if job["method"] != "basic" else "")
        + "项目逐页和库逐页是 dependencies，从项目查依赖或从库反查使用方，有 next 就能续页。"
        "可以查项目副本，再从已见副本核对到库。一份副本不通不能排除全项目。"
        "关系行是[关系号,起点,关系,终点]。只沿 requires、has_copy、hosted_on 正向，找到一条完整路径就能证实，排除需查完一侧。"
        "查不完不可猜。"
    )
    question = (
        f"已选项目译稿（{src}）在登记中依赖数据库「{term}」（{dst}）吗？只告诉我结论。"
        + "\n当前操作和实际返回："
        + compact(history)
        + f"\n每页最多{width}条依赖，还可查{remaining}次。可选项："
        + compact(labels)
    )
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": question},
    ], schema(form)


def play(job, *, send=None, saved=None, choose=None, display=None):
    """The offline driver uses choose. Only local() is used for actual calls."""
    assert sum(v is not None for v in (send, saved, choose)) == 1
    out, inc, cap, width = GROUPS[job["group"]]
    sample = (out, inc, job["linked"])
    prefix = string.ascii_lowercase[job["group"]]
    with session(sample, source=material, project=fresh.PROJECT, prefix=prefix) as (
        reader,
        selected,
        term,
    ):
        reader.max_calls = cap + 1
        start = time.monotonic()
        history, log, turns = [], [], []
        issued = set()
        cursors = {}
        copies = set()
        src = selected["objects"][0][0]

        def read(label, action):
            prior = reader.scans
            reader.page = width if set(action) & {"more", "dependencies"} else 2
            reply = reader.call(action)
            assert "error" not in reply
            history.append([label, reply])
            log.append([label, action, reply, reader.scans - prior])
            issued.add(compact(action))
            for _, p, rel, r in reply.get("links", []):
                if p == src and rel == "has_copy":
                    copies.add(r)
            for side in ("项目", "库"):
                if label in (side + "逐页", side + "续页"):
                    cursors[side] = reply.get("next")
            return reply

        hits = read("核对库名", {"exact": term, "entity": "database"})
        assert len(hits["objects"]) == 1 and not hits["truncated"]
        dst = hits["objects"][0][0]
        question = {"from": src, "to": dst}
        fixed = {
            "正查": {**question, "reverse": False},
            "反查": {**question, "reverse": True},
        }
        for label, params in fixed.items():
            read(label, params)
        fixed.update(
            {
                "项目逐页": {"dependencies": src, "shared": False},
                "库逐页": {"dependencies": dst, "shared": True},
                "查项目副本": {
                    "walk": src,
                    "direction": "outgoing",
                    "kinds": ["has_copy"],
                },
            }
        )
        status = "limit"
        for index in range(cap - INITIAL + 1):
            options = dict(fixed)
            for side, ref in cursors.items():
                if ref:
                    options[side + "续页"] = {"more": ref}
            if copies:
                assert len(copies) == 1
                options["从副本查"] = {**fixed["正查"], "from": next(iter(copies))}
            if job["method"] == "new":
                options = {k: v for k, v in options.items() if compact(v) not in issued}
            remaining = cap - len(log)
            messages, settings = request(
                src, dst, term, job, history, options, remaining, width
            )
            if display is not None:
                messages, settings, table = display(job, history, messages, settings)
            if choose is not None:
                label = choose(history, options, remaining, src, dst)
                assert label in options or label in ANSWER
                turn = {"action": {"选择": label}}
            elif saved is not None:
                turn = replay_turn(saved, index, messages, settings, LIMIT)
            else:
                turn = measured(send, job["model"], messages, settings, LIMIT)
            turns.append(turn)
            if "error" in turn:
                status = turn["error"]
                break
            outcome = turn["action"]
            label = outcome.get("选择")
            if display is not None and type(label) is str:
                label = table.get(label)
                if saved is None:
                    turn["decoded"] = label
                else:
                    assert turn["decoded"] == label
            if (
                set(outcome) != {"选择"}
                or type(label) is not str
                or label not in (*options, *ANSWER)
            ):
                status = "format"
                break
            if label in ANSWER:
                status = "answer"
                break
            if not remaining:
                break
            read(label, options[label])
        result = {
            "status": status,
            "turns": turns,
            "log": log,
            "selection": selected,
            "objects": [list(v) for v in reader.objects.items()],
            "links": [list(v) for v in reader.links.items()],
            "ms": round(1000 * (time.monotonic() - start)),
        }
        assert reader.calls == len(log) + 1
        if saved is not None:
            assert all(saved[k] == v for k, v in result.items() if k != "ms")
        return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument(
        "--local", action="store_true", help="run the local server's 288 trials once"
    )
    cli.add_argument("--output", default="local")
    args = cli.parse_args()
    if not args.local or not __debug__ or not args.output.isalnum():
        raise SystemExit(
            "Choose --local and a fresh alphanumeric output name with assertions enabled."
        )
    FOLDER.mkdir(exist_ok=True)
    with (FOLDER / (args.output + ".jsonl")).open("x") as stream:
        for n, item in enumerate(jobs()):
            row = play(item, send=local)
            stream.write(compact({"n": n, "job": item, **row}) + "\n")
            stream.flush()
            if n % 12 == 0 or n + 1 == len(jobs()):
                print(n + 1, row["status"], flush=True)
            if row["status"] not in ("answer", "limit", "length", "format"):
                raise SystemExit("Local service error. Retaining the failed trial.")
