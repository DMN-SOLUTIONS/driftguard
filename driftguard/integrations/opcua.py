"""Read-only OPC UA polling. Install the optional industrial dependencies to connect."""

from __future__ import annotations

from collections.abc import AsyncIterator, Mapping
from urllib.parse import urlsplit

from driftguard.integrations.industrial import (
    Channel,
    reading_from_values,
    require_fresh,
    utc_timestamp,
    validate_mapping,
)
from driftguard.shared.schemas.events import SensorReading


class OpcUaReader:
    """Read configured nodes; never write values or invoke machine methods."""

    def __init__(
        self,
        endpoint: str,
        channels: Mapping[str, Channel],
        security: str,
        max_skew_seconds: float = 1.0,
        max_age_seconds: float = 60.0,
    ) -> None:
        validate_mapping(channels)
        parsed = urlsplit(endpoint)
        if parsed.scheme != "opc.tcp" or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("An OPC TCP endpoint without embedded credentials is required")
        if (
            not security.startswith("Basic256Sha256,SignAndEncrypt,")
            or len(security.split(",")) != 5
        ):
            raise ValueError("Basic256Sha256 SignAndEncrypt configuration is required")
        if not all(security.split(",")[2:]):
            raise ValueError("Client key and pinned server certificate are required")
        self.endpoint = endpoint
        self.channels = dict(channels)
        self.security = security
        self.max_skew_seconds = max_skew_seconds
        self.max_age_seconds = max_age_seconds

    async def read_once(self, client: object) -> SensorReading:
        """Read source timestamps and good-quality values from an already connected client."""
        values, timestamps = {}, {}
        for name, channel in self.channels.items():
            node = client.get_node(channel.address)  # type: ignore[attr-defined]
            data = await node.read_data_value(raise_on_bad_status=False)
            if not data.StatusCode.is_good() or data.Value is None or data.SourceTimestamp is None:
                raise ValueError(f"Missing or bad OPC UA data for {name}")
            values[name] = data.Value.Value
            timestamps[name] = utc_timestamp(data.SourceTimestamp)
        return reading_from_values(values, timestamps, self.max_skew_seconds)

    async def readings(self, interval_seconds: float = 1.0) -> AsyncIterator[SensorReading]:
        """Poll an explicitly secured endpoint until the caller closes the iterator."""
        import asyncio

        from asyncua import Client

        if interval_seconds <= 0:
            raise ValueError("Polling interval must be positive")
        client = Client(url=self.endpoint)
        await client.set_security_string(self.security)
        async with client:
            while True:
                reading = await self.read_once(client)
                require_fresh(reading.timestamp, self.max_age_seconds)
                yield reading
                await asyncio.sleep(interval_seconds)
