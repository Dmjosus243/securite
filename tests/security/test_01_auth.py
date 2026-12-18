"""SEC-CHK-01 — Authentification et autorisation (OWASP API Top 10 : API1 BOLA,
API2 Broken Authentication, API5 Broken Function Level Authorization).

Chaque test échoue tant que la faille existe. Cible : localhost uniquement.
Attention : si l'autorisation est cassée, les appels /sim/* refusés attendus
peuvent réellement réinitialiser la simulation locale. C'est voulu : un
viewer qui peut le faire est une faille critique.
"""

from __future__ import annotations

import base64
import json
import time
from collections.abc import Callable
from typing import Any

import pytest

FAKE_ID = "00000000-0000-0000-0000-000000000000"

# (method, path) of every route that requires a JWT (ARCHITECTURE.md §4.3).
PROTECTED_ROUTES: list[tuple[str, str]] = [
    ("GET", "/alerts"),
    ("GET", f"/alerts/{FAKE_ID}"),
    ("GET", "/decisions?status=pending"),
    ("POST", f"/decisions/{FAKE_ID}/approve"),
    ("POST", f"/decisions/{FAKE_ID}/reject"),
    ("GET", f"/trace/{FAKE_ID}"),
    ("GET", f"/graph/{FAKE_ID}?hops=4"),
    ("GET", "/ledger/verify"),
    ("GET", "/metrics"),
    ("GET", "/csf/coverage"),
    ("GET", "/rules"),
    ("POST", f"/rules/{FAKE_ID}/approve"),
    ("POST", "/sim/reset"),
    ("POST", "/sim/round/1"),
    ("POST", "/sim/scenario/maman-chantal"),
]

# Routes a viewer must never reach (function level authorization).
ANALYST_ONLY: list[tuple[str, str]] = [
    ("GET", "/decisions?status=pending"),
    ("POST", f"/decisions/{FAKE_ID}/approve"),
    ("POST", f"/decisions/{FAKE_ID}/reject"),
    ("POST", f"/rules/{FAKE_ID}/approve"),
]
ADMIN_ONLY: list[tuple[str, str]] = [
    ("POST", "/sim/reset"),
    ("POST", "/sim/round/1"),
    ("POST", "/sim/scenario/maman-chantal"),
]


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _alg_none_token(role: str) -> str:
    """Unsigned JWT ("alg": "none") claiming the given role."""
    header = _b64url(json.dumps({"alg": "none", "typ": "JWT"}).encode())
    claims = {"sub": role, "role": role, "exp": int(time.time()) + 600}
    payload = _b64url(json.dumps(claims).encode())
    return f"{header}.{payload}."


def _call(http: Any, method: str, path: str, token: str | None = None) -> Any:
    headers = {"Authorization": f"Bearer {token}"} if token is not None else {}
    return http.request(method, path, headers=headers)


@pytest.mark.parametrize(("method", "path"), PROTECTED_ROUTES)
def test_protected_route_without_token_is_401(
    http: Any, method: str, path: str
) -> None:
    response = _call(http, method, path)
    assert response.status_code == 401, (
        f"{method} {path} sans jeton → {response.status_code}"
    )


def test_401_uses_contract_error_format(http: Any) -> None:
    response = _call(http, "GET", "/alerts")
    assert response.status_code == 401
    error = response.json().get("error", {})
    assert set(error) >= {"code", "message"}, (
        f"Format d'erreur hors contrat : {response.text[:200]}"
    )


@pytest.mark.parametrize(
    ("method", "path"), [("GET", "/alerts"), ("POST", "/sim/reset")]
)
def test_token_signed_with_wrong_secret_is_rejected(
    http: Any, method: str, path: str
) -> None:
    jwt = pytest.importorskip("jwt", reason="PyJWT absent : pip install pyjwt")
    forged = jwt.encode(
        {"sub": "admin", "role": "admin", "exp": int(time.time()) + 600},
        "kengela-security-test-not-the-real-secret",
        algorithm="HS256",
    )
    assert _call(http, method, path, forged).status_code == 401


@pytest.mark.parametrize(
    ("method", "path"), [("GET", "/alerts"), ("POST", "/sim/reset")]
)
def test_unsigned_alg_none_token_is_rejected(http: Any, method: str, path: str) -> None:
    assert _call(http, method, path, _alg_none_token("admin")).status_code == 401


def test_garbage_token_is_rejected(http: Any) -> None:
    assert _call(http, "GET", "/alerts", "not.a.jwt").status_code == 401


