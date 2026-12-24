from checked import run
from economy import POLICY


def decide(agent):
    return run(agent, model=1, system=POLICY)
