"""SEC-CHK-10 — Secrets et configuration.

.env hors de Git, aucune clé dans le code, CORS limité à FRONTEND_ORIGIN,
secret JWT par défaut refusé et mode debug coupé hors dev.
"""

from __future__ import annotations

import re
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

# Patterns are split so that this file does not match itself.
SECRET_PATTERNS: dict[str, re.Pattern[str]] = {
    "clé Anthropic": re.compile("sk-" + r"ant-[A-Za-z0-9_\-]{20,}"),
    "jeton GitHub": re.compile("gh" + r"[pousr]_[A-Za-z0-9]{30,}"),
    "clé AWS": re.compile("AK" + r"IA[0-9A-Z]{16}"),
    "clé privée": re.compile("-----BEGIN " + r"([A-Z]+ )?PRIVATE KEY-----"),
    "JWT_SECRET en dur": re.compile(r"JWT_SECRET\s*=\s*['\"]?(?!change-me\b)[A-Za-z0-9_\-+/=]{12,}"),
    "jwt_secret en dur": re.compile(r"jwt_secret\s*[:=]\s*str\s*=\s*['\"][^'\"]+['\"]"),
    "mot de passe de démo en dur": re.compile(
        r"(DEMO|KENGELA_TEST)_[A-Z]+_PASSWORD\s*=\s*['\"]?[^\s'\"]{6,}"
    ),
}
SKIPPED_DIRS: frozenset[str] = frozenset(
    {".git", "node_modules", ".venv", "venv", "__pycache__", "out", "dist", ".pytest_cache"}
)
TEXT_SUFFIXES: frozenset[str] = frozenset(
    {".py", ".ts", ".tsx", ".js", ".jsx", ".json", ".jsonl", ".yaml", ".yml", ".toml",
     ".md", ".txt", ".ps1", ".sh", ".cfg", ".ini", ".env", ".example", ".html", ".css"}
)


def _repository_text_files(root: Path) -> list[Path]:
    return [
        path for path in sorted(root.rglob("*"))
        if path.is_file()
        and not (SKIPPED_DIRS & set(path.relative_to(root).parts))
        and (path.suffix in TEXT_SUFFIXES or path.name.startswith(".env"))
    ]


def _ignored_by_git(repo_root: Path, relative: str) -> bool | None:
    try:
        result = subprocess.run(
            ["git", "check-ignore", "-q", "--no-index", relative], cwd=repo_root, capture_output=True
        )
    except OSError:
        return None
    return {0: True, 1: False}.get(result.returncode)


def test_env_file_is_not_tracked(repo_root: Path, tracked_files: list[Path]) -> None:
    tracked_env = [p for p in tracked_files if p.name == ".env" or p.name.endswith(".env")]
    assert not tracked_env, f".env suivi par Git : {tracked_env}"
    for relative in (".env", "pentanova-back_end/.env", "backend/.env"):
        ignored = _ignored_by_git(repo_root, relative)
        if ignored is None:
            pytest.skip("git check-ignore indisponible")
        assert ignored, f"{relative} n'est pas ignoré par .gitignore : un `git add .` le publierait"


def test_local_database_is_not_tracked(repo_root: Path, tracked_files: list[Path]) -> None:
    """data/kengela.db holds password hashes and the ground truth."""
    tracked = [p for p in tracked_files if p.suffix in {".db", ".sqlite", ".sqlite3"}]
    assert not tracked, f"Base SQLite suivie par Git : {tracked}"
    for relative in ("pentanova-back_end/data/kengela.db", "data/kengela.db"):
        ignored = _ignored_by_git(repo_root, relative)
        if ignored is None:
            pytest.skip("git check-ignore indisponible")
        assert ignored, f"{relative} n'est pas ignoré par .gitignore"


def test_no_secret_in_repository_files(repo_root: Path) -> None:
    hits = [
        f"{path.relative_to(repo_root)}:{number} → {name}"
        for path in _repository_text_files(repo_root)
        for number, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), 1)
        for name, pattern in SECRET_PATTERNS.items()
        if pattern.search(line)
    ]
    assert not hits, "Secret possible dans le dépôt :\n" + "\n".join(hits)


def test_secret_scanner_self_test() -> None:
    samples = {
        "clé Anthropic": "ANTHROPIC_API_KEY=" + "sk-" + "ant-api03-" + "a" * 30,
        "clé AWS": "AK" + "IA" + "ABCDEFGHIJKLMNOP",
        "JWT_SECRET en dur": "JWT_SECRET=" + "s3cr3t-value-for-prod",
    }
    for name, sample in samples.items():
        assert SECRET_PATTERNS[name].search(sample), name
    assert not SECRET_PATTERNS["JWT_SECRET en dur"].search("JWT_SECRET=change-me")


def test_cors_rejects_foreign_origin(http: Any) -> None:
    response = http.options(
        "/alerts",
        headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "GET"},
    )
    assert "access-control-allow-origin" not in response.headers, (
        f"CORS ouvert à une origine étrangère : {response.headers.get('access-control-allow-origin')}"
    )


def test_cors_allows_only_the_frontend_origin(local_app: Any) -> None:
    origin = local_app.settings.frontend_origin
    response = local_app.client.options(
        "/api/alerts", headers={"Origin": origin, "Access-Control-Request-Method": "GET"}
    )
    assert response.headers.get("access-control-allow-origin") == origin


def test_wildcard_cors_origin_is_refused(app_factory: Callable[..., Any]) -> None:
    """FRONTEND_ORIGIN=* with allow_credentials would open the API to every site."""
    try:
        with app_factory(frontend_origin="*") as app:
            response = app.client.options(
                "/api/alerts",
                headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "GET"},
            )
    except ValueError:
        return  # refused at configuration time: expected
    assert "access-control-allow-origin" not in response.headers, (
        "FRONTEND_ORIGIN=* accepté : toutes les origines reçoivent l'API avec credentials"
    )


@pytest.mark.parametrize("env", ["prod", "pilot", "demo"])
def test_default_jwt_secret_refused_outside_dev(app_factory: Callable[..., Any], env: str) -> None:
    """The value from .env.example must never sign real tokens."""
    try:
        with app_factory(app_env=env, jwt_secret="change-me"):
            pass
    except (ValueError, RuntimeError):
        return
    pytest.fail(f"APP_ENV={env} démarre avec JWT_SECRET=change-me")


def test_short_jwt_secret_refused_outside_dev(app_factory: Callable[..., Any]) -> None:
    """HS256 needs at least 256 bits of key (RFC 7518 §3.2)."""
    try:
        with app_factory(app_env="prod", jwt_secret="kengela2026"):
            pass
    except (ValueError, RuntimeError):
        return
    pytest.fail("APP_ENV=prod démarre avec un JWT_SECRET de 11 caractères")


def test_debug_disabled_outside_dev(app_factory: Callable[..., Any]) -> None:
    """Outside dev: no interactive docs, no schema dump, no traceback in a 500."""
    with app_factory(app_env="prod") as app:
        assert app.client.app.debug is False
        exposed = [
            path for path in ("/docs", "/redoc", "/openapi.json")
            if app.client.get(path).status_code == 200
        ]
        assert not exposed, f"Documentation interactive exposée avec APP_ENV=prod : {exposed}"