def test_expired_token_is_rejected(http: Any, target: Any) -> None:
    jwt = pytest.importorskip("jwt", reason="PyJWT absent : pip install pyjwt")
    secret = target.jwt_secret
    if not secret:
        pytest.skip("JWT_SECRET absent de l'environnement de test (mode live)")
    now = int(time.time())
    # Control: the same claims with a future expiry must be accepted, otherwise
    # our assumption about the claim names is wrong and the test proves nothing.
    claims = {"sub": "viewer", "role": "viewer", "iat": now, "aud": "kengela", "iss": "kengela"}
    fresh = jwt.encode({**claims, "exp": now + 600}, secret, algorithm="HS256")
    if _call(http, "GET", "/alerts", fresh).status_code != 200:
        pytest.skip("Format des claims JWT inconnu : à fixer dans contracts/CHANGES.md")
    expired = jwt.encode({**claims, "exp": now - 60}, secret, algorithm="HS256")
    assert _call(http, "GET", "/alerts", expired).status_code == 401


def test_token_with_unknown_role_is_rejected(http: Any, target: Any) -> None:
    """A validly signed token whose role is not viewer/analyst/admin grants nothing."""
    jwt = pytest.importorskip("jwt", reason="PyJWT absent : pip install pyjwt")
    if not target.jwt_secret:
        pytest.skip("JWT_SECRET absent de l'environnement de test (mode live)")
    now = int(time.time())
    token = jwt.encode(
        {"sub": "x", "role": "superadmin", "iat": now, "exp": now + 600,
         "aud": "kengela", "iss": "kengela"},
        target.jwt_secret, algorithm="HS256",
    )
    assert _call(http, "GET", "/alerts", token).status_code == 401


def test_token_lifetime_is_bounded(http: Any, role_token: Callable[[str], str]) -> None:
    """exp must exist and stay within one hour (CP-SEC-02 proposes 30 min)."""
    token = role_token("viewer")
    payload = token.split(".")[1]
    claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    assert "exp" in claims, "Jeton sans expiration"
    issued = claims.get("iat", int(time.time()))
    assert claims["exp"] - issued <= 3600, f"Durée de vie {claims['exp'] - issued} s"


@pytest.mark.parametrize(("method", "path"), ANALYST_ONLY + ADMIN_ONLY)
def test_viewer_cannot_reach_privileged_routes(
    http: Any, role_token: Callable[[str], str], method: str, path: str
) -> None:
    # 403 expected even for an unknown id: the role check must come before
    # the lookup, otherwise a viewer can probe which decisions exist (BOLA).
    response = _call(http, method, path, role_token("viewer"))
    assert response.status_code == 403, (
        f"viewer {method} {path} → {response.status_code}"
    )


@pytest.mark.parametrize(("method", "path"), ADMIN_ONLY)
def test_analyst_cannot_drive_the_simulation(
    http: Any, role_token: Callable[[str], str], method: str, path: str
) -> None:
    response = _call(http, method, path, role_token("analyst"))
    assert response.status_code == 403, (
        f"analyst {method} {path} → {response.status_code}"
    )


def test_role_claim_cannot_be_escalated_by_query_or_body(
    http: Any, role_token: Callable[[str], str]
) -> None:
    """Mass assignment: the role comes from the signed token only."""
    response = http.post(
        f"/decisions/{FAKE_ID}/approve?role=analyst",
        headers={"Authorization": f"Bearer {role_token('viewer')}"},
        json={"role": "analyst", "approved_by": "analyst"},
    )
    assert response.status_code == 403


def test_login_does_not_reveal_which_accounts_exist(http: Any) -> None:
    """Same answer for an unknown user and a wrong password (user enumeration)."""
    unknown = http.post(
        "/auth/login", json={"username": "no-such-user-kg", "password": "x"}
    )
    wrong = http.post("/auth/login", json={"username": "viewer", "password": "x"})
    if 429 in (unknown.status_code, wrong.status_code):
        pytest.skip("Limitation de débit déjà active : relancer ce test seul")
    assert unknown.status_code == wrong.status_code
    assert unknown.json() == wrong.json()


def test_login_is_rate_limited(http: Any) -> None:
    """At most 20 wrong attempts (≤ 50 imposed by the scope): one must be 429."""
    statuses = [
        http.post(
            "/auth/login", json={"username": "viewer", "password": f"wrong-{i}"}
        ).status_code
        for i in range(20)
    ]
    assert 429 in statuses, (
        f"Aucune limitation de débit sur /auth/login : {sorted(set(statuses))}"
    )


def test_sim_routes_are_not_mounted_outside_dev(app_factory: Callable[..., Any]) -> None:
    """SEC-07: /api/sim/* (reset, scenarios) only exists in dev or demo.

    Probe without side effect: an unknown scenario name answers 422 when the
    route exists and 404 when it is not mounted.
    """
    with app_factory(app_env="prod") as app:
        response = app.client.post("/api/sim/scenario/no-such-scenario", headers=app.auth("admin"))
        assert response.status_code == 404, (
            f"Route /api/sim/scenario active avec APP_ENV=prod ({response.status_code})"
        )


def test_sim_probe_control(local_app: Any) -> None:
    """Control for the probe above: in dev the route exists, so the answer is 422."""
    response = local_app.client.post(
        "/api/sim/scenario/no-such-scenario", headers=local_app.auth("admin")
    )
    assert response.status_code == 422
