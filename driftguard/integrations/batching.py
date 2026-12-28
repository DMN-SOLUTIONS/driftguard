"""Bounded batching for the existing DataFrame pipeline."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterable, AsyncIterator

from driftguard.shared.schemas.events import SensorReading


async def batches(
    source: AsyncIterable[SensorReading], size: int = 100, max_wait: float = 5.0
) -> AsyncIterator[list[SensorReading]]:
    """Yield on size or elapsed time, preserving an in-flight read across timed flushes."""
    if size < 1 or max_wait <= 0:
        raise ValueError("Batch size and wait must be positive")
    iterator = source.__aiter__()
    pending = None
    batch: list[SensorReading] = []
    loop = asyncio.get_running_loop()
    deadline = None
    try:
        while True:
            if pending is None:
                pending = asyncio.ensure_future(anext(iterator))
            timeout = None if deadline is None else max(0, deadline - loop.time())
            done, _ = await asyncio.wait({pending}, timeout=timeout)
            if not done:
                yield batch
                batch, deadline = [], None
                continue
            try:
                reading = pending.result()
            except StopAsyncIteration:
                if batch:
                    yield batch
                return
            pending = None
            batch.append(reading)
            if deadline is None:
                deadline = loop.time() + max_wait
            if len(batch) >= size:
                yield batch
                batch, deadline = [], None
    finally:
        if pending is not None and not pending.done():
            pending.cancel()
            await asyncio.gather(pending, return_exceptions=True)
        close = getattr(iterator, "aclose", None)
        if close is not None:
            await close()


def to_dataframe(batch: list[SensorReading]):
    """Convert complete readings to the timestamp-indexed frame used by run_pipeline."""
    import pandas as pd

    if not batch:
        raise ValueError("Cannot create an empty sensor batch")
    return pd.DataFrame([reading.model_dump() for reading in batch]).set_index("timestamp")
