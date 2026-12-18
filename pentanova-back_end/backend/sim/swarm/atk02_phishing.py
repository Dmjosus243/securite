from backend.sim.swarm.base import FixtureCase, FixtureParameters


class Phishing(FixtureCase):
    params = FixtureParameters(code="ATK-02", subjects=4, typing_ms=175, amount=440)
