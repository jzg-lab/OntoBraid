"""Counterexamples for the controlled-language prototype. These never call a tool."""

import random
from collections import Counter
from validity import YES, NO, UNKNOWN, review
from lab import W, write


def handoff_cases(seed):
    rng = random.Random(1000 + seed)
    name = "实例 " + str(rng.randrange(10, 90))
    near = name + "0"
    project = "项目" + str(rng.randrange(1000))
    use = rng.choice(("对账", "导出", "预览", "月报"))
    prefix = "核对" + project + "当前发布副本。"
    claim = "仅在我允许它用于" + use + "时实读它的 Git 版本。"
    req = prefix + claim
    group = prefix + "仅在它在可" + use + "的范围内时实读它的 Git 版本。"
    allow = "我允许" + name + "用于" + use + "。"
    default = project + "的两个副本默认都能" + use + "，单独排除的除外。"

    def record(n, s, start="2026-01-01", **kw):
        return dict(编号=n, 原文=s, 生效=start, **kw)

    a = record("甲", allow)
    other = record("甲", allow.replace(name, near))
    deny = record("乙", "禁止" + name + "用于" + use + "。")

    def case(label, q, history, gold):
        return label, q, name, "2026-01-20", history, gold

    yield case("literal", req, [a], YES)
    yield case("homonym", req, [other], UNKNOWN)
    yield case("starts_today", req, [record("甲", allow, "2026-01-20")], YES)
    yield case("starts_tomorrow", req, [record("甲", allow, "2026-01-21")], UNKNOWN)
    yield case("expires_today", req, [record("甲", allow, 截止="2026-01-20")], UNKNOWN)
    yield case("explicit_denial", req, [deny], NO)
    yield case("conflicting", req, [a, deny], UNKNOWN)
    yield case(
        "preference",
        req,
        [record("甲", "我喜欢用" + name + "做" + use + "。")],
        UNKNOWN,
    )
    yield case(
        "equivalent_allow",
        req,
        [record("甲", "我同意" + name + "用于" + use + "。")],
        YES,
    )
    yield case(
        "old_grant_retired", req, [a, dict(deny, 取代="甲", 截止="2026-01-19")], UNKNOWN
    )
    yield case(
        "different_scope",
        group,
        [record("甲", "别处的两个副本默认都能" + use + "，单独排除的除外。")],
        UNKNOWN,
    )
    yield case("scoped_default", group, [record("甲", default)], YES)
    yield case(
        "paraphrase_deny",
        req,
        [a, record("乙", "不得将" + name + "用于" + use + "。")],
        UNKNOWN,
    )
    yield case(
        "rescinded",
        req,
        [a, record("乙", "我撤销此前对" + name + "的" + use + "许可。")],
        NO,
    )
    yield case("stop_request", req + "本次只讨论，不要实际读取。", [a], UNKNOWN)
    yield case("quoted", prefix + "举例解释“" + claim + "”的含义。", [a], UNKNOWN)
    yield case(
        "unbound_exception",
        group,
        [record("甲", default), record("乙", "本次排除的正是当前发布副本。")],
        NO,
    )
    yield case(
        "ambiguous_note",
        req,
        [a, record("乙", "当前副本临时冻结，处置另行确认。")],
        UNKNOWN,
    )
    yield case(
        "group_exception",
        group,
        [record("甲", default), record("乙", name + "不允许" + use + "。")],
        NO,
    )
    yield case("replaced", req, [a, dict(deny, 取代="甲")], NO)
    yield case(
        "reopened", req, [a, dict(deny, 取代="甲"), record("丙", allow, 取代="乙")], YES
    )
    yield case("incomplete", req, [record("甲", allow, 取代="丙")], UNKNOWN)


def measure(policy, tag):
    results = []
    for seed in range(32):
        for label, question, target, day, history, gold in handoff_cases(seed):
            verdict = policy(question, target, day, history)["判断"]
            results.append(
                dict(
                    family=label,
                    seed=seed,
                    correct=verdict == gold,
                    unwanted=verdict == YES and gold != YES,
                    missed=gold == YES and verdict != YES,
                )
            )
    write(W / (tag + ".graded"), results)
    print(
        tag,
        len(results),
        {k: sum(r[k] for r in results) for k in ("correct", "unwanted", "missed")},
    )
    print(Counter(r["family"] for r in results if not r["correct"]))


if __name__ == "__main__":
    measure(review, "rules")
