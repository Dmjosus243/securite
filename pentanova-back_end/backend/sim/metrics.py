from datetime import datetime

from backend.db.models import Decision, Event, GroundTruth, RoundMetrics, Transaction
from backend.sim.generator import SYNTHETIC_USD_RATES


def calculate(number: int, events: list[Event], labels: dict[str, GroundTruth], *, normal_total: int | None = None) -> RoundMetrics:
    first_seen: dict[str, datetime] = {}
    positive_targets: dict[str, str] = {}
    normal_transactions = set()
    transactions: dict[str, Transaction] = {}
    alerts: dict[str, str] = {}
    decisions: dict[str, Decision] = {}
    actions: list[Event] = []
    for event in events:
        payload = event.payload
        label = labels.get(str(event.event_id))
        target = payload.get("tx_id") or payload.get("session_id") or str(event.event_id)
        if label and label.is_attack and label.attack_id:
            attack = label.attack_id
            first_seen[attack] = min(event.ts, first_seen.get(attack, event.ts))
            positive_targets[target] = attack
        if event.type == "tx.created":
            tx = Transaction.model_validate(payload)
            transactions[tx.tx_id] = tx
            if label is not None and not label.is_attack:
                normal_transactions.add(tx.tx_id)
        elif event.type == "alert.raised":
            alerts[payload["alert_id"]] = payload["target_id"]
        elif event.type == "decision.made":
            decisions[payload["decision_id"]] = Decision.model_validate(payload)
        elif event.type == "action.executed":
            actions.append(event)

    detected = {positive_targets[target] for target in alerts.values() if target in positive_targets}
    contained: dict[str, datetime] = {}
    slowed = set()
    protected = set()
    for event in actions:
        outcome = event.payload
        decision = decisions.get(outcome["decision_id"])
        if decision is None or outcome["result"] not in {"held", "blocked", "success", "frozen"}:
            continue
        if outcome["action"] not in {"hold", "block", "freeze", "step_up"}:
            continue
        target = alerts.get(decision.alert_id)
        if target in normal_transactions:
            slowed.add(transactions[target].client_id)
        attack = positive_targets.get(target)
        if attack is not None and outcome["action"] != "step_up":
            contained[attack] = min(event.ts, contained.get(attack, event.ts))
            if target in transactions:
                protected.add(target)
    containment_times = [
        (instant - first_seen[attack]).total_seconds() for attack, instant in contained.items()
    ]
    denominator = len(normal_transactions) if normal_total is None else normal_total
    return RoundMetrics(
        round=number,
        recall=len(detected) / len(first_seen) if first_seen else 0,
        fp_rate=len(slowed) / denominator if denominator else 0,
        ttc_s=sum(containment_times) / len(containment_times) if containment_times else None,
        protected_usd=round(sum(
            transactions[tx].amount * SYNTHETIC_USD_RATES[transactions[tx].currency] for tx in protected
        ), 2),
    )
