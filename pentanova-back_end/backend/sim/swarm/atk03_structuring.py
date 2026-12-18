from backend.sim.swarm.base import FixtureCase, FixtureParameters


class Structuring(FixtureCase):
    params = FixtureParameters(code="ATK-03", subjects=4, hops=2, amount=410, cash_out=True)
