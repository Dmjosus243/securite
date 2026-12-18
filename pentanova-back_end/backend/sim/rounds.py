import asyncio
import logging
from datetime import timedelta

from backend.bus import EventBus
from backend.db.models import Client, Device, Event, GroundTruth, RoundMetrics, Transaction
from backend.db.repository import Repository
from backend.sim.clock import BASE_TIME, SimClock
from backend.sim.generator import Population, generate
from backend.sim.metrics import calculate
from backend.sim.scenarios import ScenarioName, event_id, observation, scenario_events, subject_id
from backend.sim.swarm import HOLDOUT_CASE, TRAINING_CASES
from backend.sim.truth import TruthStore

logger = logging.getLogger(__name__)
SCENARIO_ROUNDS: dict[ScenarioName, int] = {"maman-chantal": 1, "diversion": 2, "holdout": 4}
METRIC_EVENTS = {"alert.raised", "decision.made", "action.executed"}
INPUT_EVENTS = {"sim.swapped", "session.started", "tx.created", "infra.metric"}


class SimulationBusy(Exception):
    pass


class Simulation:
    def __init__(self, repository: Repository, bus: EventBus, clock: SimClock, seed: int):
        self.repository = repository
        self.truth = TruthStore(repository.connection)
        self.bus = bus
        self.clock = clock
        self.seed = seed
        self.population: Population | None = None
        self.task: asyncio.Task | None = None
        self.resetting = False

    def check_available(self) -> None:
        if self.resetting or (self.task is not None and not self.task.done()):
            raise SimulationBusy

    async def load_population(self) -> Population:
        population = await asyncio.to_thread(generate, self.seed)
        self.repository.reset_simulation(population)
        self.truth.save(
            GroundTruth(event_id=event_id(f"baseline:{self.seed}:{tx.tx_id}"),
                        round=0, is_attack=False, attack_id=None)
            for tx in population.transactions
        )
        self.population = population
        self.clock.reset()
        return population

    async def reset(self) -> dict[str, int]:
        self.check_available()
        self.resetting = True
        try:
            population = await self.load_population()
            return {"clients": len(population.clients), "transactions": len(population.transactions)}
        finally:
            self.resetting = False

    def start(self, number: int, scenario: ScenarioName | None = None) -> None:
        self.check_available()
        self.task = asyncio.create_task(self.run(number, scenario))
        self.task.add_done_callback(self.log_failure)

    @staticmethod
    def log_failure(task: asyncio.Task) -> None:
        if not task.cancelled() and (error := task.exception()) is not None:
            logger.error("Échec du rejeu de la simulation", exc_info=error)

    async def stop(self) -> None:
        if self.task is not None and not self.task.done():
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)

    async def publish(self, event: Event) -> None:
        self.clock.advance(event.ts)
        await self.bus.publish(event)

    async def baseline(self, population: Population) -> None:
        first = BASE_TIME - timedelta(days=30, minutes=2)
        for client in population.clients:
            await self.publish(observation(f"baseline:{self.seed}:{client.client_id}", first,
                "client.created", client.model_dump(mode="json"), number=0, tag="ID.AM"))
        history = [
            (session.started_at, "session.started", session.session_id, session)
            for session in population.sessions
        ] + [(tx.ts, "tx.created", tx.tx_id, tx) for tx in population.transactions]
        for instant, kind, key, record in sorted(history):
            await self.publish(observation(f"baseline:{self.seed}:{key}", instant, kind,
                record.model_dump(mode="json", exclude_none=True), number=0))

    def seed_subjects(self, events: list[Event], remote_sessions: set[str]) -> None:
        clients = []
        devices = []
        for event in events:
            if event.type != "session.started":
                continue
            data = event.payload
            clients.append(Client(
                client_id=data["client_id"], kind="individual", city=data["location"],
                currency="USD", monthly_income=2000, opened_at=BASE_TIME - timedelta(days=400),
                preferred_channel="app", known_suppliers=[],
            ))
            devices.append(Device(
                device_id=data["device_id"], client_id=data["client_id"], os="Android",
                first_seen=event.ts, is_usual=event.round == 4,
                remote_access_on=str(event.event_id) in remote_sessions,
                accessibility_on=str(event.event_id) in remote_sessions,
            ))
        with self.repository.connection:
            self.repository.write_many(Client, clients)
            self.repository.write_many(Device, devices)

    def fixtures(self, number: int, scenario: ScenarioName | None):
        if scenario:
            events = scenario_events(scenario)
            labels = [
                GroundTruth(event_id=event.event_id, round=number, is_attack=True, attack_id=scenario)
                for event in events if event.type in INPUT_EVENTS
            ]
            return events, labels

        events, labels = [], []
        cases = (HOLDOUT_CASE,) if number == 4 else TRAINING_CASES
        normal = generate(self.seed + number, client_count=12, transaction_count=90)
        for case in cases:
            samples, truth = case().generate(number, normal)
            events.extend(samples)
            labels.extend(truth)
        offset = timedelta(days=number + 30)
        for session, tx in zip(normal.sessions, normal.transactions, strict=True):
            session_data = session.model_dump(mode="json")
            tx_data = tx.model_dump(mode="json", exclude_none=True)
            for key in ("session_id", "client_id", "device_id"):
                session_data[key] = subject_id(f"baseline:{number}:{session_data[key]}")
            for key in ("session_id", "client_id", "tx_id"):
                tx_data[key] = subject_id(f"baseline:{number}:{tx_data[key]}")
            session_data["started_at"] = (session.started_at + offset).isoformat()
            tx_data["ts"] = (tx.ts + offset).isoformat()
            session_event = observation(session_data["session_id"], session.started_at + offset,
                "session.started", session_data, number=number)
            tx_event = observation(tx_data["tx_id"], tx.ts + offset, "tx.created", tx_data, number=number)
            events.extend((session_event, tx_event))
            labels.append(GroundTruth(event_id=tx_event.event_id, round=number, is_attack=False, attack_id=None))
        return sorted(events, key=lambda event: event.ts), labels

    async def run(self, number: int, scenario: ScenarioName | None) -> None:
        captured: list[Event] = []

        async def collect(event: Event) -> None:
            if event.round == number:
                captured.append(event)

        unsubscribe = self.bus.subscribe(METRIC_EVENTS, collect)
        scope = f"{self.seed}:{scenario or 'round'}:{number}"
        try:
            events, labels = self.fixtures(number, scenario) if number else ([], [])
            population = (self.population or await self.load_population()) if number == 0 else None
            first = events[0].ts if events else BASE_TIME - timedelta(days=30, minutes=2)
            last = events[-1].ts if events else BASE_TIME
            await self.publish(observation(f"{scope}:start", first, "round.started",
                {"round": number}, number=number, tag="GV.OV"))
            if population is not None:
                await self.baseline(population)
            else:
                remote_sessions = {
                    str(label.event_id) for label in labels if number == 4 and label.is_attack
                }
                self.seed_subjects(events, remote_sessions)
                self.truth.save(labels)
                previous = first
                for event in events:
                    if scenario is not None and event.ts > previous:
                        await asyncio.sleep((event.ts - previous).total_seconds() / self.clock.speed)
                    await self.publish(event)
                    previous = event.ts
            all_events = [event for event in events if event.type in INPUT_EVENTS] + captured
            if population is not None:
                for target in {event.payload["target_id"] for event in captured if event.type == "alert.raised"}:
                    tx = self.repository.get(Transaction, target)
                    if tx is None:
                        continue
                    event = observation(f"baseline:{self.seed}:{tx.tx_id}", tx.ts, "tx.created",
                        tx.model_dump(mode="json", exclude_none=True), number=0)
                    all_events.append(event)
                    labels.append(GroundTruth(event_id=event.event_id, round=0, is_attack=False, attack_id=None))
            run_labels = (
                {str(label.event_id): label for label in labels}
                if population is not None else self.truth.labels(number)
            )
            metrics = calculate(number, all_events, run_labels,
                normal_total=len(population.transactions) if population is not None else None)
            with self.repository.connection:
                self.repository.write_many(RoundMetrics, [metrics])
            await self.publish(observation(f"{scope}:end", last, "round.completed",
                {"round": number, "metrics": metrics.model_dump(mode="json")}, number=number, tag="GV.OV"))
        finally:
            unsubscribe()
            self.clock.resume()
