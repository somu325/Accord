import asyncio
import time

from accord_api.off_loop import off_loop


async def _blocking_storage_call() -> str:
    # A synchronous Firestore read looks like this to the event loop.
    time.sleep(0.3)  # noqa: ASYNC251 - the blocking call is the point of the test
    return "row"


async def test_a_blocking_call_off_the_loop_leaves_the_conversation_running() -> None:
    ticks = 0

    async def audio_relay() -> None:
        nonlocal ticks
        while True:
            await asyncio.sleep(0.01)
            ticks += 1

    relay = asyncio.create_task(audio_relay())
    await asyncio.sleep(0)
    assert await off_loop(_blocking_storage_call()) == "row"
    relay.cancel()
    # About 30 ticks fit in the 0.3 s call; on the loop itself there would be none.
    assert ticks >= 10


async def test_errors_from_the_worker_reach_the_caller() -> None:
    async def fails() -> None:
        raise LookupError("missing")

    try:
        await off_loop(fails())
    except LookupError as exc:
        assert str(exc) == "missing"
    else:
        raise AssertionError("the error was swallowed")
