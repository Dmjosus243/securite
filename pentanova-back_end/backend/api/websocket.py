import asyncio

from anyio import CancelScope
from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect

from backend.api.auth import authenticate
from backend.db.models import Event

router = APIRouter()


@router.websocket("/ws/live")
async def live(websocket: WebSocket) -> None:
    state = websocket.app.state
    origin = websocket.headers.get("origin")
    if origin is not None and origin != state.settings.frontend_origin:
        await websocket.close(code=1008)
        return
    try:
        authenticate(websocket.query_params.get("token", ""), state.settings)
    except HTTPException:
        await websocket.close(code=1008)
        return

    queue: asyncio.Queue[Event] = asyncio.Queue(maxsize=2048)
    overflow = asyncio.Event()

    async def enqueue(event: Event) -> None:
        if not overflow.is_set():
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                overflow.set()

    async def send() -> None:
        while True:
            event = await queue.get()
            await websocket.send_json(event.model_dump(mode="json"))

    async def receive() -> None:
        while (await websocket.receive())["type"] != "websocket.disconnect":
            pass

    unsubscribe = state.bus.subscribe((), enqueue)
    tasks = set()
    try:
        await websocket.accept()
        tasks = {asyncio.create_task(send()), asyncio.create_task(receive()), asyncio.create_task(overflow.wait())}
        completed, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in completed:
            task.result()
        if overflow.is_set():
            await websocket.close(code=1013)
    except (WebSocketDisconnect, OSError):
        pass
    finally:
        unsubscribe()
        for task in tasks:
            task.cancel()
        with CancelScope(shield=True):
            await asyncio.gather(*tasks, return_exceptions=True)
