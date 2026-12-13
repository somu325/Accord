import asyncio
from collections.abc import Coroutine
from typing import Any


async def off_loop[T](work: Coroutine[Any, Any, T]) -> T:
    """Run ``work`` on a worker thread with its own event loop, and wait for it.

    The Firestore client is synchronous. Called on the server's event loop, every read
    freezes everything else on this instance, live conversations included: their audio
    stutters and replies arrive late. Services build their HTTP clients per call, so they
    run the same on any loop.
    """
    return await asyncio.to_thread(asyncio.run, work)
