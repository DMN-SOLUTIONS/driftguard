"""Offline tests for the opt-in industrial ingestion boundary."""

import asyncio
import json
import unittest
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from driftguard.integrations.batching import batches, to_dataframe
from driftguard.integrations.industrial import (
    CHANNEL_UNITS,
    Channel,
    numeric_value,
    reading_from_values,
    require_fresh,
    utc_timestamp,
    validate_mapping,
)
from driftguard.integrations.mqtt import MqttReader, SnapshotAssembler
from driftguard.integrations.opcua import OpcUaReader

STAMP = datetime(2026, 12, 28, 10, tzinfo=UTC)


def channels():
    return {name: Channel("test/" + name, unit) for name, unit in CHANNEL_UNITS.items()}


def payload(name, **changes):
    data = {
        "value": 1.5,
        "timestamp": STAMP.isoformat(),
        "unit": CHANNEL_UNITS[name],
        "quality": "good",
    }
    data.update(changes)
    return json.dumps(data).encode()


class MappingTests(unittest.TestCase):
    def test_mapping_requires_all_unique_channels_and_units(self):
        mapping = channels()
        validate_mapping(mapping)
        mapping.pop("qgl")
        with pytest.raises(ValueError, match="exactly"):
            validate_mapping(mapping)
        mapping = channels()
        mapping["qgl"] = Channel("test/p_pdg", "m3/d")
        with pytest.raises(ValueError, match="unique"):
            validate_mapping(mapping)
        mapping["qgl"] = Channel("test/qgl", "m3/s")
        with pytest.raises(ValueError, match="unit"):
            validate_mapping(mapping)

    def test_values_and_timestamps_are_explicit(self):
        for value in (True, None, "1", float("nan"), float("inf")):
            with pytest.raises(ValueError, match="numeric|finite"):
                numeric_value(value)
        assert utc_timestamp("2026-12-28T11:00:00+01:00") == STAMP
        with pytest.raises(ValueError, match="timezone-aware"):
            utc_timestamp("2026-12-28T10:00:00")
        values = dict.fromkeys(CHANNEL_UNITS, 2.0)
        times = dict.fromkeys(CHANNEL_UNITS, STAMP)
        times["qgl"] += timedelta(seconds=2)
        with pytest.raises(ValueError, match="tolerance"):
            reading_from_values(values, times, 1)
        assert reading_from_values(values, times, 2).timestamp == times["qgl"]

    def test_mqtt_assembles_only_matching_timestamps(self):
        assembler = SnapshotAssembler(channels(), max_pending=2)
        names = list(CHANNEL_UNITS)
        for name in names[:-1]:
            assert assembler.accept("test/" + name, payload(name)) is None
        assert (
            assembler.accept("test/qgl", payload("qgl", timestamp="2026-12-28T10:00:01Z")) is None
        )
        reading = assembler.accept("test/qgl", payload("qgl"))
        assert reading.timestamp == STAMP
        assert reading.qgl == 1.5
        assert assembler.accept("test/qgl", payload("qgl")) is None

    def test_mqtt_rejects_bad_quality_units_and_conflicts(self):
        assembler = SnapshotAssembler(channels(), max_pending=1)
        for bad in ({"quality": "bad"}, {"unit": "wrong"}, {"value": True}):
            with pytest.raises(ValueError, match="unit|quality|numeric"):
                assembler.accept("test/qgl", payload("qgl", **bad))
        assembler.accept("test/qgl", payload("qgl"))
        with pytest.raises(ValueError, match="Conflicting"):
            assembler.accept("test/qgl", payload("qgl", value=9))
        with pytest.raises(ValueError, match="Unmapped"):
            assembler.accept("unknown", payload("qgl"))
        for seconds in range(3):
            stamp = (STAMP + timedelta(seconds=seconds)).isoformat()
            assembler.accept("test/qgl", payload("qgl", timestamp=stamp))
        assert len(assembler.pending) == 1


class AsyncTests(unittest.IsolatedAsyncioTestCase):
    async def test_opc_reads_good_values_and_rejects_bad_quality(self):
        good = True

        class Node:
            async def read_data_value(self, raise_on_bad_status):
                self.assert_read_only = not raise_on_bad_status
                return SimpleNamespace(
                    StatusCode=SimpleNamespace(is_good=lambda: good),
                    Value=SimpleNamespace(Value=2.5),
                    SourceTimestamp=STAMP,
                )

        client = SimpleNamespace(get_node=lambda address: Node())
        reader = OpcUaReader(
            "opc.tcp://example.invalid:4840",
            channels(),
            "Basic256Sha256,SignAndEncrypt,cert,key,servercert",
        )
        result = await reader.read_once(client)
        assert result.timestamp == STAMP
        assert result.p_pdg == 2.5
        good = False
        with pytest.raises(ValueError, match="Missing or bad"):
            await reader.read_once(client)

    async def test_batch_size_timeout_and_completion(self):
        values = dict.fromkeys(CHANNEL_UNITS, 1.0)
        times = dict.fromkeys(CHANNEL_UNITS, STAMP)
        reading = reading_from_values(values, times, 0)

        async def source():
            yield reading
            await asyncio.sleep(0.05)
            yield reading
            yield reading

        result = [batch async for batch in batches(source(), size=2, max_wait=0.01)]
        assert [len(batch) for batch in result] == [1, 2]
        assert len(to_dataframe(result[0])) == 1
        with pytest.raises(ValueError, match="empty"):
            to_dataframe([])

    async def test_unsafe_opc_endpoint_and_security_rejected(self):
        for endpoint, security in (
            ("opc.tcp://user:password@example.invalid", "Basic256Sha256,SignAndEncrypt,cert,key"),
            ("opc.tcp://example.invalid", "None"),
        ):
            with pytest.raises(ValueError, match="endpoint|configuration"):
                OpcUaReader(endpoint, channels(), security)

    async def test_mqtt_transport_subscribes_and_closes_without_publishing(self):
        now = datetime.now(UTC)

        class FakeClient:
            closed = False

            def tls_set_context(self, context):
                self.tls = context

            def connect(self, host, port, keepalive):
                return 0

            def subscribe(self, topics):
                self.topics = topics
                return 0, 1

            def loop_start(self):
                self.on_connect(self, None, None, SimpleNamespace(is_failure=False), None)
                for name, unit in CHANNEL_UNITS.items():
                    data = json.dumps(
                        {"value": 1, "timestamp": now.isoformat(), "unit": unit, "quality": "good"}
                    ).encode()
                    self.on_message(self, None, SimpleNamespace(topic="test/" + name, payload=data))

            def disconnect(self):
                self.closed = True

            def loop_stop(self):
                pass

        client = FakeClient()
        with patch("paho.mqtt.client.Client", return_value=client):
            stream = MqttReader("example.invalid", channels()).readings()
            reading = await asyncio.wait_for(anext(stream), 2)
            await stream.aclose()
        assert reading.timestamp == now
        assert len(client.topics) == len(CHANNEL_UNITS)
        assert client.closed
        assert client.tls is not None

    async def test_freshness_rejects_stale_and_future(self):
        now = datetime.now(UTC)
        require_fresh(now, 60)
        for stamp in (now - timedelta(seconds=61), now + timedelta(seconds=10)):
            with pytest.raises(ValueError, match="stale|future"):
                require_fresh(stamp, 60)
