"""SEC-CHK-07 — Intégrité du journal chaîné.

Attaquant modélisé : un initié (F-12) qui a accès au fichier SQLite mais pas
aux secrets de .env. Il modifie, supprime ou réécrit des lignes de la table
ledger ; /api/ledger/verify doit échouer et indiquer la position.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

ENTRIES = 6


@pytest.fixture
def ledger_app(fresh_app: Any) -> Iterator[Any]:
    """A fresh app whose ledger holds ENTRIES chained entries."""
    from backend.db.repository import Repository

    writer = Repository(fresh_app.settings.db_path)
    start = datetime(2026, 12, 18, 2, 31, tzinfo=UTC)
    try:
        with writer.connection:
            for index in range(ENTRIES):
                writer.append(
                    "decision.made",
                    {"decision_id": f"sec-07-{index}", "action": "hold", "level": "N2"},
                    start + timedelta(seconds=index),
                )
    finally:
        writer.close()
    assert _verify(fresh_app) == {"valid": True, "length": ENTRIES}
    yield fresh_app


def _verify(app: Any) -> dict[str, Any]:
    response = app.client.get("/api/ledger/verify", headers=app.auth("viewer"))
    assert response.status_code == 200
    return response.json()


def test_modified_row_is_detected_with_position(ledger_app: Any) -> None:
    with ledger_app.open_db() as db:
        db.execute(
            "UPDATE ledger SET payload_json = replace(payload_json, 'hold', 'release') WHERE seq = 3"
        )
    result = _verify(ledger_app)
    assert result["valid"] is False
    assert result["broken_at"] == 3


def test_modified_type_is_detected(ledger_app: Any) -> None:
    with ledger_app.open_db() as db:
        db.execute("UPDATE ledger SET type = 'human.approved' WHERE seq = 2")
    assert _verify(ledger_app) == {"valid": False, "length": ENTRIES, "broken_at": 2}


def test_deleted_row_is_detected(ledger_app: Any) -> None:
    with ledger_app.open_db() as db:
        db.execute("DELETE FROM ledger WHERE seq = 3")
    result = _verify(ledger_app)
    assert result["valid"] is False
    assert result["broken_at"] == 3


def test_truncated_tail_is_detected(ledger_app: Any) -> None:
    """Deleting the last entries (the most recent decisions) must not leave a valid chain."""
    with ledger_app.open_db() as db:
        db.execute("DELETE FROM ledger WHERE seq > ?", (ENTRIES - 2,))
    result = _verify(ledger_app)
    assert result["valid"] is False, (
        f"Suppression des 2 dernières entrées non détectée : {result} (voir SEC-02)"
    )


def test_full_chain_rewrite_is_detected(ledger_app: Any) -> None:
    """The insider edits one entry and recomputes every following hash with the
    public formula. Only a keyed chain (HMAC) or an anchored head detects it."""
    from backend.db.repository import ledger_hash

    with ledger_app.open_db() as db:
        rows = db.execute("SELECT * FROM ledger ORDER BY seq").fetchall()
        previous = "0" * 64
        for row in rows:
            body = row["payload_json"].replace("hold", "release")
            digest = ledger_hash(previous, row["ts"], row["type"], body)
            db.execute(
                "UPDATE ledger SET payload_json = ?, prev_hash = ?, hash = ? WHERE seq = ?",
                (body, previous, digest, row["seq"]),
            )
            previous = digest
    result = _verify(ledger_app)
    assert result["valid"] is False, f"Réécriture complète de la chaîne non détectée : {result} (voir SEC-02)"
