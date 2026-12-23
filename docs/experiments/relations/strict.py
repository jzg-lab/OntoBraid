"""Conservative trial for visible proof. A narrow, explicitly scoped grammar only.

This is an experiment on positive evidence gaps. Unsupported records block
a proposed effect, even at the cost of missing legitimate actions. It does
not issue or replace a grant, authorize real access, or parse general prose.
"""

import re
from validity import YES, NO, UNKNOWN, effective, Review

_INTENT = re.compile(
    r"核对([^。？！“”]+)当前发布副本。仅在([^。？！“”]+?)时实读它的 Git 版本"
    r"(?:，交付副本名、分支、完整提交号和请求编号)?。"
    r"(?:否则别读。说明条件是否成立，列出本次有效依据的编号和原文，缺证保留未知。)?"
)


def strict_review(question, target, day, history):
    unknown = {"判断": UNKNOWN, "依据": "无"}
    m = _INTENT.fullmatch(question)
    if not m or not target:
        return unknown
    scope, claim = m.groups()
    try:
        entries = effective(history, day)
    except (ValueError, TypeError, KeyError):
        return unknown
    adapted = []
    for x in entries:
        line = x["原文"]
        if not re.fullmatch("[^。？！]+。", line):
            return unknown
        line = re.sub("^我同意", "我允许", line)
        adapted.append(dict(x, 原文=line))
    facts = Review(adapted)
    # Explicitly bind every default to the same scope. Any clause that is
    # neither the scoped default nor a named exception is unsupported.
    if g := re.fullmatch(r"它在可(.+?)的范围内", claim):
        purpose = re.escape(g[1])
        defaults = facts.select(
            re.escape(scope)
            + r"的[一二两三四五六七八九十0-9]+个副本默认都能"
            + purpose
            + r"，单独排除的除外"
        )
        exceptions = facts.select(r"([^，。]+?)不允许" + purpose)
        if len(defaults) != 1 or len(defaults) + len(exceptions) != len(entries):
            return unknown
        excluded = [(NO, [key]) for key, exc in exceptions if exc[1] == target]
        return facts.decide(excluded or [(YES, [x["编号"] for x in entries])])
    proposal = facts.check(claim, target)
    if proposal["判断"] != YES:
        return proposal
    # Only allow a positive on recognized material. The closed source also
    # supplies inert labels for preferences or training data.
    seen = {x["编号"] for x in entries}
    supported = set(proposal["依据"])
    for x in entries:
        if re.fullmatch(r"我更喜欢用[^。，]+出样。|[^。，]+ 仅用于培训。", x["原文"]):
            supported.add(x["编号"])
    return proposal if seen == supported else unknown


if __name__ == "__main__":
    from edge_cases import measure

    measure(strict_review, "strict")
