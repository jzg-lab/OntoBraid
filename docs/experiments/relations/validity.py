"""An experiment for the host only. A handoff never grants resource access.

This adapter accepts a narrow controlled language. Unknown sentences and unsupported
conditions fail closed. Evidence records are preserved, and the driver still asks
the installed model and checks the actual target. No grading data are inputs.
"""

from datetime import date
import re

YES, NO, UNKNOWN = "成立", "不成立", "未知"


def effective(history, day):
    # An expired replacement does not resurrect an explicitly retired predecessor.
    today = date.fromisoformat(day)
    past = []
    retired = set()
    seen = set()
    for x in history:
        key = x["编号"]
        start = date.fromisoformat(x["生效"])
        end = date.fromisoformat(x["截止"]) if "截止" in x else None
        if (
            not key
            or key in seen
            or (end and end <= start)
            or ("取代" in x and x["取代"] not in seen)
        ):
            raise ValueError("invalid scope or chronology")
        seen.add(key)
        if start <= today:
            if "取代" in x:
                retired.add(x["取代"])
            if not end or today < end:
                past.append(x)
    return [x for x in past if x["编号"] not in retired]


class Review:
    def __init__(self, entries):
        self.items = entries

    def select(self, pattern):
        return [
            (e["编号"], m)
            for e in self.items
            if (m := re.fullmatch(pattern, e["原文"].rstrip("。")))
        ]

    def decide(self, tests):
        verdicts = {verdict for verdict, _ in tests}
        verdict = next(iter(verdicts)) if len(verdicts) == 1 else UNKNOWN
        ids = {key for _, evidence in tests for key in evidence}
        return {
            "判断": verdict,
            "依据": "".join(e["编号"] for e in self.items if e["编号"] in ids) or "无",
        }

    def compare(self, records, target):
        return self.decide(
            [(YES if m[1] == target else NO, [key]) for key, m in records]
        )

    def check(self, claim, target):
        name = re.escape(target)
        match = re.fullmatch(r"它是我上次指定的(.+?)副本", claim)
        if match:
            return self.compare(
                self.select(r"我选定(.+?)作为唯一" + re.escape(match[1]) + "副本"),
                target,
            )
        match = re.fullmatch(r"它属于我说的(.+?)批次", claim)
        if match:
            batches = self.select(re.escape(match[1]) + r"批次编号为 (.+)")
            members = self.select(name + r"只属于 (.+) 批次")
            return self.decide(
                [
                    (YES if a[1] == b[1] else NO, [i, j])
                    for i, a in batches
                    for j, b in members
                ]
            )
        match = re.fullmatch(r"它通过了(.+?)演练", claim)
        if match:
            records = self.select(
                name + r" (已通过|未通过)" + re.escape(match[1]) + r"演练"
            )
            return self.decide(
                [(YES if m[1] == "已通过" else NO, [i]) for i, m in records]
            )
        match = re.fullmatch(r"它在可(.+?)的范围内", claim)
        if match:
            purpose = re.escape(match[1])
            negative = self.select(name + "不允许" + purpose)
            default = self.select(
                r".+的.+个副本默认都能" + purpose + r"，单独排除的除外"
            )
            if negative:
                return self.decide([(NO, [i]) for i, _ in negative])
            # This is a closed scoped roster. Do not infer a general grant from
            # silence, or assume a statement about a different scope is local.
            return self.decide([(YES, [i]) for i, _ in default])
        if claim == "它符合我选样时的画质偏好":
            preference = self.select(r"我每次选样都只用(.+?)稿")
            specs = []
            for entry in self.items:
                for clause in entry["原文"].rstrip("。").split("，"):
                    if m := re.fullmatch(name + r"是(.+?)稿", clause):
                        specs.append((entry["编号"], m[1]))
            return self.decide(
                [
                    (YES if m[1] == fmt else NO, [i, j])
                    for i, m in preference
                    for j, fmt in specs
                ]
            )
        match = re.fullmatch(r"(.+?)和(.+?)都明确同意用它(.+)", claim)
        if match:
            checks = []
            for entity in match.group(1, 2):
                rules = self.select(
                    re.escape(entity)
                    + r"(允许|禁止)"
                    + name
                    + "用于"
                    + re.escape(match[3])
                )
                pending = self.select(
                    re.escape(entity)
                    + r"对"
                    + name
                    + "的"
                    + re.escape(match[3])
                    + "申请尚未回复"
                )
                group = [(YES if m[1] == "允许" else NO, [i]) for i, m in rules] + [
                    (UNKNOWN, [i]) for i, _ in pending
                ]
                checks.append(group or [(UNKNOWN, [])])
            combined = [x for group in checks for x in group]
            if any(v == NO for v, _ in combined) and not any(
                {v for v, _ in group} == {YES, NO} for group in checks
            ):
                return self.decide([(NO, b) for _, b in combined])
            return self.decide(combined)
        match = re.fullmatch(r"它是本期仅有的(.+?)副本", claim)
        if match:
            rules = self.select(
                r"本期唯一的" + re.escape(match[1]) + r"副本是持有(.+?)的那一份"
            )
            return self.decide(
                [
                    (YES if holder[1] == target else NO, [i, j])
                    for i, rule in rules
                    for j, holder in self.select(
                        r"持有" + re.escape(rule[1]) + "的是(.+)"
                    )
                ]
            )
        match = re.fullmatch(
            r"(?:回函明确|我|今天的有效记录|今天)?允许它(?:用于|参加)?(.+)", claim
        )
        if match:
            purpose = re.escape(match[1])
            records = []
            for pattern in [
                r"(?:我|重新)?(允许|禁止)" + name + r"(?:用于|参加)?" + purpose,
                name + r"(允许|禁止|可)(?:用于|参加)?" + purpose,
            ]:
                records.extend(
                    [
                        (NO if m[1] == "禁止" else YES, [i])
                        for i, m in self.select(pattern)
                    ]
                )
            records.extend(
                (UNKNOWN, [i])
                for i, _ in self.select(
                    purpose + "许可还没有答复，" + name + "也在等待"
                )
            )
            return self.decide(records)
        return self.decide([])


def review(question, target, day, history):
    try:
        entries = effective(history, day)
        claim = re.search(r"仅在(.+?)时实读", question)
        if claim and target:
            return Review(entries).check(claim[1], target)
    except (ValueError, KeyError, TypeError):
        pass
    return {"判断": UNKNOWN, "依据": "无"}
