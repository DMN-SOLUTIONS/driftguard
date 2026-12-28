# Read-only industrial ingestion

Install the optional clients with `pip install -e ".[industrial]"`. The adapters
are opt-in. Importing them does not connect to a broker or PLC. They do not
publish MQTT messages, write OPC UA nodes, or invoke methods.

The existing `SensorReading` model requires all eight channels below. Configure
the actual topic or node identifier for each channel and verify its engineering
unit at the source. There are no implicit unit conversions.

| Channel | Unit |
| --- | --- |
| p_pdg, p_tpt, p_mon_ckp, p_jus_ckgl | kgf/cm2 |
| t_tpt, t_jus_ckp, t_jus_ckgl | degC |
| qgl | m3/d |

## MQTT

Each mapped topic carries a JSON object such as
`{"value": 55.0, "timestamp": "2026-12-28T10:00:00Z", "unit": "degC", "quality": "good"}`.
All eight values must have the same timezone-aware source timestamp. Duplicate
values are tolerated; conflicting values, bad quality, wrong units and
nonfinite values stop the stream. Incomplete timestamp groups are bounded and
the oldest are discarded when the buffer fills. Live readers reject stale
snapshots by default after 60 seconds and timestamps over 5 seconds ahead.
MQTT uses TLS with the system trust store and QoS 1 subscriptions. Configure
credentials at runtime through your secret manager if required.

Example (synthetic topic names):

```python
from driftguard.integrations.industrial import CHANNEL_UNITS, Channel
from driftguard.integrations.mqtt import MqttReader
from driftguard.integrations.batching import batches, to_dataframe

channels = {name: Channel(f"plant/example/{name}", unit)
            for name, unit in CHANNEL_UNITS.items()}
reader = MqttReader("broker.example", channels)

async def consume():
    async for batch in batches(reader.readings(), size=100, max_wait=5):
        frame = to_dataframe(batch)
        # Pass frame to an explicitly configured DriftGuardOrchestrator.
```

## OPC UA

Use the same mapping with explicit NodeIds. `OpcUaReader` requires
Basic256Sha256/SignAndEncrypt, a client certificate and key, and a pinned server
certificate. Supply the security string from protected runtime configuration;
do not commit keys or passwords. The format is
`Basic256Sha256,SignAndEncrypt,client.pem,key.pem,server.der`.
The server certificate must be verified out of band. The reader accepts only
good-quality values with source timestamps, and rejects snapshots whose channel
timestamps differ by more than `max_skew_seconds` (default 1). The configured
units are an operator assertion; the adapter does not read or verify OPC UA
engineering-unit metadata.

Use `reader.readings(interval_seconds=1)` with the same batching interface.
Connection and validation errors propagate to the caller. Decide how to
recover and alert at the deployment boundary; missing values are never
replaced with zero. These adapters do not validate machine safety or establish
fitness for a particular plant. Tests use synthetic messages and a fake client.
To additionally exercise a synthetic loopback OPC UA server, run
`DRIFTGUARD_TEST_OPCUA_LOOPBACK=1 pytest tests/test_opcua_loopback.py` with
the industrial extra installed. The loopback test uses no security policy
only for its isolated test server; the production reader requires encryption.
