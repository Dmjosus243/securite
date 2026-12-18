from backend.sim.swarm.base import FixtureCase, FixtureParameters


class CredentialStuffing(FixtureCase):
    params = FixtureParameters(code="ATK-05", infra=(("api", "login_failures", 70), ("api", "distinct_accounts_observed", 22)), amount=425)
