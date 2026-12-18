from backend.sim.swarm.base import FixtureCase, FixtureParameters


class ApiAnomaly(FixtureCase):
    params = FixtureParameters(code="ATK-08", infra=(("api", "authorization_denials", 83), ("api", "not_found", 54)), amount=None)
