import asyncio
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Path, Request
from pydantic import Field

from backend.api.auth import DUMMY_HASH, User, issue_token, matches_password, require_role
from backend.db.models import Decision, Event, Record, Role, RuleProposal
from backend.sim.rounds import SCENARIO_ROUNDS
from backend.sim.scenarios import ScenarioName

router = APIRouter(prefix="/api")
Admin = Annotated[User, Depends(require_role("admin"))]
Analyst = Annotated[User, Depends(require_role("analyst"))]


class Credentials(Record):
    username: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=1, max_length=1024)


class AccessToken(Record):
    access_token: str
    role: Role


@router.post("/auth/login")
async def login(body: Credentials, request: Request) -> AccessToken:
    state = request.app.state
    state.limiter.check("login", request.client.host if request.client else "local", 10)
    row = state.repository.get_user(body.username)
    verified = await asyncio.to_thread(matches_password, body.password, row["password_hash"] if row else DUMMY_HASH)
    if not verified or row is None:
        raise HTTPException(401, "Identifiants invalides")
    user = User(row["username"], row["role"])
    return AccessToken(access_token=issue_token(user, state.settings.jwt_secret), role=user.role)


def simulation(request: Request, user: User):
    state = request.app.state
    state.limiter.check("simulation", user.username, 20)
    return state.simulation


@router.post("/sim/reset")
async def reset(request: Request, user: Admin) -> dict[str, int]:
    return await simulation(request, user).reset()


@router.post("/sim/round/{n}")
async def start_round(n: Annotated[int, Path(ge=0, le=4)], request: Request, user: Admin) -> dict:
    simulation(request, user).start(n)
    return {"round": n, "started": True}


@router.post("/sim/scenario/{name}")
async def start_scenario(name: ScenarioName, request: Request, user: Admin) -> dict:
    simulation(request, user).start(SCENARIO_ROUNDS[name], name)
    return {"scenario": name, "started": True}


async def decide(id: str, request: Request, user: User, approved: bool) -> Decision:
    state = request.app.state
    repo = state.repository
    async with state.approvals:
        current = repo.get(Decision, id)
        if current is None:
            raise HTTPException(404, "Décision introuvable")
        if current.status != "pending":
            raise HTTPException(409, "Décision déjà traitée")
        status = "approved" if approved else "rejected"
        changed = current.model_copy(update={"status": status, "approved_by": user.username if approved else None})
        ts = state.clock.now()
        # Commit the decision and the audit entry in the same SQLite transaction.
        event = Event(event_id=uuid4(), ts=ts, type=f"human.{status}", source="api",
            round=state.active_round, csf_tag="RS.MI", payload={"decision_id": id, "user": user.username})
        with repo.connection:
            repo.write_many(Decision, [changed])
            await repo.record_event(event)
        await state.bus.publish(event)
        return changed


@router.post("/decisions/{id}/approve", response_model_exclude_none=True)
async def approve_decision(id: str, request: Request, user: Analyst) -> Decision:
    return await decide(id, request, user, True)


@router.post("/decisions/{id}/reject", response_model_exclude_none=True)
async def reject_decision(id: str, request: Request, user: Analyst) -> Decision:
    return await decide(id, request, user, False)


@router.post("/rules/{id}/approve")
async def approve_rule(id: str, request: Request, user: Analyst) -> list[RuleProposal]:
    state = request.app.state
    repo = state.repository
    async with state.approvals:
        rule = repo.get(RuleProposal, id)
        if rule is None:
            raise HTTPException(404, "Règle introuvable")
        if rule.status != "pending" or not (rule.checks.regression and rule.checks.fp_budget):
            raise HTTPException(409, "Règle non admissible à la validation")
        deployment = rule.model_copy(update={"status": "deployed", "checks": rule.checks.model_copy(update={"human": True})})
        event = Event(event_id=uuid4(), ts=state.clock.now(), type="rule.deployed", source="api",
            round=state.active_round, csf_tag="PR.PS", payload=deployment.model_dump(mode="json"))
        await state.bus.publish(event)
        return [deployment]
