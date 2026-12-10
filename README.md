# Dragino LoRaWAN

Read and control Dragino devices through ChirpStack or The Things Stack using
[`lorawan-connection`](https://github.com/home-assistant-libs/lorawan-connection).

This library powers the
[Dragino LoRaWAN Home Assistant integration](https://github.com/tomfrenzel/home-assistant-dragino-lorawan).

| Model | Readings | Commands | Automatic discovery |
| --- | --- | --- | --- |
| LT22222-L | Relays, digital outputs/inputs, voltages, currents, counters, trigger flags, firmware and TDC | I/O, modes, triggers, counts and interval; see [LT22222-L protocol](docs/devices/lt22222-l.md) | ChirpStack, TTS |
| LDS02 | Door and combined leak state, alarm, opening and EDC counts, duration, battery | Interval, count reset, event reporting, timeout; see [LDS02 protocol](docs/devices/lds02.md) | ChirpStack, TTS |
| LWL02 | Water leak, combined contact, alarm, event count, last leak duration, battery | Interval, reset count, event reporting; see [LWL02 protocol](docs/devices/lwl02.md) | ChirpStack, TTS |
| LHT65 | Temperature, humidity, battery, external probes, counts, timestamp | Interval, evidence-gated external mode, mode-7 count; see [LHT65 protocol](docs/devices/lht65.md) | TTS |
| LHT65N | Temperature, humidity, battery, external probes, counts, time, alarm configuration, firmware | Interval, confirmed uplinks, probe mode, count, ID reporting, time sync; see [LHT65N protocol](docs/devices/lht65n.md) | ChirpStack |
| LHT52 | Temperature, humidity, external probe and time, battery and firmware from status reports | Reporting interval, confirmed uplinks, status and probe ID requests; see [LHT52 protocol](docs/devices/lht52.md) | TTS |
| CPL03-LB | Single contact/alarm, three pulse counters or contact inputs, directional people counts, configuration, battery, firmware | See [CPL03-LB protocol](docs/devices/cpl03-lb.md) | ChirpStack, TTS |
| LDDS75 | Distance, battery, interrupt, DS18B20 temperature, sensor detection | Reporting interval; see [LDDS75 protocol](docs/devices/ldds75.md) | ChirpStack, TTS |
| DDS45-LB | Distance, battery, interrupt, DS18B20 temperature, sensor detection, firmware and band from status reports | Status request, reporting interval, interrupt mode, time sync; see [DDS45-LB protocol](docs/devices/dds45-lb.md) | ChirpStack, TTS |
| LSE01 | Calibrated or raw soil moisture/temperature/conductivity, DS18B20 temperature, battery, interrupt, firmware | Reporting interval, confirmed uplinks, raw/calibrated mode; see [LSE01 protocol](docs/devices/lse01.md) | TTS |

## Contributing a device

When adding support for a Dragino device, follow the
[device-support skill](.agents/skills/dragino-device-support/SKILL.md). Before
submitting a pull request, test the implementation with the actual device and
include the model, firmware version, and observed results. Synthetic payloads
and automated tests do not replace real-device verification.

Every model also exposes `rssi` and `snr` from the strongest gateway reception of
the latest uplink, when the connection reports gateway metadata.

Raw payloads are decoded locally; a server-side payload formatter is not required.
Devices are matched by their catalog identity (ChirpStack vendor 676 or TTS brand
`dragino`), so custom profiles are not discovered automatically.

## Command-line reader

The `dragino-lorawan` command lists devices or prints readings as they arrive.
Install [uv](https://docs.astral.sh/uv/getting-started/installation/) to run it with
`uvx`, or use `pip install "dragino-lorawan[chirpstack]"` for ChirpStack and
`pip install "dragino-lorawan[tts]"` for The Things Stack.

### ChirpStack

Use a ChirpStack v4 gRPC endpoint, an API key, and the tenant UUID.

```sh
export CHIRPSTACK_API_KEY="your-api-key"
uvx --from "dragino-lorawan[chirpstack]" dragino-lorawan \
  --backend chirpstack \
  --server https://chirpstack.example.com:8080 \
  --tenant YOUR_TENANT_UUID \
  --application YOUR_APPLICATION_UUID
```

### The Things Stack

Use the Application Server gRPC endpoint and an application API key with device
read and application traffic read rights.

```sh
export TTS_API_KEY="your-api-key"
uvx --from "dragino-lorawan[tts]" dragino-lorawan \
  --backend tts \
  --server https://eu1.cloud.thethings.network:8884 \
  --identity-server https://eu1.cloud.thethings.network:8884 \
  --application YOUR_APPLICATION_ID
```

Add `--list` to print the current devices and exit, or `--json` for newline-delimited
JSON output. Run `dragino-lorawan --help` for all options.
`python -m dragino_lorawan` also works.

## Python

```python
from lorawan_connection.backend.chirpstack import ChirpStackConnection
from dragino_lorawan import LT22222L, DraginoDevices


async def switch_relay(
    endpoint: str, api_key: str, tenant: str, application: str
) -> None:
    connection = ChirpStackConnection(
        endpoint,
        api_key,
        tenant_id=tenant,
        application_ids=[application],
        network_id=endpoint,
    )
    devices = DraginoDevices(connection)
    try:
        await connection.async_connect()
        await devices.async_setup()
        for device in devices.devices.values():
            print(device.descriptor.name, device.model_name)
            if isinstance(device, LT22222L):
                await device.async_set_relay(1, True)
    finally:
        devices.close()
        await connection.close()
```

The collection also accepts a `TTSConnection`. Subscribe with
`devices.subscribe_device_added(listener)` and `device.add_update_listener(listener)`
to receive live readings. Values remain `None` until the device reports them.

### Reading values

Model properties such as `LHT65.temperature`, `LDS02.active`, and
`LT22222L.relays` remain available. All models also expose the latest decoded
`values` and device `metadata` (such as `firmware_version`) as dictionaries, and
`device.value(name)` reads a single value.

Every model has a `decode(f_port, data)` class method that decodes a raw payload
without a connection and returns a `DecodedPayload`:

```python
from dragino_lorawan import LHT65

payload = LHT65.decode(2, bytes.fromhex("cbf60b0d0376010add7fff"))
print(payload.values["temperature"], payload.values["external_temperature"])
# 28.29 27.81
```

Direct decoding raises `ValueError` for malformed frames. Depending on the model,
configuration, datalog, and other non-measurement frames may decode to an empty
payload. CPL03-LB configuration is decoded; its historical reports are not
supported. See [CPL03-LB protocol](docs/devices/cpl03-lb.md). Live models discard
malformed payloads atomically. Partial updates retain other readings, and older
uplinks cannot replace newer values. Absent or disconnected readings are `None`.

Downlink commands require an API key with downlink write permission. LT22222-L
relay and digital-output commands wait for acknowledgement; its other commands
are queued without waiting. LDS02, LWL02, LHT65N, and CPL03-LB commands are
queued for the device's next receive window.

## License

Apache-2.0. See [NOTICE](NOTICE) for attribution.
