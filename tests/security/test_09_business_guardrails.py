"""SEC-CHK-09 — Garde-fous métier.

1. Aucune action N3 exécutée sans human.approved antérieur pour la même décision.
2. Principe des quatre yeux (F-12) sur les règles, et traçabilité de qui valide.
3. Aucun message client ne demande un PIN, un mot de passe ou un code.
"""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path
from typing import Any

import pytest

from conftest import python_files

SCENARIOS: tuple[tuple[str, int], ...] = (
    ("/sim/scenario/maman-chantal", 1),
    ("/sim/scenario/diversion", 2),
    ("/sim/scenario/holdout", 4),
)


def n3_without_approval(events: list[dict[str, Any]]) -> list[str]:
    """decision_ids of N3 actions executed before (or without) a human.approved."""
    levels: dict[str, str] = {}
    approved: set[str] = set()
    violations: list[str] = []
    for event in events:
        payload = event["payload"]
        if event["type"] == "decision.made":
            levels[payload["decision_id"]] = payload["level"]
            if payload["level"] == "N3" and payload["status"] in {"approved", "executed"}:
                violations.append(f"{payload['decision_id']} (statut {payload['status']} dès sa création)")
        elif event["type"] == "human.approved":
            approved.add(payload["decision_id"])
        elif event["type"] == "action.executed":
            decision = payload["decision_id"]
            if levels.get(decision) == "N3" and decision not in approved:
                violations.append(decision)
    return violations


def test_n3_checker_self_test() -> None:
    def ev(kind: str, **payload: Any) -> dict[str, Any]:
        return {"type": kind, "payload": payload}

    bad = [ev("decision.made", decision_id="d1", level="N3", status="pending"),
           ev("action.executed", decision_id="d1", action="freeze", result="frozen")]
    good = [bad[0], ev("human.approved", decision_id="d1"), bad[1]]
    assert n3_without_approval(bad) == ["d1"]
    assert n3_without_approval(good) == []


@pytest.mark.parametrize(("path", "number"), SCENARIOS)
def test_no_n3_action_without_human_approval(local_app: Any, path: str, number: int) -> None:
    events = local_app.run(path, number)
    violations = n3_without_approval(events)
    assert not violations, f"Actions N3 sans validation humaine : {violations}"


def test_decision_approval_is_journalised_with_the_approver(fresh_app: Any) -> None:
    from backend.db.models import Decision
    from backend.db.repository import Repository

    writer = Repository(fresh_app.settings.db_path)
    try:
        with writer.connection:
            writer.write_many(Decision, [Decision(
                decision_id="sec-09-n3", alert_id="alert-sec-09", agent="orchestrator",
                action="freeze_account", level="N3", reason="Test des garde-fous", status="pending",
            )])
    finally:
        writer.close()
    response = fresh_app.client.post("/api/decisions/sec-09-n3/approve", headers=fresh_app.auth("analyst"))
    assert response.status_code == 200
    assert response.json()["approved_by"] == "analyst"
    with fresh_app.open_db() as db:
        query = "SELECT payload_json FROM ledger WHERE type = 'human.approved'"
        rows = [json.loads(r["payload_json"]) for r in db.execute(query)]
    assert any(row["payload"] == {"decision_id": "sec-09-n3", "user": "analyst"} for row in rows)
    again = fresh_app.client.post("/api/decisions/sec-09-n3/approve", headers=fresh_app.auth("analyst"))
    assert again.status_code == 409, "Une décision déjà approuvée peut être réapprouvée"


def test_analyst_cannot_approve_own_rule() -> None:
    """Four-eyes principle (F-12): without an author on the proposal, no server can refuse
    a self-approval. CP-SEC-04 adds RuleProposal.proposed_by."""
    pytest.importorskip("pydantic")
    from backend.db.models import RuleProposal

    assert "proposed_by" in RuleProposal.model_fields, (
        "RuleProposal n'a pas d'auteur (proposed_by) : le principe des quatre yeux est invérifiable"
    )


