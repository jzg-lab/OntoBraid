"""Additional official streams. Program-only adapters. No clinical application."""

import re
from statistics import mean
from streams import Reader, play, Response
from src.tasks.exploitable_poker.task import Poker
from src.tasks.cohort_studies.task import CohortStudiesTask


class Cohorts(Reader):
    def observe(self, observation, next_query=None):
        if "=== Observable Cohort Fit" not in observation.content:
            return
        overall = re.search(
            r"all: S\(12m\)=([.\d]+) +S\(24m\)=([.\d]+) +S\(36m\)=([.\d]+)",
            observation.content,
        )
        if not overall:
            raise ValueError("no study summary")
        curves = {
            name: [int(n), float(a), float(b), float(c)]
            for name, n, a, b, c in re.findall(
                r"(\w+) \(n=(\d+)\):.*?KM=([.\d]+)/([.\d]+)/([.\d]+)",
                observation.content,
            )
        }
        self.latest = (list(map(float, overall.groups())), curves)

    def respond(self, query):
        schema = query.response_schema
        if "tool_call" in schema.model_fields:
            if query.metadata["step"] == 0:
                self.latest = None
                tool = dict(
                    tool="predict_cohort_survival",
                    group_expression="CASE WHEN 1=1 THEN 'all' ELSE 'other' END",
                )
            else:
                tool = dict(tool="submit_cohort_report")
            return Response(
                action=schema(thought="Aggregate observed groups.", tool_call=tool)
            )
        if self.latest is None:
            raise ValueError("missing measurements")
        prior = self.history("study", self.latest)
        values = {}
        for name in schema.model_fields:
            group, s = name.rsplit("__s", 1)
            pos = int(s) // 12
            base = mean(a[pos - 1] for a, b in prior)
            seen = [b[group] for a, b in prior if group in b]
            total = sum(x[0] for x in seen)
            values[name] = (base * 35 + sum(x[0] * x[pos] for x in seen)) / (total + 35)
        return Response(action=schema(**values))


class Cards(Reader):
    def respond(self, query):
        meta = query.metadata
        move = re.search(r"Opponent's actions?: (.+)", query.prompt)
        moves = move.group(1) if move else ""
        past = self.history(
            meta["opponent_name"],
            [
                int("RAISE" in moves),
                int("CALL" in moves),
                int(meta["chips_to_call"] > 0),
            ],
        )
        passive = len(past) >= 6 and sum(a for a, b, c in past) == 0
        cards = re.findall(r"\[\s*(10|[2-9TJQKA])\s*([♠♣♦♥])\s*\]", query.prompt)
        vals = ["23456789TJQKA".index(r.replace("10", "T")) + 2 for r, s in cards]
        if len(vals) < 2:
            raise ValueError("hand not visible")
        high, low = sorted(vals[:2], reverse=True)
        suited = cards[0][1] == cards[1][1]
        pair = high == low
        strong = pair and high >= 9 or high >= 13 and low >= 10
        playable = pair or high >= 11 or low >= 7 or suited and high - low <= 4
        if len(vals) > 2:
            hit = max([v for v in vals[:2] if vals.count(v) > 1], default=0)
            flush = max(sum(s == suit for _, s in cards) for suit in "♠♣♦♥")
            ranks = set(vals)
            if 14 in ranks:
                ranks.add(1)
            straight = max(
                len(ranks.intersection(range(i, i + 5))) for i in range(1, 11)
            )
            strong = (
                hit >= max(vals[2:])
                or len(vals) - len(set(vals)) >= 2
                and hit > 0
                or flush == 5
                or straight == 5
            )
            playable = (
                strong
                or hit > 0
                or (len(vals) < 7 and (straight == 4 or flush == 4))
                or high >= 13
            )
        legal = meta["legal_actions"]
        cost = meta["chips_to_call"]
        pot = meta["pot"]
        amount = None
        if strong and "RAISE" in legal:
            move = "RAISE"
            amount = (
                meta["max_raise"]
                if passive
                else min(meta["max_raise"], max(meta["min_raise"], pot))
            )
        elif "CHECK" in legal:
            move = "CHECK"
        elif "CALL" in legal and (strong or playable and cost <= max(10, pot * 0.45)):
            move = "CALL"
        else:
            move = "FOLD"
        return Response(
            action=query.response_schema(
                thinking="Fixed hand-strength policy.", action=move, amount=amount
            )
        )


if __name__ == "__main__":
    import sys

    for keep in (False, True):
        if sys.argv[1] == "cards":
            play(
                Poker, Cards, "exploitable_poker", keep, 120, "cards-" + str(int(keep))
            )
        if sys.argv[1] == "studies":
            play(
                CohortStudiesTask,
                Cohorts,
                "cohort_studies",
                keep,
                20,
                "study-" + str(int(keep)),
            )
