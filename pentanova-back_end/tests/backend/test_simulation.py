import asyncio
from datetime import timedelta
from time import perf_counter

from pydantic import ValidationError
import pytest

from backend.bus import EventBus
from backend.db.models import Event
from backend.db.repository import Repository
from backend.sim.clock import BASE_TIME, SimClock
from backend.sim.generator import generate
from backend.sim.rounds import Simulation
from backend.sim.scenarios import observation
from backend.sim.swarm import HOLDOUT_CASE, TRAINING_CASES


def test_generator():
    started = perf_counter()
    data = generate(42)
    elapsed = perf_counter() - started
    print(f"Générateur : {elapsed:.2f} s")
    assert elapsed < 30
    assert (len(data.clients), len(data.agents), len(data.transactions)) == (5000, 150, 100_000)
    assert sum(item.kind == "individual" for item in data.clients) == 4250
    assert max(tx.ts for tx in data.transactions) - min(tx.ts for tx in data.transactions) > timedelta(days=29)
    small = generate(7, client_count=12, transaction_count=100)
    assert small == generate(7, client_count=12, transaction_count=100)
    assert small != generate(8, client_count=12, transaction_count=100)


def test_truth_rejected_at_event_boundary():
    payload = {"source": "api", "metric": "login_failures", "value": 4, "attack_id": "secret"}
    with pytest.raises(ValidationError):
        observation("bad", BASE_TIME, "infra.metric", payload, number=1)


def test_training_cases_and_holdout_are_isolated(tmp_path):
    async def run():
        repo = Repository(tmp_path / "rounds.db")
        bus = EventBus()
        clock = SimClock(3600)
        sim = Simulation(repo, bus, clock, 42)
        seen = []

        async def capture(event: Event):
            if event.type == "tx.created":
                seen.append(event)

        bus.subscribe((), repo.record_event)
        bus.subscribe((), capture)
        bus.start()
        try:
            for number in range(1, 5):
                assert sim.fixtures(number, None) == sim.fixtures(number, None)
                await sim.run(number, None)
            for number in range(1, 4):
                assert {label.attack_id for label in sim.truth.labels(number).values() if label.is_attack} == {
                    case.params.code for case in TRAINING_CASES
                }
            assert {label.attack_id for label in sim.truth.labels(4).values() if label.is_attack} == {
                HOLDOUT_CASE.params.code
            }
            assert len(seen) > 360
            assert all("attack_id" not in event.payload and "is_attack" not in event.payload for event in seen)
            assert repo.ledger_verify()["valid"]
            with repo.connection:
                repo.connection.execute("UPDATE ledger SET type = ? WHERE seq = ?", ("invalid", 1))
            assert repo.ledger_verify()["broken_at"] == 1
        finally:
            await bus.stop()
            repo.close()

    asyncio.run(run())
