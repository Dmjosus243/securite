import asyncio
import sys
from collections.abc import Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.api.auth import RateLimiter
from backend.api.commands import router as commands
from backend.api.queries import router as queries
from backend.api.websocket import router as websocket
from backend.bus import Agent, AgentContext, EventBus, NoopAgent
from backend.config import Settings
from backend.db.models import Event, LedgerEntry, Record
from backend.db.repository import Repository
from backend.sim.clock import SimClock
from backend.sim.rounds import Simulation, SimulationBusy


@dataclass(frozen=True)
class Ledger:
    append: Callable[[str, dict], LedgerEntry]


@dataclass(frozen=True)
class ReadRepository:
    get: Callable[[type[Record], str | int], Record | None]
    list: Callable[[type[Record]], list[Record]]


def create_app(settings: Settings | None = None, *,
               agents: tuple[Agent, ...] = (), llm: object = None, tools: object = None) -> FastAPI:
    config = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        repo = Repository(config.db_path)
        bus = EventBus()
        clock = SimClock(config.sim_speed)
        app.state.settings = config
        app.state.repository = repo
        app.state.bus = bus
        app.state.clock = clock
        app.state.active_round = 0
        app.state.limiter = RateLimiter()
        app.state.approvals = asyncio.Lock()
        simulation = Simulation(repo, bus, clock, config.sim_seed)
        app.state.simulation = simulation

        async def update_round(event: Event) -> None:
            app.state.active_round = event.round

        bus.subscribe((), repo.record_event)
        bus.subscribe({"round.started"}, update_round)
        def get_record(model: type[Record], key: str | int) -> Record | None:
            return repo.get(model, key)

        def list_records(model: type[Record]) -> list[Record]:
            return repo.list(model)

        def append_ledger(kind: str, payload: dict) -> LedgerEntry:
            with repo.connection:
                return repo.append(kind, payload, clock.now())

        context = AgentContext(ReadRepository(get_record, list_records), Ledger(append_ledger), llm, tools, clock)
        for agent in agents or (NoopAgent(),):
            bus.attach(agent, context)
        bus.start()
        try:
            yield
        finally:
            await simulation.stop()
            await bus.stop()
            repo.close()

    app = FastAPI(title="KENGELA", version="1.0.0", lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=[config.frontend_origin],
        allow_credentials=True, allow_methods=["GET", "POST"], allow_headers=["Authorization", "Content-Type"])

    @app.get("/api/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "llm_provider": config.llm_provider}

    def error(status: int, message: str, headers=None) -> JSONResponse:
        return JSONResponse({"error": {"code": HTTPStatus(status).name.lower(), "message": message}},
                            status_code=status, headers=headers)

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
        return error(exc.status_code, exc.detail, exc.headers)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError) -> JSONResponse:
        return error(422, "Les paramètres de la requête sont invalides")

    @app.exception_handler(SimulationBusy)
    async def busy(request: Request, exc: SimulationBusy) -> JSONResponse:
        return error(409, "Une simulation est déjà en cours")

    @app.exception_handler(500)
    async def internal_error(request: Request, exc: Exception) -> JSONResponse:
        return error(500, "Erreur interne")

    app.include_router(commands)
    app.include_router(queries)
    app.include_router(websocket)
    return app


app = create_app()
