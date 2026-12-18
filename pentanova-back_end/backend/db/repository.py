import hashlib
import json
import sqlite3
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path

from backend.db.models import (
    Alert, Client, Decision, Device, Event, LedgerEntry, Record, RoundMetrics,
    RuleProposal, Session, TraceReport, Transaction, reject_truth,
)

TABLES = {
    Client: ("clients", "client_id"),
    Device: ("devices", "device_id"),
    Session: ("sessions", "session_id"),
    Transaction: ("transactions", "tx_id"),
    Alert: ("alerts", "alert_id"),
    Decision: ("decisions", "decision_id"),
    TraceReport: ("traces", "tx_id"),
    RuleProposal: ("rules", "rule_id"),
    RoundMetrics: ("metrics", "round"),
}
EVENT_RECORDS = {
    "client.created": Client, "session.started": Session, "tx.created": Transaction,
    "alert.raised": Alert, "decision.made": Decision, "trace.ready": TraceReport,
    "rule.proposed": RuleProposal, "rule.deployed": RuleProposal, "rule.rejected": RuleProposal,
}


def canonical_json(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True, allow_nan=False)


def ledger_hash(previous: str, ts: str, kind: str, body: str) -> str:
    return hashlib.sha256((previous + ts + kind + body).encode()).hexdigest()


class Repository:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(path)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA journal_mode = WAL")
        with self.connection:
            for table, _ in TABLES.values():
                self.connection.execute(
                    f"CREATE TABLE IF NOT EXISTS {table} (id TEXT PRIMARY KEY, body TEXT NOT NULL)"
                )
            self.connection.executescript("""
                CREATE INDEX IF NOT EXISTS ix_transactions_source
                    ON transactions (json_extract(body, '$.client_id'));
                CREATE TABLE IF NOT EXISTS users (
                    username TEXT PRIMARY KEY, role TEXT NOT NULL, password_hash TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS illicocash_agents (
                    id TEXT PRIMARY KEY, body TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS events (
                    id TEXT PRIMARY KEY, body TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS ledger (
                    seq INTEGER PRIMARY KEY, ts TEXT NOT NULL, type TEXT NOT NULL,
                    payload_json TEXT NOT NULL, prev_hash TEXT NOT NULL, hash TEXT NOT NULL
                );
            """)

    def close(self) -> None:
        self.connection.close()

    def get(self, model: type[Record], key: str | int):
        table, _ = TABLES[model]
        row = self.connection.execute(f"SELECT body FROM {table} WHERE id = ?", (key,)).fetchone()
        return model.model_validate_json(row["body"]) if row else None

    def list(self, model: type[Record]):
        table, _ = TABLES[model]
        rows = self.connection.execute(f"SELECT body FROM {table} ORDER BY id")
        return [model.model_validate_json(row["body"]) for row in rows]

    def write_many(self, model: type[Record], records: Iterable[Record]) -> None:
        table, key = TABLES[model]

        def rows():
            for record in records:
                data = record.model_dump(mode="json", exclude_none=model is not RoundMetrics)
                reject_truth(data)
                yield str(data[key]), canonical_json(data)

        self.connection.executemany(
            f"INSERT INTO {table} (id, body) VALUES (?, ?) ON CONFLICT (id) DO UPDATE SET body=excluded.body",
            rows(),
        )

    def outgoing(self, client_id: str, instant: datetime):
        rows = self.connection.execute(
            """SELECT body FROM transactions
               WHERE json_extract(body, '$.client_id') = ?
                 AND json_extract(body, '$.ts') >= ?
               ORDER BY json_extract(body, '$.ts'), id""",
            (client_id, instant.isoformat().replace("+00:00", "Z")),
        )
        return [Transaction.model_validate_json(row["body"]) for row in rows]

    def get_user(self, username: str):
        return self.connection.execute(
            "SELECT username, role, password_hash FROM users WHERE username = ?", (username,)
        ).fetchone()

    def save_user(self, username: str, role: str, digest: str) -> None:
        self.connection.execute(
            """INSERT INTO users (username, role, password_hash) VALUES (?, ?, ?)
               ON CONFLICT (username) DO UPDATE SET role=excluded.role, password_hash=excluded.password_hash""",
            (username, role, digest),
        )

    def append(self, kind: str, payload: dict, instant: datetime) -> LedgerEntry:
        reject_truth(payload)
        row = self.connection.execute("SELECT hash FROM ledger ORDER BY seq DESC LIMIT 1").fetchone()
        previous = row["hash"] if row else "0" * 64
        ts = instant.isoformat()
        body = canonical_json(payload)
        digest = ledger_hash(previous, ts, kind, body)
        cursor = self.connection.execute(
            "INSERT INTO ledger (ts, type, payload_json, prev_hash, hash) VALUES (?, ?, ?, ?, ?)",
            (ts, kind, body, previous, digest),
        )
        return LedgerEntry(seq=cursor.lastrowid, ts=ts, type=kind, payload_json=body, prev_hash=previous, hash=digest)

    def ledger_verify(self) -> dict:
        rows = self.connection.execute("SELECT * FROM ledger ORDER BY seq").fetchall()
        previous = "0" * 64
        for seq, row in enumerate(rows, 1):
            expected = ledger_hash(previous, row["ts"], row["type"], row["payload_json"])
            if row["seq"] != seq or row["prev_hash"] != previous or row["hash"] != expected:
                return {"valid": False, "length": len(rows), "broken_at": seq}
            previous = row["hash"]
        return {"valid": True, "length": len(rows)}

    async def record_event(self, event: Event) -> None:
        with self.connection:
            cursor = self.connection.execute(
                "INSERT INTO events VALUES (?, ?) ON CONFLICT (id) DO NOTHING",
                (str(event.event_id), event.model_dump_json()),
            )
            model = EVENT_RECORDS.get(event.type)
            if model is not None:
                self.write_many(model, [model.model_validate(event.payload)])
            if cursor.rowcount and event.type not in {"client.created", "session.started", "tx.created"}:
                self.append(event.type, event.model_dump(mode="json"), event.ts)

    def coverage(self) -> dict[str, int]:
        counts = dict.fromkeys(("GV", "ID", "PR", "DE", "RS", "RC"), 0)
        rows = self.connection.execute(
            """SELECT substr(json_extract(body, '$.csf_tag'), 1, 2) AS tag, count(*) AS total
               FROM events GROUP BY tag"""
        )
        for row in rows:
            if row["tag"] in counts:
                counts[row["tag"]] = row["total"]
        return counts

    def reset_simulation(self, population) -> None:
        with self.connection:
            for table, _ in TABLES.values():
                self.connection.execute(f"DELETE FROM {table}")
            self.connection.execute("DELETE FROM illicocash_agents")
            self.connection.execute("DELETE FROM events")
            self.connection.execute("DELETE FROM ledger")
            self.connection.execute("DELETE FROM ground_truth")
            self.write_many(Client, population.clients)
            self.write_many(Device, population.devices)
            self.write_many(Session, population.sessions)
            self.write_many(Transaction, population.transactions)
            self.connection.executemany(
                "INSERT INTO illicocash_agents VALUES (?, ?)",
                ((agent.agent_id, canonical_json(agent.model_dump())) for agent in population.agents),
            )
