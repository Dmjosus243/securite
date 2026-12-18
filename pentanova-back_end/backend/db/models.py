from typing import Any, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator

Currency = Literal["USD", "CDF", "EUR"]
Channel = Literal["ussd", "app", "web", "whatsapp", "agent"]
Level = Literal["N0", "N1", "N2", "N3"]
DecisionStatus = Literal["pending", "approved", "rejected", "executed"]
Role = Literal["viewer", "analyst", "admin"]


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Client(Record):
    client_id: str
    kind: Literal["individual", "business"]
    city: str
    currency: Currency
    monthly_income: float
    opened_at: AwareDatetime
    preferred_channel: Channel
    known_suppliers: list[str]


class Device(Record):
    device_id: str
    client_id: str
    os: str
    first_seen: AwareDatetime
    is_usual: bool
    remote_access_on: bool
    accessibility_on: bool


class Session(Record):
    session_id: str
    client_id: str
    device_id: str
    ip: str
    location: str
    started_at: AwareDatetime
    token_hash: str
    typing_ms: int


class Transaction(Record):
    tx_id: str
    ts: AwareDatetime
    client_id: str
    channel: Channel
    session_id: str
    amount: float
    currency: Currency
    beneficiary_id: str
    beneficiary_is_new: bool
    beneficiary_bank: str
    label: str
    agent_id: str | None = None


class Alert(Record):
    alert_id: str
    ts: AwareDatetime
    target_type: Literal["tx", "session", "infra"]
    target_id: str
    score: float = Field(ge=0, le=1)
    signals: list[str]
    contributions: dict[str, float]
    csf_tag: str


class Decision(Record):
    decision_id: str
    alert_id: str
    agent: str
    action: str
    level: Level
    reason: str
    status: DecisionStatus
    approved_by: str | None = None


class ChainLink(Record):
    ts: AwareDatetime
    event: str
    cause_of: str | None = None


class Counterfactual(Record):
    signal: str
    new_score: float


class TraceReport(Record):
    tx_id: str
    attack_chain: list[ChainLink]
    contributions: dict[str, float]
    counterfactual: Counterfactual
    root_cause: str
    money_path: list[list[str]]
    narrative: str
    ledger_seq: list[int]


class RuleChecks(Record):
    regression: bool
    fp_budget: bool
    human: bool


class RuleProposal(Record):
    rule_id: str
    description: str
    change: dict[str, Any] | str
    root_cause: str
    checks: RuleChecks
    status: str


class LedgerEntry(Record):
    seq: int
    ts: AwareDatetime
    type: str
    payload_json: str
    prev_hash: str
    hash: str


class GroundTruth(Record):
    event_id: UUID
    is_attack: bool
    attack_id: str | None
    round: int


class RoundMetrics(Record):
    round: int
    recall: float
    fp_rate: float
    ttc_s: float | None
    protected_usd: float


class SimSwapped(Record):
    msisdn: str
    client_id: str


class InfraMetric(Record):
    source: str
    metric: str
    value: float
    ip: str | None = None


class ExecutedAction(Record):
    decision_id: str
    action: str
    result: str


class Verification(Record):
    tx_id: str
    channel: str
    answer: str | None = None


class HumanApproval(Record):
    decision_id: str
    user: str | None = None


class Incident(Record):
    incident_id: str
    url: str


class RoundState(Record):
    round: int
    metrics: RoundMetrics | None = None


PAYLOAD_MODELS = {
    "client.created": Client,
    "sim.swapped": SimSwapped,
    "session.started": Session,
    "tx.created": Transaction,
    "infra.metric": InfraMetric,
    "alert.raised": Alert,
    "decision.made": Decision,
    "action.executed": ExecutedAction,
    "verification.requested": Verification,
    "verification.answered": Verification,
    "human.approval_required": HumanApproval,
    "human.approved": HumanApproval,
    "human.rejected": HumanApproval,
    "trace.ready": TraceReport,
    "rule.proposed": RuleProposal,
    "rule.deployed": RuleProposal,
    "rule.rejected": RuleProposal,
    "incident.report": Incident,
    "round.started": RoundState,
    "round.completed": RoundState,
}


def reject_truth(value: Any) -> None:
    if isinstance(value, dict):
        if {"is_attack", "attack_id", "ground_truth"} & value.keys():
            raise ValueError("Champ réservé à la vérité terrain")
        for item in value.values():
            reject_truth(item)
    elif isinstance(value, (tuple, list)):
        for item in value:
            reject_truth(item)


class Event(Record):
    event_id: UUID
    ts: AwareDatetime
    type: str
    source: str
    round: int = Field(ge=0)
    csf_tag: str
    payload: dict[str, Any]

    @field_validator("event_id")
    @classmethod
    def require_uuid4(cls, value: UUID) -> UUID:
        if value.version != 4:
            raise ValueError("UUID v4 requis")
        return value

    @field_validator("payload")
    @classmethod
    def validate_payload(cls, value: dict[str, Any], info) -> dict[str, Any]:
        model = PAYLOAD_MODELS.get(info.data.get("type"))
        if model is None:
            raise ValueError("Type d’événement non pris en charge")
        reject_truth(value)
        parsed = model.model_validate(value)
        payload = parsed.model_dump(mode="json", exclude_none=True)
        if isinstance(parsed, RoundState) and parsed.metrics is not None:
            payload["metrics"] = parsed.metrics.model_dump(mode="json")
        return payload
