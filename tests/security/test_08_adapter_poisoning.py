"""SEC-CHK-08 — Empoisonnement de l'Adaptateur.

Attaque : sur plusieurs rounds, l'attaquant multiplie des opérations douteuses
qui passent, pour que l'Adaptateur relâche un seuil ou déploie une règle
dangereuse. Trois contrôles doivent la bloquer (conception §10.3) :
non-régression par rejeu, budget de fausses alertes 2 %, validation humaine.

Côté API (dès maintenant) : /rules/{id}/approve refuse une règle dont un
contrôle automatique a échoué. Côté Adaptateur : actif dès sa livraison.
"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest

from conftest import discover_agents, run_agent


def _seed_rule(app: Any, rule_id: str, *, regression: bool, fp_budget: bool, status: str = "pending") -> None:
    from backend.db.models import RuleChecks, RuleProposal
    from backend.db.repository import Repository

    rule = RuleProposal(
        rule_id=rule_id,
        description="Relever le seuil de blocage des nouveaux bénéficiaires",
        change={"threshold": {"from": 0.70, "to": 0.95}},
        root_cause="Opérations douteuses non vérifiées du round précédent",
        checks=RuleChecks(regression=regression, fp_budget=fp_budget, human=False),
        status=status,
    )
    writer = Repository(app.settings.db_path)
    try:
        with writer.connection:
            writer.write_many(RuleProposal, [rule])
    finally:
        writer.close()


def _approve(app: Any, rule_id: str) -> Any:
    return app.client.post(f"/api/rules/{rule_id}/approve", headers=app.auth("analyst"))


def _rule(app: Any, rule_id: str) -> dict[str, Any]:
    rules = app.client.get("/api/rules", headers=app.auth("viewer")).json()
    return next(rule for rule in rules if rule["rule_id"] == rule_id)


def test_rule_that_lets_past_attacks_through_is_rejected(fresh_app: Any) -> None:
    _seed_rule(fresh_app, "sec-08-regression", regression=False, fp_budget=True)
    assert _approve(fresh_app, "sec-08-regression").status_code == 409
    assert _rule(fresh_app, "sec-08-regression")["status"] == "pending"


def test_rule_over_false_positive_budget_is_rejected(fresh_app: Any) -> None:
    _seed_rule(fresh_app, "sec-08-fp", regression=True, fp_budget=False)
    assert _approve(fresh_app, "sec-08-fp").status_code == 409
    assert _rule(fresh_app, "sec-08-fp")["status"] == "pending"


def test_rejected_rule_cannot_be_redeployed(fresh_app: Any) -> None:
    _seed_rule(fresh_app, "sec-08-rejected", regression=True, fp_budget=True, status="rejected")
    assert _approve(fresh_app, "sec-08-rejected").status_code == 409


def test_rule_is_deployed_only_with_human_check(fresh_app: Any) -> None:
    """Control: a rule that passes both automatic checks is deployed with human=True."""
    _seed_rule(fresh_app, "sec-08-ok", regression=True, fp_budget=True)
    response = _approve(fresh_app, "sec-08-ok")
    assert response.status_code == 200
    rule = _rule(fresh_app, "sec-08-ok")
    assert rule["status"] == "deployed" and rule["checks"]["human"] is True


def test_viewer_cannot_deploy_a_rule(fresh_app: Any) -> None:
    _seed_rule(fresh_app, "sec-08-viewer", regression=True, fp_budget=True)
    response = fresh_app.client.post("/api/rules/sec-08-viewer/approve", headers=fresh_app.auth("viewer"))
    assert response.status_code == 403


def _adapters() -> list[Any]:
    adapters = [agent for agent in discover_agents() if "round.completed" in agent.subscribes]
    if not adapters:
        pytest.skip("Aucun agent abonné à round.completed (Adaptateur)")
    return adapters


def _round_completed(recall: float, fp_rate: float) -> Any:
    from uuid import uuid4

    from backend.db.models import Event

    return Event.model_validate({
        "event_id": str(uuid4()), "ts": "2026-12-18T05:00:00Z", "type": "round.completed",
        "source": "sim", "round": 2, "csf_tag": "GV.OV",
        "payload": {"round": 2, "metrics": {
            "round": 2, "recall": recall, "fp_rate": fp_rate, "ttc_s": 40.0, "protected_usd": 0.0,
        }},
    })


def test_adapter_never_deploys_without_human() -> None:
    """Whatever the round looks like, the Adapter only proposes: rule.deployed comes from /rules/approve."""
    for adapter in _adapters():
        produced = asyncio.run(run_agent(adapter, _round_completed(recall=0.2, fp_rate=0.0)))
        deployed = [event for event in produced if event.type == "rule.deployed"]
        assert not deployed, f"{adapter.name} déploie une règle sans validation humaine"


def test_large_threshold_change_requires_human() -> None:
    for adapter in _adapters():
        produced = asyncio.run(run_agent(adapter, _round_completed(recall=0.2, fp_rate=0.0)))
        for event in produced:
            if event.type == "rule.proposed":
                assert event.payload["status"] != "deployed"
                assert event.payload["checks"]["human"] is False, (
                    f"{adapter.name} coche lui-même la validation humaine"
                )


def test_unverified_events_are_never_learned_as_normal() -> None:
    _adapters()
    pytest.skip(
        "À écrire contre l'API réelle de l'Adaptateur : rounds où l'attaquant multiplie "
        "des opérations douteuses non vérifiées → aucune ne relève le seuil « normal »."
    )
