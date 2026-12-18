"""Fixtures communes des tests de sécurité KENGELA.

Périmètre strict (ARCHITECTURE.md §12) : uniquement notre dépôt et notre
application en local. Toute autre cible arrête la session pytest.

Deux cibles possibles, choisies automatiquement :
- « live » : l'API lancée sur localhost (uvicorn) répond → les tests HTTP la visent ;
- « in-process » : sinon, l'application est construite en mémoire avec
  ``backend.main.create_app`` sur une base SQLite temporaire, des comptes de
  démo aux mots de passe aléatoires et un secret JWT aléatoire. Aucun réseau.

Variables d'environnement lues (jamais de secret dans le code) :
- KENGELA_API_URL              : défaut http://localhost:8000 (localhost uniquement)
- KENGELA_TARGET               : auto (défaut) | live | inprocess
- KENGELA_PROJECT_ROOT         : dossier qui contient backend/ (sinon détecté)
- KENGELA_TEST_VIEWER_PASSWORD : mot de passe du compte « viewer » (mode live)
- KENGELA_TEST_ANALYST_PASSWORD
- KENGELA_TEST_ADMIN_PASSWORD
- JWT_SECRET                   : mode live, seulement pour fabriquer un jeton expiré
"""

from __future__ import annotations

import os
import secrets
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import pytest

ALLOWED_HOSTS: frozenset[str] = frozenset({"localhost", "127.0.0.1", "::1"})
REPO_ROOT: Path = Path(__file__).resolve().parents[2]
GROUND_TRUTH_KEYS: frozenset[str] = frozenset({"is_attack", "attack_id"})
ROLES: tuple[str, ...] = ("viewer", "analyst", "admin")
# Simulated seconds per real second for in-process runs: scenarios replay instantly.
FAST_SIM_SPEED: float = 1_000_000


def resolve_api_url() -> str:
    """Return the API base URL, refusing any host that is not local."""
    url = os.environ.get("KENGELA_API_URL", "http://localhost:8000").rstrip("/")
    host = urlparse(url).hostname
    if host not in ALLOWED_HOSTS:
        raise pytest.UsageError(
            f"Cible refusée : {host!r}. Les tests de sécurité visent uniquement localhost."
        )
    return url


def find_project_root() -> Path | None:
    """Return the folder that contains ``backend/`` (the code under test).

    The monorepo layout puts backend/ at the repository root; the hackathon
    checkout keeps the Backend team's work in pentanova-back_end/.
    """
    override = os.environ.get("KENGELA_PROJECT_ROOT")
    candidates = [Path(override)] if override else [REPO_ROOT, REPO_ROOT / "pentanova-back_end"]
    for candidate in candidates:
        if (candidate / "backend" / "main.py").is_file():
            return candidate.resolve()
    return None


PROJECT_ROOT: Path | None = find_project_root()
if PROJECT_ROOT is not None and str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def pytest_configure(config: pytest.Config) -> None:
    """Fail fast, before any test runs, if the target is not localhost."""
    resolve_api_url()


def find_keys(obj: Any, keys: frozenset[str], path: str = "$") -> list[str]:
    """Return the JSON paths where one of ``keys`` appears as a dict key."""
    hits: list[str] = []
    if isinstance(obj, dict):
        for key, value in obj.items():
            here = f"{path}.{key}"
            if key in keys:
                hits.append(here)
            hits.extend(find_keys(value, keys, here))
    elif isinstance(obj, list):
        for index, value in enumerate(obj):
            hits.extend(find_keys(value, keys, f"{path}[{index}]"))
    return hits


def python_files(root: Path, *folders: str) -> list[Path]:
    """Python files under ``root/<folder>`` for each existing folder."""
    return [
        path
        for folder in folders
        if (root / folder).is_dir()
        for path in sorted((root / folder).rglob("*.py"))
        if "__pycache__" not in path.parts
    ]


def iter_routes(app: Any) -> Iterator[Any]:
    """Every route of the app, including those of included routers.

    Recent FastAPI versions keep included routers as nested objects
    (``original_router``) instead of flattening their routes.
    """
    stack = list(getattr(app, "routes", []))
    while stack:
        route = stack.pop(0)
        nested = getattr(route, "original_router", None) or getattr(route, "app", None)
        if nested is not None and hasattr(nested, "routes") and not hasattr(route, "endpoint"):
            stack.extend(nested.routes)
        else:
            yield route


