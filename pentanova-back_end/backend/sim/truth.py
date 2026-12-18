from collections.abc import Iterable
from sqlite3 import Connection

from backend.db.models import GroundTruth


class TruthStore:
    def __init__(self, connection: Connection):
        self.connection = connection
        with connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS ground_truth (
                    event_id TEXT PRIMARY KEY, is_attack INTEGER NOT NULL,
                    attack_id TEXT, round INTEGER NOT NULL
                )
            """)

    def save(self, labels: Iterable[GroundTruth]) -> None:
        with self.connection:
            self.connection.executemany(
                """INSERT INTO ground_truth VALUES (?, ?, ?, ?)
                   ON CONFLICT (event_id) DO UPDATE SET
                   is_attack=excluded.is_attack, attack_id=excluded.attack_id, round=excluded.round""",
                ((str(label.event_id), label.is_attack, label.attack_id, label.round) for label in labels),
            )

    def labels(self, number: int) -> dict[str, GroundTruth]:
        rows = self.connection.execute(
            "SELECT * FROM ground_truth WHERE round = ?", (number,)
        )
        return {row["event_id"]: GroundTruth.model_validate(dict(row)) for row in rows}
