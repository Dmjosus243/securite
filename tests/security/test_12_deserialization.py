"""SEC-CHK-12 — Désérialisation du modèle ML.

Un fichier pickle/joblib exécute du code au chargement. Le modèle ne doit être
chargé que depuis data/models/ (généré localement), par backend/core/model.py,
et aucune entrée utilisateur ne doit fournir un chemin de modèle.
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

import pytest

from conftest import iter_routes, python_files

ALLOWED_LOADER = Path("backend/core/model.py")
# (module, function) pairs that deserialize executable content.
DANGEROUS_LOADERS: frozenset[tuple[str, str]] = frozenset({
    ("pickle", "load"), ("pickle", "loads"), ("pickle", "Unpickler"),
    ("cPickle", "load"), ("cPickle", "loads"), ("dill", "load"), ("dill", "loads"),
    ("joblib", "load"), ("torch", "load"), ("marshal", "load"), ("marshal", "loads"),
    ("shelve", "open"), ("yaml", "load"), ("yaml", "unsafe_load"), ("numpy", "load"),
    ("np", "load"), ("pd", "read_pickle"), ("pandas", "read_pickle"),
})
PATH_WORDS: tuple[str, ...] = ("path", "file", "model", "url", "uri", "pickle")


def dangerous_loads(source: str) -> list[tuple[int, str]]:
    """Calls such as pickle.load(...) or `from joblib import load; load(...)`."""
    tree = ast.parse(source)
    aliases: dict[str, tuple[str, str]] = {}
    modules: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            for alias in node.names:
                aliases[alias.asname or alias.name] = (node.module.split(".")[0], alias.name)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                modules[alias.asname or alias.name] = alias.name.split(".")[0]
    hits: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        pair: tuple[str, str] | None = None
        if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
            pair = (modules.get(func.value.id, func.value.id), func.attr)
        elif isinstance(func, ast.Name) and func.id in aliases:
            pair = aliases[func.id]
        if pair in DANGEROUS_LOADERS:
            if pair == ("yaml", "load") and any(
                kw.arg == "Loader" and "Safe" in ast.unparse(kw.value) for kw in node.keywords
            ):
                continue
            if pair[1] == "load" and pair[0] in {"numpy", "np"} and not any(
                kw.arg == "allow_pickle" and ast.unparse(kw.value) == "True" for kw in node.keywords
            ):
                continue
            hits.append((node.lineno, ".".join(pair)))
    return hits


def test_loader_scanner_self_test() -> None:
    bad = "import pickle\nimport joblib as jl\nfrom torch import load\npickle.loads(b)\njl.load(p)\nload(p)\n"
    good = "import yaml\nyaml.load(t, Loader=yaml.SafeLoader)\nimport numpy as np\nnp.load(f)\n"
    assert {name for _, name in dangerous_loads(bad)} == {"pickle.loads", "joblib.load", "torch.load"}
    assert dangerous_loads(good) == []


def test_model_loaded_only_from_local_models_dir(project_root: Path) -> None:
    misplaced = [
        f"{path.relative_to(project_root)}:{line} → {name}"
        for path in python_files(project_root, "backend")
        if path.relative_to(project_root) != ALLOWED_LOADER
        for line, name in dangerous_loads(path.read_text(encoding="utf-8"))
    ]
    assert not misplaced, (
        "Désérialisation dangereuse hors de backend/core/model.py :\n" + "\n".join(misplaced)
    )
    loader = project_root / ALLOWED_LOADER
    if loader.is_file() and dangerous_loads(loader.read_text(encoding="utf-8")):
        assert "models" in loader.read_text(encoding="utf-8"), (
            "backend/core/model.py charge un modèle sans référence à data/models/"
        )


def test_no_route_accepts_a_model_path(local_app: Any) -> None:
    """No path, query, header or body parameter of any route names a file or a model."""
    from fastapi.routing import APIRoute, APIWebSocketRoute

    suspicious: list[str] = []
    routes = list(iter_routes(local_app.client.app))
    assert any(isinstance(r, APIRoute) for r in routes), "Aucune route trouvée : parcours aveugle"
    for route in routes:
        if not isinstance(route, (APIRoute, APIWebSocketRoute)):
            continue
        dependant = route.dependant
        params = [
            *dependant.path_params, *dependant.query_params,
            *dependant.header_params, *dependant.body_params,
        ]
        for sub in dependant.dependencies:
            params += [*sub.query_params, *sub.header_params, *sub.body_params]
        for param in params:
            name = param.name.lower()
            if any(word in name for word in PATH_WORDS):
                suspicious.append(f"{route.path} → {param.name}")
    assert not suspicious, "Paramètre qui ressemble à un chemin de fichier :\n" + "\n".join(suspicious)


def test_model_directory_is_not_user_configurable_per_request(project_root: Path) -> None:
    """Static: the model path never comes from request data (Request, query, body)."""
    loader = project_root / ALLOWED_LOADER
    if not loader.is_file():
        pytest.skip("backend/core/model.py absent : contrôle actif dès que l'équipe Agents livre")
    source = loader.read_text(encoding="utf-8")
    assert "Request" not in source and "fastapi" not in source, (
        "model.py dépend de la requête HTTP"
    )
