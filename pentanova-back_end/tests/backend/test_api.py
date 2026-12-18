from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
import pytest

from backend.api.auth import User, issue_token
from backend.config import Settings
from backend.main import create_app


def test_auth_origin_and_rate_limit(tmp_path):
    config = Settings(db_path=tmp_path / "api.db", frontend_origin="http://localhost:5173")
    with TestClient(create_app(config)) as client:
        admin = issue_token(User("fixture-admin", "admin"), config.jwt_secret)
        viewer = issue_token(User("fixture-viewer", "viewer"), config.jwt_secret)
        auth = {"Authorization": f"Bearer {admin}"}
        assert client.get("/api/health", headers={"Origin": config.frontend_origin}).headers[
            "access-control-allow-origin"
        ] == config.frontend_origin
        response = client.get("/api/health", headers={"Origin": "http://example.invalid"})
        assert "access-control-allow-origin" not in response.headers
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect(f"/ws/live?token={viewer}", headers={"Origin": "http://example.invalid"}):
                raise AssertionError("Origine WebSocket interdite acceptée")
        assert client.get("/api/metrics", headers={"Authorization": "Bearer invalid"}).status_code == 401
        assert client.get("/api/decisions", headers={"Authorization": f"Bearer {viewer}"}).status_code == 403
        assert client.post("/api/sim/scenario/unknown", headers=auth).status_code == 422

        for _ in range(10):
            assert client.post("/api/auth/login", json={"username": "unknown", "password": "fixture"}).status_code == 401
        result = client.post("/api/auth/login", json={"username": "unknown", "password": "fixture"})
        assert result.status_code == 429
        assert result.json()["error"]["code"] == "too_many_requests"

        for _ in range(20):
            response = client.post("/api/sim/scenario/holdout", headers=auth)
            assert response.status_code in {200, 409}
        assert client.post("/api/sim/scenario/holdout", headers=auth).status_code == 429


@pytest.mark.parametrize("name,round_number", [("diversion", 2), ("holdout", 4)])
def test_named_scenario_reaches_completion(tmp_path, name, round_number):
    config = Settings(db_path=tmp_path / "named.db", sim_speed=1_000_000)
    with TestClient(create_app(config)) as client:
        token = issue_token(User("fixture-admin", "admin"), config.jwt_secret)
        auth = {"Authorization": f"Bearer {token}"}
        with client.websocket_connect(f"/ws/live?token={token}") as stream:
            assert client.post(f"/api/sim/scenario/{name}", headers=auth).status_code == 200
            seen = []
            for _ in range(30):
                event = stream.receive_json()
                seen.append(event)
                if event["type"] == "round.completed":
                    break
            assert seen[-1]["type"] == "round.completed"
            assert seen[-1]["round"] == round_number
            assert any(event["type"] == "alert.raised" for event in seen)
            metrics = client.get("/api/metrics", headers=auth).json()
            assert metrics["rounds"] == [seen[-1]["payload"]["metrics"]]
            if name == "diversion":
                tx_id = "demo-diversion-tx"
                assert len(client.get(f"/api/graph/{tx_id}", headers=auth).json()["edges"]) == 3
                assert client.get(f"/api/trace/{tx_id}", headers=auth).status_code == 200
