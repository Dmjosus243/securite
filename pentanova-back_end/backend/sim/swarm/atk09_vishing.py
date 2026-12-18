from backend.sim.swarm.base import FixtureCase, FixtureParameters


class Vishing(FixtureCase):
    params = FixtureParameters(code="ATK-09", infra=(("api", "reset_elapsed_s", 96),), typing_ms=1220, amount=800)
