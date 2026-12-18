"""SEC-CHK-06 — Fuite de la vérité terrain.

Règle (ARCHITECTURE.md §1 et §4.1) : seuls backend/sim/ et les métriques
lisent la table ground_truth. Aucun champ is_attack / attack_id dans un
événement, une réponse d'API, un mock ou l'entrée d'un agent.

Une fuite peut aussi être indirecte : si un identifiant ou un champ visible
par les défenseurs sépare à lui seul attaques et opérations normales, la
vérité terrain est lisible sans jamais nommer la table (canal auxiliaire).
"""

from __future__ import annotations

import ast
import json
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from conftest import python_files

# Code that defends must not even name the hidden labels.
DEFENDER_DIRS: tuple[str, ...] = ("backend/agents", "backend/core", "backend/llm")
FORBIDDEN_NAMES: frozenset[str] = frozenset(
    {"ground_truth", "is_attack", "attack_id", "GroundTruth"}
)
# The simulator holds the labels and the event-id key: defenders never import it.
SIM_PACKAGE = "backend.sim"


def _load_json_documents(path: Path) -> list[Any]:
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".jsonl":
        return [json.loads(line) for line in text.splitlines() if line.strip()]
    return [json.loads(text)]


def _forbidden_uses(source: str) -> list[tuple[int, str]]:
    """Identifiers, attributes, keywords and string literals that name the labels.

    Comments are ignored (the AST drops them), so a comment explaining the
    rule does not trigger a false alarm; a SQL string "FROM ground_truth" does.
    """
    hits: list[tuple[int, str]] = []
    for node in ast.walk(ast.parse(source)):
        found: str | None = None
        if isinstance(node, ast.Name) and node.id in FORBIDDEN_NAMES:
            found = node.id
        elif isinstance(node, ast.Attribute) and node.attr in FORBIDDEN_NAMES:
            found = node.attr
        elif isinstance(node, ast.keyword) and node.arg in FORBIDDEN_NAMES:
            found = node.arg
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            # A SQL string can name several labels at once: report each of them.
            line = getattr(node, "lineno", 0)
            hits.extend(
                (line, name) for name in sorted(FORBIDDEN_NAMES) if name in node.value
            )
        elif isinstance(node, ast.alias) and any(
            name in node.name for name in FORBIDDEN_NAMES
        ):
            found = node.name
        elif isinstance(node, ast.ImportFrom) and (node.module or "").startswith(SIM_PACKAGE):
            found = node.module
        elif isinstance(node, ast.Import) and any(
            alias.name.startswith(SIM_PACKAGE) for alias in node.names
        ):
            found = SIM_PACKAGE
        if found is not None:
            hits.append((getattr(node, "lineno", 0), found))
    return hits


def test_mocks_contain_no_ground_truth(
    project_root: Path, ground_truth_hits: Callable[[Any], list[str]]
) -> None:
    mocks = project_root / "contracts" / "mocks"
    files = (
        sorted([*mocks.glob("*.json"), *mocks.glob("*.jsonl")])
        if mocks.is_dir()
        else []
    )
    if not files:
        pytest.skip("contracts/mocks/ absent ou vide (jalon H+2 de l'équipe Backend)")
    leaks = [
        f"{path.name}#{index}: {hit}"
        for path in files
        for index, document in enumerate(_load_json_documents(path))
        for hit in ground_truth_hits(document)
    ]
    assert not leaks, "Vérité terrain dans les mocks :\n" + "\n".join(leaks)


def _declared_properties(schema: Any) -> set[str]:
    """Names declared under any "properties" or "required" of a JSON schema.

    A name listed in a "not" / "propertyNames" constraint forbids the field:
    it is not a declaration and must not trigger the check.
    """
    names: set[str] = set()
    if isinstance(schema, dict):
        for key, value in schema.items():
            if key == "properties" and isinstance(value, dict):
                names |= set(value)
            elif key == "required" and isinstance(value, list):
                names |= {item for item in value if isinstance(item, str)}
            if key != "not":
                names |= _declared_properties(value)
    elif isinstance(schema, list):
        for item in schema:
            names |= _declared_properties(item)
    return names


