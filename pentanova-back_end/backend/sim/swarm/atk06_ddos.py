from backend.sim.swarm.base import FixtureCase, FixtureParameters


class Diversion(FixtureCase):
    params = FixtureParameters(code="ATK-06", infra=(("web", "requests_per_second", 12_000), ("web", "errors_per_second", 240), ("web", "latency_ms", 1400)), subjects=3, amount=720)