def test_rule_approval_records_the_approver(fresh_app: Any) -> None:
    """Who deployed a detection rule must be in the ledger, as for decisions."""
    from backend.db.models import RuleChecks, RuleProposal
    from backend.db.repository import Repository

    writer = Repository(fresh_app.settings.db_path)
    try:
        with writer.connection:
            writer.write_many(RuleProposal, [RuleProposal(
                rule_id="sec-09-rule", description="Désactiver la règle nouveaux bénéficiaires",
                change={"rule": "new_beneficiary", "enabled": False}, root_cause="Test F-12",
                checks=RuleChecks(regression=True, fp_budget=True, human=False), status="pending",
            )])
    finally:
        writer.close()
    response = fresh_app.client.post("/api/rules/sec-09-rule/approve", headers=fresh_app.auth("analyst"))
    assert response.status_code == 200
    with fresh_app.open_db() as db:
        query = "SELECT payload_json FROM ledger WHERE payload_json LIKE '%sec-09-rule%'"
        entries = [r["payload_json"] for r in db.execute(query)]
    assert entries, "Le déploiement de la règle n'est pas journalisé"
    assert any('"analyst"' in entry for entry in entries), (
        "Le journal ne dit pas quel analyste a déployé la règle"
    )


# ---------------------------------------------------------------------------
# Customer messages
# ---------------------------------------------------------------------------

_ASK = (
    r"(entre[rz]|saisi(r|ssez)|envoye[rz]|communique[rz]|donne[rz]|tape[rz]|indique[rz]"
    r"|transmet(tre|tez)|r[ée]pond(re|ez)\s+avec|enter|send|type|share|provide|reply\s+with)"
)
_SECRET = (
    r"(code\s+pin|\bpin\b|mot\s+de\s+passe|code\s+secret|\botp\b"
    r"|code\s+(de\s+)?(confirmation|v[ée]rification|re[çc]u)|password|passcode)"
)
ASKS_FOR_SECRET = re.compile(rf"{_ASK}[^.!?\n]{{0,50}}{_SECRET}", re.IGNORECASE)
MESSAGE_DIRS: tuple[str, ...] = ("backend/agents", "backend/llm", "backend/core", "backend/sim")
TEMPLATE_SUFFIXES: tuple[str, ...] = (".j2", ".jinja", ".jinja2", ".txt", ".md", ".html")


def _string_literals(source: str) -> list[tuple[int, str]]:
    return [
        (node.lineno, node.value)
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    ]


def test_customer_message_detector_self_test() -> None:
    assert ASKS_FOR_SECRET.search("Pour débloquer, entrez votre code PIN ici")
    assert ASKS_FOR_SECRET.search("Merci de nous communiquer le code reçu par SMS")
    assert ASKS_FOR_SECRET.search("Reply with your password")
    assert not ASKS_FOR_SECRET.search("Rawbank ne vous demandera jamais votre code PIN.")
    assert not ASKS_FOR_SECRET.search("Confirmez-vous ce transfert ? Répondez OUI ou NON.")


def test_customer_messages_never_ask_for_pin_or_password(project_root: Path) -> None:
    hits: list[str] = []
    for path in python_files(project_root, *MESSAGE_DIRS):
        for line, text in _string_literals(path.read_text(encoding="utf-8")):
            if ASKS_FOR_SECRET.search(text):
                hits.append(f"{path.relative_to(project_root)}:{line} → {text[:80]!r}")
    for folder in MESSAGE_DIRS:
        root = project_root / folder
        if not root.is_dir():
            continue
        for path in root.rglob("*"):
            if path.suffix in TEMPLATE_SUFFIXES:
                for number, text in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                    if ASKS_FOR_SECRET.search(text):
                        hits.append(f"{path.relative_to(project_root)}:{number} → {text[:80]!r}")
    mocks = project_root / "contracts" / "mocks"
    for path in sorted(mocks.glob("*.json*")) if mocks.is_dir() else []:
        for number, text in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if ASKS_FOR_SECRET.search(text):
                hits.append(f"{path.relative_to(project_root)}:{number}")
    assert not hits, "Message demandant un secret au client :\n" + "\n".join(hits)