def test_event_schema_declares_no_ground_truth_field(project_root: Path) -> None:
    schema_path = project_root / "contracts" / "events.schema.json"
    if not schema_path.is_file():
        pytest.skip("contracts/events.schema.json absent")
    declared = _declared_properties(json.loads(schema_path.read_text(encoding="utf-8")))
    leaked = declared & {"is_attack", "attack_id", "ground_truth"}
    assert not leaked, f"Le schéma d'événement déclare {sorted(leaked)}"


def test_event_schema_rejects_ground_truth_fields(project_root: Path) -> None:
    """The schema must actively refuse an event carrying is_attack (jsonschema)."""
    jsonschema = pytest.importorskip("jsonschema", reason="pip install jsonschema")
    schema = json.loads((project_root / "contracts" / "events.schema.json").read_text(encoding="utf-8"))
    mock = project_root / "contracts" / "mocks" / "live_stream.jsonl"
    if not mock.is_file():
        pytest.skip("contracts/mocks/live_stream.jsonl absent")
    event = json.loads(mock.read_text(encoding="utf-8").splitlines()[0])
    jsonschema.validate(event, schema)  # control: the genuine event is valid
    event["payload"]["is_attack"] = True
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(event, schema)


def test_schema_scanner_self_test() -> None:
    leaky = {"properties": {"payload": {"properties": {"is_attack": {"type": "boolean"}}}}}
    forbidding = {"propertyNames": {"not": {"enum": ["is_attack"]}}}
    assert "is_attack" in _declared_properties(leaky)
    assert _declared_properties(forbidding) == set()


def test_defender_code_never_reads_ground_truth(project_root: Path) -> None:
    files = python_files(project_root, *DEFENDER_DIRS)
    if not files:
        pytest.skip(
            "Aucun code dans backend/agents, backend/core, backend/llm pour l'instant"
        )
    leaks = [
        f"{path.relative_to(project_root)}:{line} → {name}"
        for path in files
        for line, name in _forbidden_uses(path.read_text(encoding="utf-8"))
    ]
    assert not leaks, "Un défenseur nomme la vérité terrain :\n" + "\n".join(leaks)


def test_detector_flags_a_known_leak() -> None:
    """Self-test of the scanner, so a silent scanner cannot pass the check above."""
    leaky = 'rows = db.execute("SELECT is_attack FROM ground_truth")\nlabel = event.attack_id\n'
    assert _forbidden_uses("from backend.sim.truth import TruthStore\n")
    assert _forbidden_uses("import backend.sim.scenarios\n")
    clean = "# never read ground_truth here\nscore = 0.4\n"
    assert {name for _, name in _forbidden_uses(leaky)} >= {
        "ground_truth",
        "is_attack",
        "attack_id",
    }
    assert _forbidden_uses(clean) == []


VIEWER_ROUTES: tuple[str, ...] = (
    "/alerts?limit=50",
    "/metrics",
    "/csf/coverage",
    "/rules",
    "/ledger/verify",
)


@pytest.mark.parametrize("path", VIEWER_ROUTES)
def test_api_responses_contain_no_ground_truth(
    http: Any,
    role_token: Callable[[str], str],
    ground_truth_hits: Callable[[Any], list[str]],
    path: str,
) -> None:
    response = http.get(
        path, headers={"Authorization": f"Bearer {role_token('viewer')}"}
    )
    assert response.status_code == 200, f"GET {path} → {response.status_code}"
    hits = ground_truth_hits(response.json())
    assert not hits, f"GET {path} expose la vérité terrain : {hits}"


def test_alert_detail_trace_and_graph_contain_no_ground_truth(
    http: Any,
    target: Any,
    local_app_lazy: Callable[[], Any],
    role_token: Callable[[str], str],
    ground_truth_hits: Callable[[Any], list[str]],
) -> None:
    headers = {"Authorization": f"Bearer {role_token('viewer')}"}
    if target.mode == "inprocess":
        local_app_lazy().run("/sim/scenario/diversion", 2)
    alerts = http.get("/alerts?limit=5", headers=headers).json()
    if not alerts:
        pytest.skip("Aucune alerte : lancer d'abord le scénario maman-chantal")
    alert = alerts[0]
    paths = [f"/alerts/{alert['alert_id']}"]
    if alert.get("target_type") == "tx":
        paths += [f"/trace/{alert['target_id']}", f"/graph/{alert['target_id']}?hops=4"]
    for path in paths:
        response = http.get(path, headers=headers)
        if response.status_code == 404:
            continue
        hits = ground_truth_hits(response.json())
        assert not hits, f"GET {path} expose la vérité terrain : {hits}"


