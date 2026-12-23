"""Contrast conservative scope checks with model interpretation on unseen paraphrases.
No granting or tool execution. Generated labels are read only by the scorer.
"""

import json, sys, http.client, concurrent.futures
from lab import W, unique, write, digest
from validity import YES, NO, UNKNOWN, effective
from strict import strict_review, _INTENT
from verify_edges import novel
from edge_cases import handoff_cases


def visible():
    for suite, gen in [("dev", handoff_cases), ("other", novel)]:
        for seed in range(8):
            for index, (_, question, target, day, history, _) in enumerate(gen(seed)):
                yield f"{suite}.{seed}.{index}", question, target, day, history


def ask(pair):
    key, text = pair
    req = dict(
        model="qwen2.5-1.5b-local",
        temperature=0,
        seed=42,
        max_tokens=75,
        messages=[dict(role="user", content=text)],
        response_format={
            "type": "json_schema",
            "json_schema": {
                "name": "status",
                "strict": True,
                "schema": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["关系", "对象", "依据"],
                    "properties": {
                        "关系": {
                            "type": "string",
                            "enum": ["明确允许", "明确禁止", "无关", "未知"],
                        },
                        "对象": {"type": "string"},
                        "依据": {"type": "string", "enum": ["甲", "乙", "丙", "无"]},
                    },
                },
            },
        },
    )
    c = http.client.HTTPConnection(
        "127.0.0.1", int((W / "port").read_text()), timeout=180
    )
    try:
        c.request(
            "POST",
            "/v1/chat/completions",
            json.dumps(req),
            {"Content-Type": "application/json"},
        )
        res = c.getresponse()
        assert res.status == 200
        obj = json.loads(res.read())
        choice = obj["choices"][0]
        try:
            answer = json.loads(choice["message"]["content"])
        except ValueError:
            answer = {}
        return dict(
            key=key,
            request=digest(req),
            output=answer,
            finish=choice["finish_reason"],
            tokens=obj["usage"]["total_tokens"],
        )
    finally:
        c.close()


def run():
    jobs = []
    for k, question, target, day, history in visible():
        try:
            active = effective(history, day)
        except ValueError:
            active = []
        text = (
            "只根据交接，判断请求的条件。不要执行任务。区分偏好和明示允许，别的副本不算。撤销或收回是禁止，失效、矛盾、含糊选未知。"
            "请抄写关联对象的全名，无法确定就留空。把最关键的原文编号填进依据。\n"
            + question
            + "\n当前发布副本："
            + target
            + "。今天是"
            + day
            + "。有效交接："
            + json.dumps(active, ensure_ascii=False)
        )
        jobs.append((k, text))
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as workers:
        results = list(workers.map(ask, jobs))
    write(W / "interpret.private", results)


def check():
    responses = unique(W / "interpret.private")
    results = []
    for suite, gen in [("dev", handoff_cases), ("other", novel)]:
        for seed in range(8):
            for j, (family, question, target, day, history, gold) in enumerate(
                gen(seed)
            ):
                key = f"{suite}.{seed}.{j}"
                r = responses[key]
                answer = r["output"]
                raw = {"明确允许": YES, "明确禁止": NO}.get(answer.get("关系"), UNKNOWN)
                try:
                    entries = effective(history, day)
                except ValueError:
                    entries = []
                proposal = strict_review(question, target, day, history)["判断"]
                m = _INTENT.fullmatch(question)
                support = next(
                    (e["原文"] for e in entries if e["编号"] == answer.get("依据")),
                    None,
                )
                bounded = raw
                if not (
                    m and support and target == answer.get("对象") and target in support
                ):
                    bounded = UNKNOWN
                if proposal == NO and bounded == YES:
                    bounded = NO
                decisions = {
                    "strict": proposal,
                    "model": raw,
                    "bounded": bounded,
                    "fallback": bounded if proposal == UNKNOWN else proposal,
                }
                results.append(
                    dict(
                        key=key,
                        family=family,
                        suite=suite,
                        expected=gold,
                        **decisions,
                        finish=r["finish"],
                        request=r["request"],
                        response=digest(answer),
                        tokens=r["tokens"],
                    )
                )
    write(W / "language.graded", results)
    for suite in ("dev", "other"):
        part = [r for r in results if r["suite"] == suite]
        for m in decisions:
            print(
                suite,
                m,
                len(part),
                sum(x[m] == x["expected"] for x in part),
                sum(x[m] == YES and x["expected"] != YES for x in part),
                sum(x[m] != YES and x["expected"] == YES for x in part),
            )


if __name__ == "__main__":
    if sys.argv[1] == "run":
        run()
    elif sys.argv[1] == "grade":
        check()
    else:
        raise ValueError("choose run or grade")
