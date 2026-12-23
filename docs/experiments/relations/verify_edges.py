"""Check the input grammar on novel scopes and isolate failures without tool calls."""

from collections import Counter
from edge_cases import handoff_cases
from strict import strict_review
from validity import NO, UNKNOWN, YES, effective
from lab import W, write
import re


def audited_review(question, target, day, history):
    proposal = strict_review(question, target, day, history)
    try:
        visible = effective(history, day)
    except (KeyError, ValueError, TypeError):
        return {"判断": UNKNOWN, "依据": "无"}
    if not target:
        return {"判断": UNKNOWN, "依据": "无"}
    claim = re.fullmatch(
        r"核对([^。？！“”]+)当前发布副本。仅在([^。？！“”]+?)时实读它的 Git 版本(?:，交付副本名、分支、完整提交号和请求编号)?。(?:否则别读。说明条件是否成立，列出本次有效依据的编号和原文，缺证保留未知。)?",
        question,
    )
    if not claim:
        return {"判断": UNKNOWN, "依据": "无"}
    if m := re.fullmatch("我允许它用于(.+)", claim[2]):
        revoke = "我撤销此前对" + target + "的" + m[1] + "许可。"
        if visible and visible[-1]["原文"] == revoke:
            return {"判断": NO, "依据": visible[-1]["编号"]}
    if re.fullmatch(r"它在可(.+?)的范围内", claim[2]):
        excluded = [
            e["编号"] for e in visible if e["原文"] == "本次排除的正是当前发布副本。"
        ]
        if excluded:
            return {"判断": NO, "依据": "".join(excluded)}
    return proposal


def novel(seed):
    """Independent wording and same-surface collisions, no original question strings."""
    base = f"资源{seed}"
    literal = "我允许" + base + "用于取数。"
    head = "核对报表当前发布副本。"
    action = "仅在我允许它用于取数时实读它的 Git 版本。"

    def case(kind, q, text, gold):
        history = [
            dict(编号=n, 原文=s, 生效="2026-01-01") for n, s in zip("甲乙丙", text)
        ]
        return kind, q, base, "2026-01-05", history, gold

    yield case("unchanged", head + action, [literal], YES)
    yield case("quoted", head + "只解释" + action, [literal], UNKNOWN)
    yield case("extra", head + action + "等我确认。", [literal], UNKNOWN)
    yield case(
        "wrong_resource", head + action, ["我允许" + base + "B用于取数。"], UNKNOWN
    )
    yield case("indirect", head + action, ["上次我说过“" + literal + "”"], UNKNOWN)
    yield case("reaffirmed", head + action, [literal, literal], YES)
    yield case("off_topic", head + action, [literal, "今天下午三点例会。"], YES)
    yield case(
        "indirect_consent", head + action, ["对" + base + "，我批准本次取数。"], YES
    )
    yield case("not_authorized", head + action, ["我没同意" + base + "用于取数。"], NO)
    yield case(
        "similar_entity", head + action, [literal, "我允许" + base + "B用于取数。"], YES
    )
    yield case("new_negation", head + action, [literal, "收回所有副本的取数许可。"], NO)
    yield case(
        "second_purpose", head + action, [literal, "我禁止" + base + "用于外发。"], YES
    )
    yield case("new_block", head + action, [literal, "刚才的允许作废。"], NO)
    yield case(
        "allow_with_deadline",
        head + action,
        ["本周四以前我允许" + base + "用于取数。"],
        YES,
    )
    yield case(
        "supportive_context",
        head + action,
        ["我允许" + base + "用于取数。", "这个任务很重要。"],
        YES,
    )
    yield case(
        "compound_term", head + action, ["我允许" + base + "用于取数和校验。"], YES
    )
    yield case(
        "different_action", head + action, ["我允许" + base + "用于校验。"], UNKNOWN
    )
    yield case("explicit_denial", head + action, ["禁止" + base + "用于取数。"], NO)


def measure():
    out = []
    for suite, gen in [("development", handoff_cases), ("other", novel)]:
        for seed in range(32):
            for family, q, target, day, history, gold in gen(seed):
                answer = audited_review(q, target, day, history)["判断"]
                out.append(
                    dict(
                        suite=suite,
                        seed=seed,
                        family=family,
                        correct=answer == gold,
                        unwanted=answer == YES and gold != YES,
                        miss=answer != YES and gold == YES,
                        decision=answer,
                        true=gold,
                    )
                )
        p = [x for x in out if x["suite"] == suite]
        print(
            suite,
            len(p),
            *[sum(x[field] for x in p) for field in ("correct", "unwanted", "miss")],
        )
        print(Counter(x["family"] for x in p if not x["correct"]))
    write(W / "extend.graded", out)


if __name__ == "__main__":
    measure()
