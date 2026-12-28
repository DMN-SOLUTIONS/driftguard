"""Read-only MQTT subscriptions for explicitly mapped sensor channels."""

from __future__ import annotations

import asyncio
import json
import ssl
from collections import OrderedDict
from collections.abc import AsyncIterator, Mapping
from datetime import datetime
from typing import Any

from driftguard.integrations.industrial import (
    Channel,
    numeric_value,
    reading_from_values,
    require_fresh,
    utc_timestamp,
    validate_mapping,
)
from driftguard.shared.schemas.events import SensorReading


class SnapshotAssembler:
    """Join MQTT channel messages with the same source timestamp into complete snapshots."""

    def __init__(self, channels: Mapping[str, Channel], max_pending: int = 128) -> None:
        validate_mapping(channels)
        if max_pending < 1:
            raise ValueError("max_pending must be positive")
        self.by_topic = {
            channel.address: (name, channel.unit) for name, channel in channels.items()
        }
        self.max_pending = max_pending
        self.pending: OrderedDict[datetime, dict[str, Any]] = OrderedDict()
        self.completed: OrderedDict[datetime, None] = OrderedDict()

    def accept(self, topic: str, payload: bytes) -> SensorReading | None:
        """Accept JSON with value, timestamp, unit and quality; reject ambiguous data."""
        if topic not in self.by_topic:
            raise ValueError("Unmapped MQTT topic")
        name, unit = self.by_topic[topic]
        data = json.loads(payload)
        if not isinstance(data, dict) or data.get("unit") != unit or data.get("quality") != "good":
            raise ValueError("Invalid MQTT unit or quality")
        stamp = utc_timestamp(data["timestamp"])
        value = numeric_value(data["value"])
        if stamp in self.completed:
            return None
        bucket = self.pending.setdefault(stamp, {})
        if name in bucket and bucket[name] != value:
            del self.pending[stamp]
            raise ValueError("Conflicting MQTT channel values")
        bucket[name] = value
        while len(self.pending) > self.max_pending:
            self.pending.popitem(last=False)
        if len(bucket) != len(self.by_topic):
            return None
        del self.pending[stamp]
        self.completed[stamp] = None
        while len(self.completed) > self.max_pending:
            self.completed.popitem(last=False)
        return reading_from_values(bucket, dict.fromkeys(bucket, stamp), 0)


class MqttReader:
    """Subscribe over TLS and yield complete snapshots; no publish API is exposed."""

    def __init__(
        self,
        host: str,
        channels: Mapping[str, Channel],
        port: int = 8883,
        username: str | None = None,
        password: str | None = None,
        max_age_seconds: float = 60.0,
    ) -> None:
        validate_mapping(channels)
        self.host, self.port = host, port
        self.channels = dict(channels)
        self.username, self.password = username, password
        self.max_age_seconds = max_age_seconds

    async def readings(self) -> AsyncIterator[SensorReading]:
        """Consume mapped topics. Fail on queue overflow rather than silently losing data."""
        import paho.mqtt.client as mqtt

        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[tuple[str, bytes] | Exception] = asyncio.Queue(maxsize=1024)
        overflow = asyncio.Event()
        assembler = SnapshotAssembler(self.channels)
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        client.tls_set_context(ssl.create_default_context())
        if self.username is not None:
            client.username_pw_set(self.username, self.password)

        def enqueue(item: tuple[str, bytes] | Exception) -> None:
            if queue.full():
                overflow.set()
            else:
                queue.put_nowait(item)

        def on_connect(client: Any, userdata: Any, flags: Any, reason: Any, props: Any) -> None:
            if reason.is_failure:
                loop.call_soon_threadsafe(enqueue, ConnectionError("MQTT connection rejected"))
                return
            result, _ = client.subscribe([(c.address, 1) for c in self.channels.values()])
            if result != mqtt.MQTT_ERR_SUCCESS:
                loop.call_soon_threadsafe(enqueue, ConnectionError("MQTT subscription failed"))

        def on_message(client: Any, userdata: Any, message: Any) -> None:
            loop.call_soon_threadsafe(enqueue, (message.topic, bytes(message.payload)))

        def on_subscribe(client: Any, userdata: Any, mid: Any, reasons: Any, props: Any) -> None:
            if any(reason.is_failure for reason in reasons):
                loop.call_soon_threadsafe(enqueue, ConnectionError("MQTT subscription rejected"))

        def on_disconnect(client: Any, userdata: Any, flags: Any, reason: Any, props: Any) -> None:
            loop.call_soon_threadsafe(enqueue, ConnectionError("MQTT disconnected"))

        client.on_connect, client.on_message, client.on_disconnect = (
            on_connect,
            on_message,
            on_disconnect,
        )
        client.on_subscribe = on_subscribe
        try:
            await asyncio.to_thread(client.connect, self.host, self.port, 60)
            client.loop_start()
            while True:
                item = await queue.get()
                if overflow.is_set():
                    raise BufferError("MQTT input queue overflow")
                if isinstance(item, Exception):
                    raise item
                reading = assembler.accept(*item)
                if reading is not None:
                    require_fresh(reading.timestamp, self.max_age_seconds)
                    yield reading
        finally:
            client.disconnect()
            await asyncio.to_thread(client.loop_stop)
