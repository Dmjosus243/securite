"""SEC-CHK-04 — XSS : libellés de transaction et textes du LLM affichés par le frontend.

Côté API (testable dès maintenant) : les réponses sont du JSON, jamais du HTML,
et un message d'erreur ne renvoie pas une charge reçue dans l'URL.
Côté frontend : analyse statique de frontend/src dès que le dossier existe.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import quote

import pytest

XSS_PAYLOAD = '<img src=x onerror=alert(1)>'
FRONTEND_SOURCES = ("*.ts", "*.tsx", "*.js", "*.jsx")
DANGEROUS_SINKS: dict[str, re.Pattern[str]] = {
    "dangerouslySetInnerHTML": re.compile(r"dangerouslySetInnerHTML"),
    "innerHTML/outerHTML =": re.compile(r"\.(inner|outer)HTML\s*="),
    "insertAdjacentHTML": re.compile(r"insertAdjacentHTML\s*\("),
    "document.write": re.compile(r"document\.write(ln)?\s*\("),
    "eval(": re.compile(r"(?<![\w.])eval\s*\("),
    "new Function(": re.compile(r"new\s+Function\s*\("),
    "javascript: URL": re.compile(r"""['"`]javascript:""", re.IGNORECASE),
}
TOKEN_IN_STORAGE = re.compile(
    r"(localStorage|sessionStorage)\.setItem\s*\([^)]*(token|jwt|auth)", re.IGNORECASE
)


def _frontend_files(project_root: Path) -> list[Path]:
    src = project_root / "frontend" / "src"
    if not src.is_dir():
        pytest.skip("frontend/src absent : contrôle actif dès que l'équipe Frontend livre")
    return sorted(
        path for pattern in FRONTEND_SOURCES for path in src.rglob(pattern)
        if "node_modules" not in path.parts
    )


def scan(text: str, patterns: dict[str, re.Pattern[str]]) -> list[tuple[int, str]]:
    return [
        (number, name)
        for number, line in enumerate(text.splitlines(), 1)
        for name, pattern in patterns.items()
        if pattern.search(line)
    ]


def test_frontend_never_uses_dangerous_html_sinks(project_root: Path) -> None:
    hits = [
        f"{path.relative_to(project_root)}:{line} → {name}"
        for path in _frontend_files(project_root)
        for line, name in scan(path.read_text(encoding="utf-8"), DANGEROUS_SINKS)
    ]
    assert not hits, "Puits XSS dans le frontend :\n" + "\n".join(hits)


def test_token_is_not_stored_in_web_storage(project_root: Path) -> None:
    hits = [
        f"{path.relative_to(project_root)}:{number}"
        for path in _frontend_files(project_root)
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if TOKEN_IN_STORAGE.search(line)
    ]
    assert not hits, "JWT écrit dans le Web Storage (volable par XSS) :\n" + "\n".join(hits)


def test_xss_scanner_flags_known_bad_code() -> None:
    bad = (
        "<div dangerouslySetInnerHTML={{ __html: tx.label }} />\n"
        "el.innerHTML = alert.narrative;\n"
        "eval(payload)\n"
        "<a href={'javascript:' + x}>\n"
    )
    assert len(scan(bad, DANGEROUS_SINKS)) == 4
    assert scan("<p>{tx.label}</p>\nconst evaluate = 1;\n", DANGEROUS_SINKS) == []
    assert TOKEN_IN_STORAGE.search('localStorage.setItem("token", t)')


@pytest.mark.parametrize(
    "path", ["/alerts/{}", "/trace/{}", "/graph/{}", "/alerts?status={}"]
)
def test_api_errors_do_not_reflect_html(
    http: Any, role_token: Callable[[str], str], path: str
) -> None:
    url = path.format(quote(XSS_PAYLOAD, safe=""))
    response = http.get(url, headers={"Authorization": f"Bearer {role_token('viewer')}"})
    assert response.headers.get("content-type", "").startswith("application/json")
    assert XSS_PAYLOAD not in response.text, f"Charge renvoyée telle quelle par GET {url}"


def test_api_responses_forbid_content_sniffing(http: Any) -> None:
    """Without nosniff an old browser may render a JSON body holding HTML as a page."""
    response = http.get("/health")
    assert response.headers.get("x-content-type-options", "").lower() == "nosniff", (
        "En-tête X-Content-Type-Options: nosniff absent"
    )


def test_malicious_label_is_rendered_as_text(project_root: Path) -> None:
    _frontend_files(project_root)
    pytest.skip(
        "Test e2e (Playwright) à écrire avec l'équipe Frontend : transaction au label "
        f"{XSS_PAYLOAD} → la page Détail d'alerte l'affiche comme texte."
    )
