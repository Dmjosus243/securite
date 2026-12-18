from fastapi import APIRouter, Depends, HTTPException, Query, Request

from backend.api.auth import require_role
from backend.db.models import Alert, Decision, DecisionStatus, RoundMetrics, RuleProposal, TraceReport, Transaction
from backend.db.repository import Repository

router = APIRouter(prefix="/api")
viewer = Depends(require_role("viewer"))
analyst = Depends(require_role("analyst"))


class AlertDetail(Alert):
    decisions: list[Decision]
    trace: TraceReport | None = None


def repository(request: Request) -> Repository:
    return request.app.state.repository


@router.get("/alerts", dependencies=[viewer], response_model_exclude_none=True)
async def list_alerts(request: Request, status: DecisionStatus | None = None, limit: int = Query(50, ge=1, le=500)) -> list[Alert]:
    repo = repository(request)
    alerts = repo.list(Alert)
    if status is not None:
        ids = {decision.alert_id for decision in repo.list(Decision) if decision.status == status}
        alerts = [alert for alert in alerts if alert.alert_id in ids]
    return sorted(alerts, key=lambda alert: (alert.ts, alert.alert_id), reverse=True)[:limit]


@router.get("/alerts/{id}", dependencies=[viewer], response_model_exclude_none=True)
async def get_alert(id: str, request: Request) -> AlertDetail:
    repo = repository(request)
    alert = repo.get(Alert, id)
    if alert is None:
        raise HTTPException(404, "Alerte introuvable")
    decisions = [decision for decision in repo.list(Decision) if decision.alert_id == id]
    trace = repo.get(TraceReport, alert.target_id) if alert.target_type == "tx" else None
    return AlertDetail(**alert.model_dump(), decisions=decisions, trace=trace)


@router.get("/decisions", dependencies=[analyst], response_model_exclude_none=True)
async def list_decisions(request: Request, status: DecisionStatus = "pending") -> list[Decision]:
    return [decision for decision in repository(request).list(Decision) if decision.status == status]


@router.get("/trace/{tx_id}", dependencies=[viewer], response_model_exclude_none=True)
async def trace_report(tx_id: str, request: Request) -> TraceReport:
    report = repository(request).get(TraceReport, tx_id)
    if report is None:
        raise HTTPException(404, "Trace introuvable")
    return report


@router.get("/graph/{tx_id}", dependencies=[viewer])
async def graph(tx_id: str, request: Request, hops: int = Query(4, ge=1, le=4)) -> dict:
    repo = repository(request)
    origin = repo.get(Transaction, tx_id)
    if origin is None:
        raise HTTPException(404, "Transaction introuvable")
    transfers = {tx_id: origin}
    frontier = {origin.beneficiary_id: origin.ts}
    for _ in range(hops - 1):
        following = {}
        for account, earliest in frontier.items():
            for transaction in repo.outgoing(account, earliest):
                if transaction.tx_id in transfers:
                    continue
                transfers[transaction.tx_id] = transaction
                target = transaction.beneficiary_id
                following[target] = min(transaction.ts, following.get(target, transaction.ts))
        frontier = following
    node_ids = dict.fromkeys(
        account for tx in transfers.values() for account in (tx.client_id, tx.beneficiary_id)
    )
    return {
        "nodes": [{"data": {"id": key, "label": key}} for key in node_ids],
        "edges": [{"data": {
            "id": tx.tx_id, "source": tx.client_id, "target": tx.beneficiary_id,
            "tx_id": tx.tx_id, "amount": tx.amount, "currency": tx.currency,
        }} for tx in transfers.values()],
    }


@router.get("/ledger/verify", dependencies=[viewer])
async def ledger_verify(request: Request) -> dict:
    return repository(request).ledger_verify()


@router.get("/metrics", dependencies=[viewer])
async def metrics(request: Request) -> dict[str, list[RoundMetrics]]:
    return {"rounds": repository(request).list(RoundMetrics)}


@router.get("/csf/coverage", dependencies=[viewer])
async def coverage(request: Request) -> dict[str, int]:
    return repository(request).coverage()


@router.get("/rules", dependencies=[viewer])
async def rules(request: Request) -> list[RuleProposal]:
    return repository(request).list(RuleProposal)
