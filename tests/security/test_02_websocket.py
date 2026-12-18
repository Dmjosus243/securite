"""SEC-CHK-02 — WebSocket /ws/live : connexion sans jeton, jeton falsifié, mauvaise origine.

Cible : l'application en mémoire (create_app + TestClient), aucun réseau.
Un refus est soit une poignée de main rejetée, soit une fermeture 1008
(policy violation) avant tout message.
"""

from __future__ import annotations

import base64
import json
import secrets
import time
from typing import Any

import pytest

pytest.importorskip("fastapi", reason="pip install -r backend/requirements.txt")
from starlette.websockets import WebSocketDisconnect  # noqa: E402


def _refused(app: Any, url: str, headers: dict[str, str] | None = None) -> int | None:
    """Return the close code if the server refuses, None if it accepts."""
    try:
        with app.client.websocket_connect(url, headers=headers or {}):
            return None
    except WebSocketDisconnect as exc:
        return exc.code


def _alg_none(role: str) -> str:
    def b64(data: dict[str, Any]) -> str:
        return base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()

    claims = {"sub": role, "role": role, "exp": int(time.time()) + 600,
              "aud": "kengela", "iss": "kengela"}
    return f"{b64({'alg': 'none', 'typ': 'JWT'})}.{b64(claims)}."


def test_ws_without_token_is_refused(local_app: Any) -> None:
    assert _refused(local_app, "/ws/live") == 1008
    assert _refused(local_app, "/ws/live?token=") == 1008


def test_ws_with_forged_token_is_refused(local_app: Any) -> None:
    jwt = pytest.importorskip("jwt", reason="PyJWT absent : pip install pyjwt")
    now = int(time.time())
    wrong_secret = jwt.encode(
        {"sub": "admin", "role": "admin", "iat": now, "exp": now + 600,
         "aud": "kengela", "iss": "kengela"},
        secrets.token_urlsafe(32), algorithm="HS256",
    )
    assert _refused(local_app, f"/ws/live?token={wrong_secret}") == 1008
    assert _refused(local_app, f"/ws/live?token={_alg_none('admin')}") == 1008


def test_ws_with_expired_token_is_refused(local_app: Any) -> None:
    jwt = pytest.importorskip("jwt", reason="PyJWT absent : pip install pyjwt")
    now = int(time.time())
    expired = jwt.encode(
        {"sub": "viewer", "role": "viewer", "iat": now - 7200, "exp": now - 60,
         "aud": "kengela", "iss": "kengela"},
        local_app.settings.jwt_secret, algorithm="HS256",
    )
    assert _refused(local_app, f"/ws/live?token={expired}") == 1008


def test_ws_from_foreign_origin_is_refused(local_app: Any) -> None:
    """Cross-Site WebSocket Hijacking: a page on another origin reuses a token."""
    token = local_app.token("viewer")
    for origin in ("http://evil.example", "http://localhost:5174", "null"):
        code = _refused(local_app, f"/ws/live?token={token}", {"Origin": origin})
        assert code == 1008, f"Origine {origin!r} acceptée (code {code})"


def test_ws_accepts_the_frontend_origin(local_app: Any) -> None:
    """Control: the legitimate client must work, otherwise the refusals prove nothing."""
    token = local_app.token("viewer")
    headers = {"Origin": local_app.settings.frontend_origin}
    assert _refused(local_app, f"/ws/live?token={token}", headers) is None