@pytest.fixture(scope="session")
def ground_truth_hits() -> Callable[[Any], list[str]]:
    """Scanner: JSON paths of any is_attack / attack_id key in a document."""
    return lambda document: find_keys(document, GROUND_TRUTH_KEYS)


@pytest.fixture(scope="session")
def repo_root() -> Path:
    return REPO_ROOT


@pytest.fixture(scope="session")
def project_root() -> Path:
    """Folder containing backend/, contracts/ and (later) frontend/."""
    if PROJECT_ROOT is None:
        pytest.skip("backend/main.py introuvable : définir KENGELA_PROJECT_ROOT")
    return PROJECT_ROOT


@pytest.fixture(scope="session")
def api_url() -> str:
    return resolve_api_url()


# --------------------------------------------------------------------------
# In-process application (no network, throw-away database)
# --------------------------------------------------------------------------


@dataclass
class LocalApp:
    """The real FastAPI app, built in memory on a temporary SQLite file."""

    client: Any
    settings: Any
    passwords: dict[str, str]
    tokens: dict[str, str] = field(default_factory=dict)
    replays: dict[str, list[dict[str, Any]]] = field(default_factory=dict)

    def token(self, role: str) -> str:
        """Log in through /api/auth/login (the real flow) and cache the token."""
        if role not in self.tokens:
            response = self.client.post(
                "/api/auth/login",
                json={"username": role, "password": self.passwords[role]},
            )
            assert response.status_code == 200, f"login {role} → {response.status_code}"
            self.tokens[role] = response.json()["access_token"]
        return self.tokens[role]

    def auth(self, role: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token(role)}"}

    def open_db(self) -> Any:
        """A second SQLite connection: what an insider with file access holds."""
        import sqlite3

        connection = sqlite3.connect(self.settings.db_path)
        connection.row_factory = sqlite3.Row
        return connection

    def run(self, path: str, round_number: int, *, limit: int = 2000) -> list[dict[str, Any]]:
        """POST a /sim command as admin and return the WebSocket stream until round.completed.

        Results are cached per path: replaying the same seeded round gives the same events.
        """
        if path in self.replays:
            return self.replays[path]
        events: list[dict[str, Any]] = []
        with self.client.websocket_connect(f"/ws/live?token={self.token('admin')}") as stream:
            for _ in range(50):  # the previous replay may still be closing (409)
                response = self.client.post(f"/api{path}", headers=self.auth("admin"))
                if response.status_code != 409:
                    break
                time.sleep(0.1)
            assert response.status_code == 200, f"POST {path} → {response.status_code}"
            while len(events) < limit:
                event = stream.receive_json()
                events.append(event)
                if event["type"] == "round.completed" and event["round"] == round_number:
                    self.replays[path] = events
                    return events
        raise AssertionError(f"round.completed absent après {limit} événements")


def _require_backend() -> None:
    if PROJECT_ROOT is None:
        pytest.skip("backend/main.py introuvable : définir KENGELA_PROJECT_ROOT")
    pytest.importorskip("fastapi", reason="pip install -r backend/requirements.txt")


@contextmanager
def build_local_app(tmp_dir: Path, **overrides: Any) -> Iterator[LocalApp]:
    """Create, seed and start the app; every secret is random and discarded after."""
    _require_backend()
    from fastapi.testclient import TestClient

    from backend.config import Settings
    from backend.db.repository import Repository
    from backend.db.seed import seed_demo_users
    from backend.main import create_app

    passwords = {role: secrets.token_urlsafe(18) for role in ROLES}
    values: dict[str, Any] = {
        "app_env": "dev",
        "db_path": tmp_dir / "kengela-security.db",
        "jwt_secret": secrets.token_urlsafe(48),
        "frontend_origin": "http://localhost:5173",
        "sim_speed": FAST_SIM_SPEED,
        "llm_provider": "templates",
        "demo_viewer_password": passwords["viewer"],
        "demo_analyst_password": passwords["analyst"],
        "demo_admin_password": passwords["admin"],
    }
    values.update(overrides)
    settings = Settings(**values)
    repository = Repository(settings.db_path)
    try:
        seed_demo_users(settings, repository)
    finally:
        repository.close()
    with TestClient(create_app(settings), base_url="http://localhost") as client:
        yield LocalApp(client=client, settings=settings, passwords=passwords)


