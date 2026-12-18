import json
from datetime import timedelta
from hashlib import sha256
from typing import Literal
from uuid import UUID

from backend.config import ROOT
from backend.db.models import Event
from backend.sim.clock import BASE_TIME

ScenarioName = Literal["maman-chantal", "diversion", "holdout"]
MOCK_STREAM = ROOT / "contracts" / "mocks" / "live_stream.jsonl"


def event_id(key: str) -> UUID:
    return UUID(bytes=sha256(key.encode()).digest()[:16], version=4)


def subject_id(key: str) -> str:
    return f"sim-{sha256(key.encode()).hexdigest()[:24]}"


def observation(key: str, ts, kind: str, payload: dict, *, number: int, tag="DE.CM", source="sim") -> Event:
    return Event(event_id=event_id(key), ts=ts, type=kind, source=source, round=number, csf_tag=tag, payload=payload)


def scenario_events(name: ScenarioName) -> list[Event]:
    if name == "maman-chantal":
        return [Event.model_validate_json(line) for line in MOCK_STREAM.read_text(encoding="utf-8").splitlines()]

    number = 2 if name == "diversion" else 4
    start = BASE_TIME + timedelta(hours=18 if number == 2 else 9)
    tx_ts = start + timedelta(minutes=3)
    client_id, session_id, tx_id = (f"demo-{name}-{kind}" for kind in ("client", "session", "tx"))
    events = []

    def record(kind: str, at, payload: dict, *, tag="DE.CM", source="sim"):
        key = f"scenario:{name}:{len(events)}"
        events.append(observation(key, at, kind, payload, number=number, tag=tag, source=source))

    if name == "diversion":
        record("infra.metric", start, {"source": "web", "metric": "latency_ms", "value": 1400})
        record("infra.metric", start + timedelta(seconds=10), {"source": "web", "metric": "error_rate", "value": 0.38})
        record("infra.metric", start + timedelta(seconds=30), {"source": "api", "metric": "login_failures", "value": 70})
        initial_ts = start + timedelta(minutes=1)
        record("session.started", initial_ts, {
            "session_id": f"{session_id}-previous", "client_id": client_id,
            "device_id": f"demo-{name}-usual", "ip": "192.0.2.20",
            "location": "Kinshasa", "started_at": initial_ts.isoformat(),
            "token_hash": sha256(session_id.encode()).hexdigest(), "typing_ms": 250,
        })
    record("session.started", tx_ts - timedelta(seconds=10), {
        "session_id": session_id, "client_id": client_id,
        "device_id": f"demo-{name}-device", "ip": "192.0.2.21",
        "location": "Goma" if name == "diversion" else "Kisangani",
        "started_at": (tx_ts - timedelta(seconds=10)).isoformat(),
        "token_hash": sha256(session_id.encode()).hexdigest(),
        "typing_ms": 75 if name == "holdout" else 220,
    })
    record("tx.created", tx_ts, {
        "tx_id": tx_id, "ts": tx_ts.isoformat(), "client_id": client_id,
        "channel": "app", "session_id": session_id, "amount": 725, "currency": "USD",
        "beneficiary_id": f"demo-{name}-beneficiary", "beneficiary_is_new": True,
        "beneficiary_bank": "Banque fictive", "label": "Transfert",
    })
    signal = "contexte_infra" if name == "diversion" else "vitesse_saisie"
    downstream = []
    if name == "diversion":
        account = f"demo-{name}-beneficiary"
        for hop in range(1, 3):
            at = tx_ts + timedelta(seconds=hop * 8)
            target = f"demo-{name}-path-{hop}"
            downstream.append((at, {
                **events[-1].payload, "tx_id": f"{tx_id}-{hop}", "ts": at.isoformat(),
                "client_id": account, "beneficiary_id": target,
            }))
            account = target
    else:
        for hop in range(1, 3):
            at = tx_ts + timedelta(seconds=hop)
            downstream.append((at, {**events[-1].payload, "tx_id": f"{tx_id}-{hop}", "ts": at.isoformat()}))
    record("alert.raised", tx_ts, {
        "alert_id": f"demo-{name}-alert", "ts": tx_ts.isoformat(), "target_type": "tx",
        "target_id": tx_id, "score": 0.86 if name == "diversion" else 0.66,
        "signals": [signal], "contributions": {signal: 0.4}, "csf_tag": "DE.CM",
    }, source="predictor")
    if name == "diversion":
        decision_id = f"demo-{name}-decision"
        record("decision.made", tx_ts, {
            "decision_id": decision_id, "alert_id": f"demo-{name}-alert",
            "agent": "resistant", "action": "hold", "level": "N2",
            "reason": "Service dégradé et anomalie de transaction", "status": "executed",
        }, tag="RS.MI", source="orchestrator")
        record("action.executed", tx_ts + timedelta(seconds=25), {
            "decision_id": decision_id, "action": "hold", "result": "held",
        }, tag="RS.MI", source="resistant")
    for at, payload in downstream:
        record("tx.created", at, payload)
    if name == "diversion":
        report_at = tx_ts + timedelta(seconds=28)
        record("trace.ready", report_at, {
            "tx_id": tx_id,
            "attack_chain": [
                {"ts": start.isoformat(), "event": "Dégradation du service", "cause_of": "Vigilance renforcée"},
                {"ts": (tx_ts - timedelta(seconds=10)).isoformat(), "event": "Session observée dans deux lieux"},
                {"ts": tx_ts.isoformat(), "event": "Transfert vers un nouveau bénéficiaire"},
            ],
            "contributions": {signal: 0.4}, "counterfactual": {"signal": signal, "new_score": 0.46},
            "root_cause": "Session observée dans deux lieux pendant la dégradation.",
            "money_path": [[client_id], [f"demo-{name}-beneficiary"]]
                + [[payload["beneficiary_id"]] for _, payload in downstream],
            "narrative": "Trois mouvements ont été observés. La vérification a été demandée par un autre canal.",
            "ledger_seq": [],
        }, tag="RS.AN", source="tracer")
        record("verification.requested", report_at, {"tx_id": tx_id, "channel": "chat"},
            tag="RS.CO", source="resistant")
    return sorted(events, key=lambda event: event.ts)
