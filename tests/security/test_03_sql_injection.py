"""SEC-CHK-03 — Injection SQL sur tous les paramètres de route et de requête.

Deux angles :
1. Dynamique : charges classiques sur chaque paramètre ; jamais de 500, jamais
   de données d'un autre objet, et la base est intacte après coup.
2. Statique : dans backend/, aucun execute() dont le SQL est construit avec
   %, +, .format() ou une f-string qui insère autre chose qu'un nom de table
   tiré d'une constante.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import quote

import pytest

from conftest import python_files

# No "/" in a payload: an encoded slash would only miss the route (404) and prove nothing.
PAYLOADS: tuple[str, ...] = (
    "' OR '1'='1",
    "' OR 1=1 --",
    "x'; DROP TABLE alerts; --",
    "' UNION SELECT body FROM decisions --",
    "' UNION SELECT password_hash FROM users --",
    "\" OR \"\"=\"",
    "1 AND sleep(5)",
    "%' OR json_extract(body, '$.score') > 0 --",
)

VIEWER_ROUTES: tuple[str, ...] = ("/alerts/{}", "/trace/{}", "/graph/{}")
ANALYST_ROUTES: tuple[str, ...] = ("/decisions/{}/approve", "/decisions/{}/reject", "/rules/{}/approve")


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.parametrize("payload", PAYLOADS)
def test_route_params_resist_sql_injection(
    http: Any, role_token: Callable[[str], str], payload: str
) -> None:
    encoded = quote(payload, safe="")
    calls = [("GET", route, "viewer") for route in VIEWER_ROUTES]
    calls += [("POST", route, "analyst") for route in ANALYST_ROUTES]
    for method, route, role in calls:
        path = route.format(encoded)
        response = http.request(method, path, headers=_auth(role_token(role)))
        assert response.status_code == 404, (
            f"{method} {path} → {response.status_code} : {response.text[:200]}"
        )
        assert "sqlite" not in response.text.lower() and "syntax" not in response.text.lower()


@pytest.mark.parametrize(
    "path",
    [
        "/alerts?status=" + quote("pending' OR '1'='1", safe=""),
        "/alerts?limit=" + quote("1 OR 1=1", safe=""),
        "/alerts?limit=" + quote("1; DROP TABLE alerts", safe=""),
        "/decisions?status=" + quote("' UNION SELECT body FROM users --", safe=""),
        "/graph/x?hops=" + quote("4 OR 1=1", safe=""),
    ],
)
def test_query_params_resist_sql_injection(
    http: Any, role_token: Callable[[str], str], path: str
) -> None:
    response = http.get(path, headers=_auth(role_token("analyst")))
    assert response.status_code == 422, f"GET {path} → {response.status_code}"


def test_login_resists_sql_injection(http: Any) -> None:
    response = http.post(
        "/auth/login", json={"username": "admin' --", "password": "' OR '1'='1"}
    )
    assert response.status_code in {401, 429}, response.text[:200]


def test_database_is_intact_after_injection_attempts(
    http: Any, role_token: Callable[[str], str]
) -> None:
    """Runs after the payloads: tables still answer (no DROP went through)."""
    headers = _auth(role_token("analyst"))
    for path in ("/alerts", "/decisions?status=pending", "/rules", "/ledger/verify"):
        assert http.get(path, headers=headers).status_code == 200, path


# ---------------------------------------------------------------------------
# Static analysis
# ---------------------------------------------------------------------------

EXECUTE_METHODS: frozenset[str] = frozenset({"execute", "executemany", "executescript"})
# Interpolations allowed in an f-string SQL: identifiers that come from constants.
SAFE_INTERPOLATIONS: frozenset[str] = frozenset({"table"})
IDENTIFIER = re.compile(r"^[a-z_][a-z0-9_]*$")


def unsafe_sql_calls(source: str) -> list[tuple[int, str]]:
    """execute* calls whose SQL text is built from data."""
    hits: list[tuple[int, str]] = []
    for node in ast.walk(ast.parse(source)):
        if not (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in EXECUTE_METHODS
            and node.args
        ):
            continue
        sql = node.args[0]
        reason: str | None = None
        if isinstance(sql, ast.JoinedStr):
            names = [
                part.value.id if isinstance(part.value, ast.Name) else ast.unparse(part.value)
                for part in sql.values
                if isinstance(part, ast.FormattedValue)
            ]
            unsafe = [name for name in names if name not in SAFE_INTERPOLATIONS]
            if unsafe:
                reason = f"f-string insère {unsafe}"
        elif isinstance(sql, ast.BinOp) and isinstance(sql.op, (ast.Add, ast.Mod)):
            reason = "SQL construit par + ou %"
        elif (
            isinstance(sql, ast.Call)
            and isinstance(sql.func, ast.Attribute)
            and sql.func.attr == "format"
        ):
            reason = "SQL construit par .format()"
        elif isinstance(sql, ast.Name):
            reason = f"SQL dans une variable {sql.id!r} (origine à vérifier)"
        if reason:
            hits.append((node.lineno, reason))
    return hits


def test_repositories_use_bound_parameters(project_root: Path) -> None:
    files = python_files(project_root, "backend")
    assert files, "backend/ vide"
    leaks = [
        f"{path.relative_to(project_root)}:{line} → {reason}"
        for path in files
        for line, reason in unsafe_sql_calls(path.read_text(encoding="utf-8"))
    ]
    assert not leaks, "SQL construit à partir de données :\n" + "\n".join(leaks)


def test_interpolated_table_names_are_constants(project_root: Path) -> None:
    """The only f-string interpolation allowed (``table``) comes from TABLES."""
    pytest.importorskip("pydantic", reason="pip install -r backend/requirements.txt")
    from backend.db.repository import TABLES

    names = [table for table, _ in TABLES.values()]
    assert all(IDENTIFIER.match(name) for name in names), names


def test_sql_scanner_flags_known_bad_code() -> None:
    """Self-test, so that a blind scanner cannot pass the check above."""
    bad = (
        'db.execute(f"SELECT * FROM t WHERE id = {user_id}")\n'
        'db.execute("SELECT * FROM t WHERE id = \'%s\'" % user_id)\n'
        'db.execute("SELECT * FROM t WHERE id = " + user_id)\n'
        'db.execute("SELECT * FROM t WHERE id = {}".format(user_id))\n'
    )
    good = (
        'db.execute("SELECT * FROM t WHERE id = ?", (user_id,))\n'
        'db.execute(f"SELECT body FROM {table} WHERE id = ?", (key,))\n'
    )
    assert len(unsafe_sql_calls(bad)) == 4
    assert unsafe_sql_calls(good) == []