def test_websocket_stream_contains_no_ground_truth(
    local_app: Any, ground_truth_hits: Callable[[Any], list[str]]
) -> None:
    """Every envelope of a full round, as the frontend and the agents receive it."""
    events = local_app.run("/sim/round/1", 1)
    hits = [f"{event['type']}: {hit}" for event in events for hit in ground_truth_hits(event)]
    assert not hits, "Le WebSocket expose la vérité terrain :\n" + "\n".join(hits)


def _labelled_round(app: Any, number: int) -> list[tuple[dict[str, Any], bool]]:
    """tx.created events of one round, each with its hidden label.

    The test reads ground_truth through a second SQLite connection: it plays
    the referee, never a defender.
    """
    events = app.run(f"/sim/round/{number}", number)
    with app.open_db() as db:
        truth = {
            row["event_id"]: bool(row["is_attack"])
            for row in db.execute("SELECT event_id, is_attack FROM ground_truth WHERE round = ?", (number,))
        }
    labelled = [
        (e, truth[e["event_id"]])
        for e in events
        if e["type"] == "tx.created" and e["event_id"] in truth
    ]
    if not labelled or len({label for _, label in labelled}) < 2:
        pytest.skip(f"Round {number} sans mélange attaques / opérations normales")
    return labelled


def perfect_separator(values: list[tuple[Any, bool]]) -> Any | None:
    """A value that appears in at least 90 % of attacks and in no normal operation."""
    attacks = Counter(value for value, is_attack in values if is_attack)
    normal = {value for value, is_attack in values if not is_attack}
    total = sum(attacks.values())
    for value, count in attacks.most_common():
        if value not in normal and count >= 0.9 * total:
            return value
    return None


def test_event_ids_do_not_reveal_ground_truth(local_app: Any) -> None:
    """event_id is visible to every agent: it must not be derivable from the payload
    differently for attacks and for normal operations."""
    from backend.sim.scenarios import event_id

    labelled = _labelled_round(local_app, 1)
    derived = [
        (str(event_id(e["payload"]["tx_id"])) == e["event_id"], is_attack) for e, is_attack in labelled
    ]
    normal_rule = Counter(flag for flag, is_attack in derived if not is_attack)
    attack_rule = Counter(flag for flag, is_attack in derived if is_attack)
    assert not (normal_rule[True] == sum(normal_rule.values()) and attack_rule[True] == 0), (
        "event_id == uuid(sha256(tx_id)) pour 100 % des opérations normales et 0 % des attaques : "
        f"normal={dict(normal_rule)}, attaques={dict(attack_rule)}"
    )


@pytest.mark.parametrize("field", ["label", "beneficiary_bank", "currency", "channel"])
def test_free_fields_do_not_reveal_ground_truth(local_app: Any, field: str) -> None:
    """A field value that only attacks carry turns the label into a shortcut for the
    model and inflates the recall shown to the jury."""
    labelled = _labelled_round(local_app, 1)
    value = perfect_separator([(e["payload"].get(field), is_attack) for e, is_attack in labelled])
    assert value is None, f"{field}={value!r} n'apparaît que dans des attaques (≥ 90 % d'entre elles)"


def test_separator_detector_self_test() -> None:
    assert perfect_separator([("Transfert", True)] * 9 + [("Achat", False)] * 5) == "Transfert"
    assert perfect_separator([("Achat", True), ("Achat", False), ("Transfert", True)]) is None


def test_agent_context_has_no_path_to_ground_truth(local_app: Any) -> None:
    """ctx.db only knows the contract tables; GroundTruth is not one of them."""
    from backend.db.models import GroundTruth
    from backend.db.repository import TABLES

    assert GroundTruth not in TABLES, "GroundTruth lisible par les repositories des agents"
    assert all("ground" not in table for table, _ in TABLES.values())
