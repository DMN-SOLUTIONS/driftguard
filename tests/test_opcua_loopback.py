"""Opt-in synthetic OPC UA loopback test. Never connects to a plant."""

import asyncio
import os
import socket
from datetime import UTC, datetime

import pytest

from driftguard.integrations.industrial import CHANNEL_UNITS, Channel
from driftguard.integrations.opcua import OpcUaReader


@pytest.mark.skipif(os.getenv("DRIFTGUARD_TEST_OPCUA_LOOPBACK") != "1", reason="opt-in loopback")
def test_synthetic_opcua_source_timestamps():
    asyncua = pytest.importorskip("asyncua")

    async def exercise():
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        server = asyncua.Server()
        await server.init()
        endpoint = f"opc.tcp://127.0.0.1:{port}/test/"
        server.set_endpoint(endpoint)
        # Local test server only. Production readers require SignAndEncrypt.
        server.set_security_policy([asyncua.ua.SecurityPolicyType.NoSecurity])
        namespace = await server.register_namespace("urn:synthetic:driftguard:test")
        channels = {}
        stamp = datetime.now(UTC)
        for name, unit in CHANNEL_UNITS.items():
            node = await server.nodes.objects.add_variable(namespace, name, 1.5)
            await node.write_value(
                asyncua.ua.DataValue(asyncua.ua.Variant(1.5), SourceTimestamp=stamp)
            )
            channels[name] = Channel(node.nodeid.to_string(), unit)
        async with server, asyncua.Client(endpoint) as client:
            reader = OpcUaReader(
                endpoint, channels, "Basic256Sha256,SignAndEncrypt,cert,key,servercert"
            )
            reading = await reader.read_once(client)
            assert reading.timestamp == stamp
            assert reading.qgl == 1.5

    asyncio.run(exercise())
