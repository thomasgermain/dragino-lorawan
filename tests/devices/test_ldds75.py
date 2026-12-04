"""LDDS75 decoding, device state, and downlink commands."""

import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, Mock

from lorawan_connection import DeviceDescriptor, UplinkEvent
import pytest

from dragino_lorawan import LDDS75, DecodedPayload

T0 = datetime(2026, 1, 1, tzinfo=UTC)


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        ("0cf20015000000", None),  # Neither length.
        ("0cf2001500", 21),
        ("0cf2001501", 21),
        ("0cf2ffff00", 65535),
    ],
)
def test_ldds75_distance(payload: str, expected: int | None) -> None:
    """Report every distance above the invalid-reading marker."""
    if expected is None:
        with pytest.raises(ValueError):
            LDDS75.decode(2, bytes.fromhex(payload))
        return
    values = LDDS75.decode(2, bytes.fromhex(payload)).values
    assert values["distance"] == expected
    assert "temperature" not in values
    assert "sensor_detected" not in values


@pytest.mark.parametrize("port", [1, 3, 5])
def test_ldds75_other_ports(port: int) -> None:
    """Ignore configuration replies and unknown ports."""
    assert LDDS75.decode(port, bytes(8)) == DecodedPayload()


def test_ldds75_four_byte_legacy_report() -> None:
    """The manual also describes older reports with only battery and distance."""
    values = LDDS75.decode(2, bytes.fromhex("0b450b05")).values
    assert values == {"battery_voltage": 2.885, "distance": 2821}


@pytest.mark.parametrize(
    "payload",
    ["0b4501", "0b4501180000", "0b45011802000001", "0b45011800000002"],
)
def test_ldds75_rejects_malformed_frames(payload: str) -> None:
    with pytest.raises(ValueError):
        LDDS75.decode(2, bytes.fromhex(payload))


def test_ldds75_extended_report_and_capability(descriptor: DeviceDescriptor) -> None:
    device = LDDS75(descriptor)
    assert device.supports_extended_payload is None
    device.metadata["firmware_version"] = "1.1.3"
    assert device.supports_extended_payload is False
    device.metadata["firmware_version"] = "1.1.4"
    assert device.supports_extended_payload is True
    values = LDDS75.decode(2, bytes.fromhex("4cf20aef01ff3f00")).values
    assert values == {
        "battery_voltage": 3.314,
        "distance": 2799,
        "interrupt": True,
        "temperature": -19.3,
        "sensor_detected": False,
    }


@pytest.mark.parametrize(
    ("raw", "distance"),
    [(0, None), (1, None), (20, None), (21, 21), (0xFFFF, 0xFFFF)],
)
def test_ldds75_distance_sentinels(raw: int, distance: int | None) -> None:
    payload = b"\x00\x00" + raw.to_bytes(2, "big") + b"\x00"
    assert LDDS75.decode(2, payload).values["distance"] == distance


def test_ldds75_instance_isolation_and_lifecycle(descriptor: DeviceDescriptor) -> None:
    device = LDDS75(descriptor)
    other = LDDS75(descriptor)
    notified = Mock()
    unsubscribe = device.add_update_listener(notified)
    event = UplinkEvent(
        descriptor=descriptor,
        received_at=T0,
        f_port=2,
        data=bytes.fromhex("0cf20aef0100e501"),
    )
    device.metadata["firmware_version"] = "1.1.3"
    device.handle_event(event)
    assert device.temperature == 22.9
    assert other.temperature is None
    assert notified.call_count == 1
    unsubscribe()
    device.handle_event(replace(event, received_at=T0 + timedelta(seconds=1)))
    assert notified.call_count == 1
    device.close()
    device.handle_event(
        replace(
            event, received_at=T0 + timedelta(seconds=2), data=bytes.fromhex("0b45012c")
        )
    )
    assert device.distance == 2799


def test_ldds75_partial_freshness_and_malformed_isolation(
    descriptor: DeviceDescriptor,
) -> None:
    device = LDDS75(descriptor)
    event = UplinkEvent(
        descriptor=descriptor,
        received_at=T0,
        f_port=2,
        data=bytes.fromhex("0cf20aef0100e501"),
    )
    device.handle_event(event)
    device.handle_event(
        replace(
            event, received_at=T0 + timedelta(seconds=2), data=bytes.fromhex("0b450b05")
        )
    )
    assert device.distance == 2821
    assert device.temperature == 22.9
    assert device.interrupt is True
    assert device.value_received_at("distance") == T0 + timedelta(seconds=2)
    assert device.value_received_at("temperature") == T0
    device.handle_event(
        replace(
            event,
            received_at=T0 + timedelta(seconds=1),
            data=bytes.fromhex("0cf2011800006401"),
        )
    )
    assert device.distance == 2821
    assert device.temperature == 10.0
    device.handle_event(
        replace(
            event,
            received_at=T0 + timedelta(seconds=3),
            data=bytes.fromhex("0b45011802000001"),
        )
    )
    assert device.distance == 2821
    assert device.temperature == 10.0
    device.handle_event(replace(event, f_port=3, received_at=T0 + timedelta(seconds=4)))
    assert device.distance == 2821
    device.handle_event(
        replace(
            event, received_at=T0 + timedelta(seconds=2), data=bytes.fromhex("0b45012c")
        )
    )
    assert device.distance == 300


@pytest.mark.asyncio
async def test_ldds75_interval_command(descriptor: DeviceDescriptor) -> None:
    device = LDDS75(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    await device.async_set_reporting_interval(1)
    await device.async_set_reporting_interval(60)
    await device.async_set_reporting_interval(0xFFFFFF)
    assert [call.kwargs for call in device.async_send_downlink.await_args_list] == [
        {"data": bytes.fromhex("01000001"), "f_port": 2, "wait_for_ack": False},
        {"data": bytes.fromhex("0100003c"), "f_port": 2, "wait_for_ack": False},
        {"data": bytes.fromhex("01ffffff"), "f_port": 2, "wait_for_ack": False},
    ]
    assert device.values == {}
    assert device.metadata == {}


@pytest.mark.parametrize("seconds", [0, -1, 0x1000000, True, 1.0, "30", None])
@pytest.mark.asyncio
async def test_ldds75_invalid_interval(
    descriptor: DeviceDescriptor, seconds: object
) -> None:
    device = LDDS75(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    with pytest.raises((TypeError, ValueError)):
        await device.async_set_reporting_interval(seconds)  # type: ignore[arg-type]
    device.async_send_downlink.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "error", [RuntimeError("queue failed"), asyncio.CancelledError()]
)
async def test_ldds75_interval_propagates_failures(
    descriptor: DeviceDescriptor, error: BaseException
) -> None:
    device = LDDS75(descriptor)
    device.async_send_downlink = AsyncMock(side_effect=error)  # type: ignore[method-assign]
    with pytest.raises(type(error)):
        await device.async_set_reporting_interval(60)
    assert device.values == {}
