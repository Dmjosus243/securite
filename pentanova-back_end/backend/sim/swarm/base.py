from dataclasses import dataclass
from datetime import timedelta
from hashlib import sha256

from backend.db.models import Event, GroundTruth
from backend.sim.clock import BASE_TIME
from backend.sim.generator import CITIES, Population
from backend.sim.scenarios import observation, subject_id


@dataclass(frozen=True)
class FixtureParameters:
    code: str
    amount: float | None = 100
    subjects: int = 1
    hops: int = 0
    typing_ms: int = 220
    sim_change: bool = False
    duplicate_session: bool = False
    cash_out: bool = False
    circular: bool = False
    repeats: int = 1
    infra: tuple[tuple[str, str, float], ...] = ()
    label: str = "Transfert"
    beneficiary_bank: str = "Banque fictive"


class FixtureCase:
    """Render prerecorded types of observation into local, synthetic event records."""

    params: FixtureParameters

    def generate(self, round: int, population: Population | None) -> tuple[list[Event], list[GroundTruth]]:
        p = self.params
        family = int(p.code[-2:])
        prefix = f"{round}:{p.code}"
        # Fixed example times are independent of alerts, scores, or detector settings.
        start = BASE_TIME + timedelta(days=round, hours=family)
        city = population.clients[family % len(population.clients)].city if population and population.clients else CITIES[family % len(CITIES)]
        events: list[Event] = []

        def add(kind: str, instant, payload: dict):
            for key in ("client_id", "session_id", "device_id", "tx_id", "beneficiary_id", "msisdn"):
                if key in payload:
                    payload[key] = subject_id(payload[key])
            events.append(observation(f"{prefix}:{len(events)}", instant, kind, payload, number=round))

        for source, metric, value in p.infra:
            add("infra.metric", start, {"source": source, "metric": metric, "value": value, "ip": "192.0.2.35"})

        def session(key: str, client: str, location: str, instant, token: str, device: str):
            add("session.started", instant, {
                "session_id": key, "client_id": client, "device_id": device, "ip": "192.0.2.35",
                "location": location, "started_at": instant.isoformat(),
                "token_hash": token, "typing_ms": p.typing_ms,
            })

        def tx(key: str, sender: str, beneficiary: str, session_id: str, instant, *, cash: bool = False):
            payload = {
                "tx_id": key, "ts": instant.isoformat(), "client_id": sender,
                "channel": "agent" if cash else "app", "session_id": session_id,
                "amount": p.amount, "currency": "USD", "beneficiary_id": beneficiary,
                "beneficiary_is_new": True, "beneficiary_bank": p.beneficiary_bank, "label": p.label,
            }
            if cash:
                payload["agent_id"] = "cash-000"
            add("tx.created", instant, payload)

        if p.amount is not None:
            account = f"{prefix}-beneficiary"
            for subject in range(p.subjects):
                client = f"{prefix}-client-{subject}"
                session_id = f"{prefix}-session-{subject}"
                token = sha256(session_id.encode()).hexdigest()
                if p.sim_change:
                    add("sim.swapped", start, {"msisdn": f"demo-{client}", "client_id": client})
                session(session_id, client, city, start + timedelta(minutes=1), token, f"{client}-device")
                if p.duplicate_session:
                    session_id += "-other"
                    other = next(place for place in CITIES if place != city)
                    session(session_id, client, other, start + timedelta(minutes=2), token, f"{client}-other")
                for repeat in range(p.repeats):
                    tx(f"{prefix}-tx-{subject}-{repeat}", client, account, session_id,
                       start + timedelta(minutes=3, seconds=repeat))
            for hop in range(p.hops):
                cash = p.cash_out and hop == p.hops - 1
                target = f"{prefix}-client-0" if p.circular and cash else f"{prefix}-path-{hop}"
                session_id = f"{prefix}-path-session-{hop}"
                instant = start + timedelta(minutes=4 + hop)
                token = sha256(session_id.encode()).hexdigest()
                session(session_id, account, city, instant, token, f"{account}-device")
                tx(f"{prefix}-path-tx-{hop}", account, target, session_id, instant, cash=cash)
                account = target

        labels = [
            GroundTruth(event_id=event.event_id, is_attack=True, attack_id=p.code, round=round)
            for event in events
        ]
        return sorted(events, key=lambda event: event.ts), labels
