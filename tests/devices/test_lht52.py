"""LHT52 decoding, state freshness, and downlink command tests."""

import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, Mock

from lorawan_connection import DeviceDescriptor, Downlink, DownlinkError, UplinkEvent
import pytest

from dragino_lorawan import LHT52, DecodedPayload

T0 = datetime(2026, 1, 1, tzinfo=UTC)


def _seconds(seconds: int) -> datetime:
    return T0 + timedelta(seconds=seconds)


@pytest.mark.parametrize(
    ("port", "payload"),
    [
        (2, "08cd0fff7fff0161cd4edd"),  # Humidity above 100 %.
        (2, "08cdff9c7fff0161cd4edd"),  # Negative humidity.
        (5, "0b0100010b0b3a"),  # LHT65N status report.
        (5, "090100010b0b"),
    ],
)
def test_lht52_invalid_payload(port: int, payload: str) -> None:
    """Reject invalid humidity, other models' status, and truncated status."""
    with pytest.raises(ValueError):
        LHT52.decode(port, bytes.fromhex(payload))


def test_lht52_probe_flag() -> None:
    """Report whether the external probe is connected."""
    connected = LHT52.decode(2, bytes.fromhex("08cd022008fc0161cd4edd")).values
    missing = LHT52.decode(2, bytes.fromhex("08cd02207fff0161cd4edd")).values
    assert connected["external_sensor_disconnected"] is False
    assert missing["external_sensor_disconnected"] is True
    assert missing["external_temperature"] is None


def test_lht52_live_values_and_unset_time() -> None:
    payload = LHT52.decode(2, bytes.fromhex("ff9c03e8ff380100000000"))
    assert payload.values == {
        "temperature": -1.0,
        "humidity": 100.0,
        "external_temperature": -2.0,
        "external_sensor_disconnected": False,
        "external_sensor_type": 1,
        "external_sensor_raw": 0xFF38,
        "device_time_seconds": 0,
    }
    assert payload.metadata == {}

    latest = LHT52.decode(2, bytes.fromhex("000000007fff01ffffffff"))
    assert latest.values["temperature"] == 0
    assert latest.values["humidity"] == 0
    assert latest.values["external_sensor_disconnected"] is True
    assert latest.values["external_temperature"] is None
    assert latest.values["device_time_seconds"] == 0xFFFFFFFF


@pytest.mark.parametrize("sensor_type", [0, 2, 0x80, 0xFF])
@pytest.mark.parametrize("raw", [100, 0x7FFF])
def test_lht52_unknown_probe_type_preserves_raw_data(
    sensor_type: int, raw: int
) -> None:
    data = bytes.fromhex("08cd0220") + raw.to_bytes(2, "big")
    data += bytes((sensor_type,)) + bytes(4)
    values = LHT52.decode(2, data).values
    assert values["external_sensor_type"] == sensor_type
    assert values["external_sensor_raw"] == raw
    assert values["external_temperature"] is None
    assert values["external_sensor_disconnected"] is None


def test_lht52_status_and_probe_id_reports() -> None:
    status = LHT52.decode(5, bytes.fromhex("090112010b0b3a"))
    assert status.values == {
        "sensor_model": 9,
        "frequency_band": 1,
        "sub_band": 11,
        "battery_voltage": 2.874,
    }
    assert status.metadata == {"firmware_version": "1.1.2"}

    probe = LHT52.decode(4, bytes.fromhex("288663b20000009f"))
    assert probe.values == {}
    assert probe.metadata == {"external_sensor_id": "288663b20000009f"}


@pytest.mark.parametrize(
    ("port", "length"),
    [(4, length) for length in (*range(8), 9)]
    + [(5, length) for length in (*range(7), 8)],
)
def test_lht52_rejects_malformed_diagnostics(port: int, length: int) -> None:
    with pytest.raises(ValueError):
        LHT52.decode(port, bytes(length))


@pytest.mark.parametrize("length", [0, 1, 4, 10, 12])
def test_lht52_legacy_non_reading_on_port_two(length: int) -> None:
    """Unclassified reset/poll replies retain their legacy empty result."""
    assert LHT52.decode(2, bytes(length)) == DecodedPayload()


@pytest.mark.parametrize("port", [3, 6, 99])
def test_lht52_unsupported_ports_are_empty(port: int) -> None:
    assert LHT52.decode(port, bytes(11)) == DecodedPayload()


