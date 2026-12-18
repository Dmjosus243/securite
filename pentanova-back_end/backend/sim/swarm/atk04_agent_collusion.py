from backend.sim.swarm.base import FixtureCase, FixtureParameters


class AgentCollusion(FixtureCase):
    params = FixtureParameters(code="ATK-04", hops=2, amount=230, cash_out=True, circular=True)