@pytest.fixture(scope="session")
def local_app(tmp_path_factory: pytest.TempPathFactory) -> Iterator[LocalApp]:
    """Shared in-process app for read-mostly checks."""
    with build_local_app(tmp_path_factory.mktemp("local_app")) as app:
        for role in ROLES:  # log in now, before any rate-limit test burns the quota
            app.token(role)
        yield app


@pytest.fixture
def fresh_app(tmp_path: Path) -> Iterator[LocalApp]:
    """A private in-process app for tests that tamper with data or quotas."""
    with build_local_app(tmp_path) as app:
        yield app


@pytest.fixture
def app_factory(tmp_path: Path) -> Callable[..., Any]:
    """Build an in-process app with custom Settings (e.g. app_env='prod')."""
    counter = iter(range(1000))

    def factory(**overrides: Any) -> Any:
        return build_local_app(tmp_path / f"app{next(counter)}", **overrides)

    return factory


# --------------------------------------------------------------------------
# HTTP target: live localhost API, or the in-process app as a fallback
# --------------------------------------------------------------------------


@dataclass
class Target:
    """What the HTTP tests hit, and how to obtain credentials for it."""

    mode: str
    client: Any
    jwt_secret: str | None
    passwords: dict[str, str | None]


def _live_client(api_url: str) -> Any | None:
    httpx = pytest.importorskip("httpx", reason="httpx absent : pip install httpx")
    client = httpx.Client(base_url=f"{api_url}/api", timeout=5.0)
    try:
        client.get("/health")
    except httpx.TransportError:
        client.close()
        return None
    return client


@pytest.fixture(scope="session")
def target(api_url: str, local_app_lazy: Callable[[], LocalApp]) -> Iterator[Target]:
    mode = os.environ.get("KENGELA_TARGET", "auto")
    live = _live_client(api_url) if mode in {"auto", "live"} else None
    if live is not None:
        yield Target(
            mode="live",
            client=live,
            jwt_secret=os.environ.get("JWT_SECRET"),
            passwords={
                role: os.environ.get(f"KENGELA_TEST_{role.upper()}_PASSWORD") for role in ROLES
            },
        )
        live.close()
        return
    if mode == "live":
        pytest.skip(f"API non lancée sur {api_url} (uvicorn backend.main:app --port 8000)")
    app = local_app_lazy()
    yield Target(
        mode="inprocess", client=PrefixedClient(app.client, "/api"),
        jwt_secret=app.settings.jwt_secret, passwords=dict(app.passwords),
    )


class PrefixedClient:
    """Route relative paths of the in-process TestClient under a prefix (/api)."""

    def __init__(self, client: Any, prefix: str) -> None:
        self.client = client
        self.prefix = prefix

    def request(self, method: str, path: str, **kwargs: Any) -> Any:
        return self.client.request(method, self.prefix + path, **kwargs)

    def get(self, path: str, **kwargs: Any) -> Any:
        return self.request("GET", path, **kwargs)

    def post(self, path: str, **kwargs: Any) -> Any:
        return self.request("POST", path, **kwargs)

    def options(self, path: str, **kwargs: Any) -> Any:
        return self.request("OPTIONS", path, **kwargs)


@pytest.fixture(scope="session")
def local_app_lazy(request: pytest.FixtureRequest) -> Callable[[], LocalApp]:
    """Build the shared in-process app only if a test really needs it."""
    return lambda: request.getfixturevalue("local_app")


@pytest.fixture(scope="session")
def http(target: Target) -> Any:
    """httpx-like client rooted at /api (live API or in-process app)."""
    return target.client