def test_lht52_independent_freshness_and_lifecycle(
    descriptor: DeviceDescriptor,
) -> None:
    device = LHT52(descriptor)
    other = LHT52(descriptor)
    notified = Mock()
    device.add_update_listener(notified)
    live = UplinkEvent(
        descriptor=descriptor,
        received_at=T0,
        f_port=2,
        data=bytes.fromhex("08cd022008fc0161cd4edd"),
    )
    status = replace(
        live, received_at=_seconds(3), f_port=5, data=bytes.fromhex("090112010b0b3a")
    )
    probe = replace(
        live, received_at=_seconds(4), f_port=4, data=bytes.fromhex("288663b20000009f")
    )
    device.handle_event(live)
    device.handle_event(status)
    device.handle_event(probe)
    device.handle_event(
        replace(
            live,
            received_at=_seconds(1),
            data=bytes.fromhex("ff9c03e87fff0100000000"),
        )
    )
    assert device.temperature == -1
    assert device.humidity == 100
    assert device.external_sensor_disconnected is True
    assert device.external_temperature is None
    assert device.external_sensor_type == 1
    assert device.external_sensor_raw == 0x7FFF
    assert device.device_time_seconds == 0
    assert device.battery_voltage == 2.874
    assert device.firmware_version == "1.1.2"
    assert device.sensor_model == 9
    assert device.frequency_band == 1
    assert device.sub_band == 11
    assert device.external_sensor_id == "288663b20000009f"
    assert device.value_received_at("temperature") == _seconds(1)
    assert device.metadata_received_at("external_sensor_id") == _seconds(4)
    assert device.metadata_received_at("firmware_version") == _seconds(3)
    assert device.value_received_at("missing") is None
    assert other.temperature is None
    assert other.external_sensor_id is None
    assert notified.call_count == 4

    unknown = replace(
        live, received_at=_seconds(2), data=bytes.fromhex("0000000000640200000001")
    )
    device.handle_event(unknown)
    assert device.external_sensor_type == 2
    assert device.external_sensor_raw == 100
    assert device.external_temperature is None
    assert device.external_sensor_disconnected is None
    device.handle_event(replace(live, received_at=_seconds(2)))
    assert device.external_temperature == 23
    assert device.external_sensor_disconnected is False
    assert device.device_time_seconds == 1640845021
    assert notified.call_count == 6

    for ignored in (
        live,
        replace(status, received_at=T0),
        replace(probe, received_at=T0),
        replace(
            live, received_at=_seconds(8), data=bytes.fromhex("000003e900000100000000")
        ),
        replace(live, received_at=_seconds(8), f_port=3),
        replace(live, received_at=_seconds(8), f_port=99),
    ):
        device.handle_event(ignored)
    assert notified.call_count == 6
    assert device.temperature == 22.53
    assert device.external_sensor_id == "288663b20000009f"
    device.close()
    device.handle_event(replace(live, received_at=_seconds(9)))
    assert notified.call_count == 6
    assert device.value_received_at("temperature") == _seconds(2)


@pytest.mark.asyncio
async def test_lht52_commands_use_documented_port_and_leave_state_unchanged(
    descriptor: DeviceDescriptor,
) -> None:
    device = LHT52(descriptor)
    device.handle_event(
        UplinkEvent(
            descriptor=descriptor,
            received_at=T0,
            f_port=2,
            data=bytes.fromhex("08cd022008fc0161cd4edd"),
        )
    )
    before_values = device.values.copy()
    before_metadata = device.metadata.copy()
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]

    await device.async_request_device_status()
    await device.async_request_external_sensor_id()
    await device.async_set_reporting_interval(300)
    await device.async_set_reporting_interval(1)
    await device.async_set_reporting_interval(0xFFFFFF)
    await device.async_set_confirmed_uplinks(False)
    await device.async_set_confirmed_uplinks(True)

    assert [call.kwargs for call in device.async_send_downlink.await_args_list] == [
        {"data": bytes.fromhex(data), "f_port": 1, "wait_for_ack": False}
        for data in (
            "2301",
            "2302",
            "0100012c",
            "01000001",
            "01ffffff",
            "0500",
            "0501",
        )
    ]
    assert device.values == before_values
    assert device.metadata == before_metadata


@pytest.mark.parametrize(
    ("value", "error"),
    [
        (0, ValueError),
        (-1, ValueError),
        (0x1000000, ValueError),
        (True, TypeError),
        (False, TypeError),
        (1.0, TypeError),
        ("300", TypeError),
        (None, TypeError),
    ],
)
@pytest.mark.asyncio
async def test_lht52_rejects_invalid_reporting_interval(
    descriptor: DeviceDescriptor, value: object, error: type[Exception]
) -> None:
    device = LHT52(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    with pytest.raises(error):
        await device.async_set_reporting_interval(value)  # type: ignore[arg-type]
    device.async_send_downlink.assert_not_awaited()


@pytest.mark.parametrize("enabled", [0, 1, None, "true"])
@pytest.mark.asyncio
async def test_lht52_confirmed_uplinks_requires_bool(
    descriptor: DeviceDescriptor, enabled: object
) -> None:
    device = LHT52(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    with pytest.raises(TypeError):
        await device.async_set_confirmed_uplinks(enabled)  # type: ignore[arg-type]
    device.async_send_downlink.assert_not_awaited()


@pytest.mark.parametrize(
    "error", [DownlinkError("Queue failed"), asyncio.CancelledError()]
)
@pytest.mark.asyncio
async def test_lht52_transport_failures_propagate(
    descriptor: DeviceDescriptor, error: BaseException
) -> None:
    device = LHT52(descriptor)
    device.async_send_downlink = AsyncMock(side_effect=error)  # type: ignore[method-assign]
    with pytest.raises(type(error)):
        await device.async_request_device_status()
    assert device.values == {}
    assert device.metadata == {}


@pytest.mark.asyncio
async def test_lht52_enqueues_an_unconfirmed_downlink(
    descriptor: DeviceDescriptor,
) -> None:
    device = LHT52(descriptor)
    with pytest.raises(DownlinkError, match="No downlink sender"):
        await device.async_request_device_status()

    sender = AsyncMock(return_value="queue-id")
    device._send_downlink = sender
    await device.async_request_device_status()
    sender.assert_awaited_once_with(
        Downlink(descriptor.dev_eui, 1, b"\x23\x01", confirmed=False)
    )
    assert device.values == {}
    assert device.metadata == {}

    device.close()
    with pytest.raises(DownlinkError, match="closed"):
        await device.async_request_device_status()
    sender.assert_awaited_once()
