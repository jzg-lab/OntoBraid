"""Expose the dataset part of the task's public instructions (identical for each question)."""

import json
from src.tasks.database_exploration.prompts import QUESTION_TEMPLATE
from client import query
from first import SYSTEM

BRIEF = QUESTION_TEMPLATE.split("{question_text}")[1].split("You may run")[0].strip()


def request(agent, brief, schema, examples=None, system=SYSTEM, **options):
    msg = brief + "\n" + schema
    examples = agent.good if examples is None else examples
    if examples:
        msg += (
            "\nEarlier successful SQL examples in this version. Use only if applicable:\n"
            + json.dumps(examples)
        )
    msg += "\nCurrent question:\n" + agent.question
    if agent.errors:
        msg += "\nUse the feedback below to finish this question."
    return query(agent, system, msg, agent.errors, **options)


def decide(agent):
    return request(agent, BRIEF, agent.schema)