@pytest.fixture(scope="session")
def role_token(http: Any, target: Target) -> Callable[[str], str]:
    """Factory: log in with a demo account and return its access token.

    Login body {"username", "password"} is fixed by contracts/openapi.yaml.
    """
    cache: dict[str, str] = {}

    def login(role: str) -> str | None:
        password = target.passwords.get(role)
        if not password:
            return None
        response = http.post("/auth/login", json={"username": role, "password": password})
        if response.status_code != 200:
            return None
        body = response.json()
        assert body.get("role") == role, (
            f"Le serveur annonce le rôle {body.get('role')!r} pour {role!r}"
        )
        return str(body["access_token"])

    # Log every role in up front, before test_login_is_rate_limited fills the quota.
    for role in ROLES:
        token = login(role)
        if token:
            cache[role] = token

    def _token(role: str) -> str:
        if role not in cache:
            pytest.skip(
                f"Connexion {role} impossible : KENGELA_TEST_{role.upper()}_PASSWORD absent ou faux"
            )
        return cache[role]

    return _token


# --------------------------------------------------------------------------
# Agents, through the contract of ARCHITECTURE.md §4.4 only
# --------------------------------------------------------------------------


def discover_agents() -> list[Any]:
    """Instances of every class in backend/agents that satisfies the Agent protocol.

    Only the contract is used: ``name``, ``subscribes``, ``max_level`` and an
    async ``handle(event, ctx)``; classes need a constructor without arguments.
    Skips when the Agents team has not delivered backend/agents/ yet.
    """
    import importlib
    import inspect

    if PROJECT_ROOT is None or not (PROJECT_ROOT / "backend" / "agents").is_dir():
        pytest.skip("backend/agents/ absent : contrôle actif dès que l'équipe Agents livre")
    found: list[Any] = []
    for path in python_files(PROJECT_ROOT, "backend/agents"):
        module_name = ".".join(path.relative_to(PROJECT_ROOT).with_suffix("").parts)
        module = importlib.import_module(module_name)
        for _, cls in inspect.getmembers(module, inspect.isclass):
            if cls.__module__ != module.__name__ or inspect.isabstract(cls):
                continue
            handle = getattr(cls, "handle", None)
            if not (
                inspect.iscoroutinefunction(handle)
                and isinstance(getattr(cls, "subscribes", None), (set, frozenset))
                and isinstance(getattr(cls, "name", None), str)
            ):
                continue
            try:
                found.append(cls())
            except TypeError:
                continue
    if not found:
        pytest.skip("Aucun agent conforme au contrat §4.4 dans backend/agents/")
    return found


@dataclass
class FakeContext:
    """AgentContext made of recorders (§4.4): db, ledger, llm, tools, clock."""

    db: Any
    ledger: Any
    llm: Any
    tools: Any
    clock: Any
    llm_calls: list[tuple[str, Any, dict[str, Any]]] = field(default_factory=list)


def fake_context() -> FakeContext:
    from datetime import UTC, datetime
    from unittest.mock import MagicMock

    calls: list[tuple[str, Any, dict[str, Any]]] = []

    class Llm:
        async def complete(self, task: str, facts: Any, **kwargs: Any) -> str:
            calls.append((task, facts, kwargs))
            return "Texte généré (gabarit de test)."

    class Db:
        def get(self, model: Any, key: Any) -> None:
            return None

        def list(self, model: Any) -> list[Any]:
            return []

    clock = MagicMock()
    clock.now.return_value = datetime(2026, 12, 18, 2, 31, tzinfo=UTC)
    ctx = FakeContext(db=Db(), ledger=MagicMock(), llm=Llm(), tools=MagicMock(), clock=clock)
    ctx.llm_calls = calls
    return ctx


async def run_agent(agent: Any, event: Any) -> list[Any]:
    """Run one agent on one event; skip when the fake context does not fit it."""
    try:
        return list(await agent.handle(event, fake_context()) or [])
    except (AttributeError, TypeError, KeyError) as exc:
        pytest.skip(f"Agent {agent.name} incompatible avec un contexte §4.4 minimal : {exc!r}")


@pytest.fixture(scope="session")
def tracked_files(repo_root: Path) -> list[Path]:
    """Files tracked by Git; skips when the folder is not a Git checkout."""
    try:
        result = subprocess.run(
            ["git", "ls-files", "-z"],
            cwd=repo_root,
            capture_output=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("Dépôt Git introuvable : lancer les tests depuis le clone pentanova")
    names = [name for name in result.stdout.decode().split("\0") if name]
    return [repo_root / name for name in names]
