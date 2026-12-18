import asyncio
import logging
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from typing import Protocol

from backend.db.models import Event, Level

logger = logging.getLogger(__name__)

Handler = Callable[[Event], Awaitable[list[Event] | None]]


@dataclass(frozen=True)
class AgentContext:
    db: object
    ledger: object
    llm: object
    tools: object
    clock: object


class Agent(Protocol):
    name: str
    subscribes: set[str]
    max_level: Level

    async def handle(self, event: Event, ctx: AgentContext) -> list[Event]:
        ...


class NoopAgent:
    name = "noop"
    subscribes = {"tx.created"}
    max_level: Level = "N0"

    async def handle(self, event: Event, ctx: AgentContext) -> list[Event]:
        return []


class EventBus:
    def __init__(self):
        self.handlers: list[tuple[frozenset[str], Handler]] = []
        self.queue: asyncio.Queue[tuple[Event, asyncio.Future[None]]] = asyncio.Queue()
        self.worker: asyncio.Task[None] | None = None

    def subscribe(self, types: Iterable[str], handler: Handler) -> Callable[[], None]:
        item = (frozenset(types), handler)
        self.handlers.append(item)

        def unsubscribe() -> None:
            if item in self.handlers:
                self.handlers.remove(item)

        return unsubscribe

    def attach(self, agent: Agent, ctx: AgentContext) -> Callable[[], None]:
        async def handle(event: Event) -> list[Event]:
            try:
                return await agent.handle(event, ctx)
            except Exception:
                logger.exception("Échec de l’agent %s sur %s", agent.name, event.type)
                return []

        return self.subscribe(agent.subscribes, handle)

    def start(self) -> None:
        self.worker = asyncio.create_task(self.run())

    async def stop(self) -> None:
        if self.worker is not None:
            await self.queue.join()
            self.worker.cancel()
            await asyncio.gather(self.worker, return_exceptions=True)
            self.worker = None

    async def publish(self, event: Event) -> None:
        if self.worker is None:
            raise RuntimeError("Le bus doit être démarré")
        event = Event.model_validate(event.model_dump() if isinstance(event, Event) else event)
        if asyncio.current_task() is self.worker:
            await self.deliver(event)
            return
        done = asyncio.get_running_loop().create_future()
        await self.queue.put((event, done))
        await done

    async def deliver(self, event: Event) -> None:
        children = []
        for types, handle in tuple(self.handlers):
            if not types or event.type in types:
                children.extend(await handle(event.model_copy(deep=True)) or [])
        for child in children:
            await self.publish(child)

    async def run(self) -> None:
        while True:
            event, done = await self.queue.get()
            try:
                await self.deliver(event)
            except Exception as exc:
                if not done.done():
                    done.set_exception(exc)
            else:
                if not done.done():
                    done.set_result(None)
            finally:
                self.queue.task_done()
