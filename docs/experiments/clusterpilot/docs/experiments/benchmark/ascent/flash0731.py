from checked import run
from field_notes import render


def decide(agent):
    return run(agent, model=3, body=render)
