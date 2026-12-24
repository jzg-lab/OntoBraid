from checked import run
from field_notes import render


def context(agent):
    return render(agent, compact=True)


def decide(agent):
    return run(agent, body=context)
