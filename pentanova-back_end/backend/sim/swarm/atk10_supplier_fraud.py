from backend.sim.swarm.base import FixtureCase, FixtureParameters


class SupplierChange(FixtureCase):
    params = FixtureParameters(code="ATK-10", amount=6400, label="Facture fournisseur connu", beneficiary_bank="Autre banque fictive")
