import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator, FormatChecker
from starlette.websockets import WebSocketDisconnect

from backend.config import Settings
from backend.db.repository import Repository
from backend.db.seed import seed_demo_users
from backend.main import create_app

CONTRACTS = Path(__file__).resolve().parents[2] / "contracts"
MOCKS = CONTRACTS / "mocks"


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def forbid_truth(value):
    if isinstance(value, dict):
        assert not {"attack_id", "is_attack", "ground_truth"} & value.keys()
        for member in value.values():
            forbid_truth(member)
    elif isinstance(value, list):
        for member in value:
            forbid_truth(member)


def playback(client: TestClient, token: str):
    headers = {"Authorization": f"Bearer {token}"}
    with client.websocket_connect(f"/ws/live?token={token}") as stream:
        response = client.post("/api/sim/scenario/maman-chantal", headers=headers)
        assert response.json() == {"scenario": "maman-chantal", "started": True}
        events = []
        while len(events) < 30:
            event = stream.receive_json()
            events.append(event)
            if event["type"] == "round.completed":
                return events
        raise AssertionError("Le round n’a pas émis son événement de fin")


def test_mocks_and_http_responses(tmp_path):
    settings = Settings(db_path=tmp_path / "contract.db", demo_viewer_password="fixture-view",
        demo_analyst_password="fixture-analysis", demo_admin_password="fixture-admin")
    repo = Repository(settings.db_path)
    seed_demo_users(settings, repo)
    repo.close()
    schema = read(CONTRACTS / "events.schema.json")
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    spec = read(CONTRACTS / "openapi.yaml")
    expected_events = [json.loads(line) for line in (MOCKS / "live_stream.jsonl").read_text(encoding="utf-8").splitlines()]
    mock_paths = {
        "/api/alerts": ("alerts.json", "/api/alerts"),
        "/api/trace/demo-chantal-tx": ("trace_maman_chantal.json", "/api/trace/{tx_id}"),
        "/api/graph/demo-chantal-tx": ("graph.json", "/api/graph/{tx_id}"),
        "/api/metrics": ("metrics.json", "/api/metrics"),
    }

    with TestClient(create_app(settings)) as client:
        assert client.get("/api/health").json() == {"status": "ok", "llm_provider": settings.llm_provider}
        generated = client.get("/openapi.json").json()["paths"]
        assert {path: set(methods) for path, methods in generated.items()} == {
            path: set(methods) for path, methods in spec["paths"].items()
        }
        tokens = {role: client.post("/api/auth/login", json={"username": role, "password": password}).json()["access_token"]
                  for role, password in (("viewer", "fixture-view"), ("analyst", "fixture-analysis"), ("admin", "fixture-admin"))}
        headers = {role: {"Authorization": f"Bearer {token}"} for role, token in tokens.items()}
        assert client.get("/api/alerts").status_code == 401
        assert client.post("/api/sim/reset", headers=headers["analyst"]).status_code == 403
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect("/ws/live"):
                raise AssertionError("Le serveur a accepté un WebSocket sans jeton")
        first = playback(client, tokens["admin"])
        second = playback(client, tokens["admin"])
        assert first == second
        assert first[0]["type"] == "round.started"
        assert first[1:-1] == expected_events
        for event in first:
            forbid_truth(event)
            validator.validate(event)
        for path, (mock, template) in mock_paths.items():
            response = client.get(path, headers=headers["viewer"])
            assert response.status_code == 200
            value = response.json()
            assert value == read(MOCKS / mock)
            schema = spec["paths"][template]["get"]["responses"]["200"]["content"]["application/json"]["schema"]
            Draft202012Validator({**schema, "components": spec["components"]}).validate(value)
            forbid_truth(value)
        assert client.get("/api/graph/demo-chantal-tx?hops=1", headers=headers["viewer"]).json()["edges"] == read(MOCKS / "graph.json")["edges"][:1]
        assert client.post("/api/decisions/demo-chantal-decision/approve", headers=headers["viewer"]).status_code == 403
        approved = client.post("/api/decisions/demo-chantal-decision/approve", headers=headers["analyst"])
        assert approved.json()["status"] == "approved"
        assert approved.json()["approved_by"] == "analyst"
        assert client.post("/api/decisions/demo-chantal-decision/reject", headers=headers["analyst"]).status_code == 409
        for path in ("/api/alerts/demo-chantal-alert", "/api/ledger/verify", "/api/csf/coverage", "/api/rules"):
            result = client.get(path, headers=headers["viewer"])
            assert result.status_code == 200
            forbid_truth(result.json())
        assert client.get("/api/ledger/verify", headers=headers["viewer"]).json()["valid"]
