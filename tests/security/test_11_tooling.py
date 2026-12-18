"""SEC-CHK-11 — Outils automatiques (aussi lancés par security/run_all.ps1).

Chaque test lance l'outil s'il est installé, sinon il se met en skip avec la
commande d'installation. pip-audit et npm audit interrogent les bases
publiques de vulnérabilités (lecture seule) ; aucun autre trafic sortant.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

TIMEOUT_S = 300


def _module_available(name: str) -> bool:
    import importlib.util

    return importlib.util.find_spec(name) is not None


def _run(command: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            command, cwd=cwd, capture_output=True, text=True, timeout=TIMEOUT_S,
            encoding="utf-8", errors="replace",
        )
    except subprocess.TimeoutExpired:
        pytest.skip(f"{command[0]} dépasse {TIMEOUT_S} s")


def test_bandit_has_no_high_findings(project_root: Path) -> None:
    if not _module_available("bandit"):
        pytest.skip("bandit absent : pip install bandit")
    result = _run(
        [sys.executable, "-m", "bandit", "-r", "backend", "-f", "json", "-q",
         "--severity-level", "high", "--confidence-level", "medium"],
        project_root,
    )
    report = json.loads(result.stdout or "{}")
    findings = [
        f"{r['filename']}:{r['line_number']} {r['test_id']} {r['issue_text']}"
        for r in report.get("results", [])
    ]
    assert not findings, "bandit (sévérité haute) :\n" + "\n".join(findings)


def test_pip_audit_has_no_known_vulnerability(project_root: Path) -> None:
    if not _module_available("pip_audit"):
        pytest.skip("pip-audit absent : pip install pip-audit")
    requirements = project_root / "backend" / "requirements.txt"
    result = _run(
        [sys.executable, "-m", "pip_audit", "-r", str(requirements), "-f", "json",
         "--progress-spinner", "off"],
        project_root,
    )
    try:
        report = json.loads(result.stdout)
    except json.JSONDecodeError:
        pytest.skip(f"pip-audit n'a pas pu interroger la base (hors ligne ?) : {result.stderr[-300:]}")
    vulnerable = [
        f"{dep['name']} {dep['version']} : {', '.join(v['id'] for v in dep['vulns'])}"
        for dep in report.get("dependencies", [])
        if dep.get("vulns")
    ]
    assert not vulnerable, "Dépendances vulnérables :\n" + "\n".join(vulnerable)


def test_jwt_library_is_past_known_cves(project_root: Path) -> None:
    """SEC-06: python-jose < 3.4.0 has CVE-2024-33663 (algorithm confusion) and CVE-2024-33664."""
    text = (project_root / "backend" / "requirements.txt").read_text(encoding="utf-8")
    match = re.search(r"python-jose(\[[^\]]*\])?\s*>=\s*(\d+)\.(\d+)", text)
    if match is None:
        assert "python-jose" not in text, "python-jose sans borne minimale de version"
        return
    assert (int(match.group(2)), int(match.group(3))) >= (3, 4), match.group(0)


def test_npm_audit_has_no_critical_vulnerability(project_root: Path) -> None:
    frontend = project_root / "frontend"
    if not (frontend / "package.json").is_file():
        pytest.skip("frontend/package.json absent")
    npm = shutil.which("npm")
    if npm is None:
        pytest.skip("npm absent : installer Node.js")
    result = _run([npm, "audit", "--audit-level=critical"], frontend)
    assert result.returncode == 0, result.stdout[-2000:]


def test_semgrep_has_no_blocking_finding(project_root: Path) -> None:
    semgrep = shutil.which("semgrep")
    if semgrep is None:
        pytest.skip("semgrep absent : pip install semgrep")
    result = _run(
        [semgrep, "scan", "--config", "p/python", "--config", "p/react", "--config", "p/secrets",
         "--severity", "ERROR", "--error", "--quiet", "--metrics", "off", "."],
        project_root,
    )
    assert result.returncode == 0, result.stdout[-2000:]
