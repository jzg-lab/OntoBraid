from calibrate import calibrate
import guide


def decide(agent):
    return calibrate(agent) or guide.decide(agent)
