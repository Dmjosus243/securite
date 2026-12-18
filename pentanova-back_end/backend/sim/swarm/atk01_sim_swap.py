from backend.sim.swarm.base import FixtureCase, FixtureParameters


class SimSwap(FixtureCase):
    params = FixtureParameters(code="ATK-01", sim_change=True, typing_ms=210, amount=1500)
