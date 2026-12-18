from backend.sim.swarm.base import FixtureCase, FixtureParameters


class SessionAnomaly(FixtureCase):
    params = FixtureParameters(code="ATK-07", duplicate_session=True, subjects=3, amount=780)
