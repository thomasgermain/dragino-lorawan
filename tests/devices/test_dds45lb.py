"""DDS45-LB decoding, device state, discovery, and downlink commands."""

import asyncio
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, Mock

from lorawan_connection import DeviceDescriptor, UplinkEvent
from lorawan_connection.mock import MockConnection
import pytest

from dragino_lorawan import DDS45LB, DecodedPayload, DraginoDevices

T0 = datetime(2026, 1, 1, tzinfo=UTC)
# Device captures from a DDS45-LB on firmware 1.1.0 without a DS18B20 probe.
LIVE = bytes.fromhex("0cfc051e000ccc01")
STATUS = bytes.fromhex("28011001000cfc")


def _descriptor(stack: str) -> DeviceDescriptor:
    brand_id, model_id = DDS45LB.identifiers[stack]
    return DeviceDescriptor(
        network_id="network",
        dev_eui="a84041000000dd45",
        name="Tank",
        application_id="application",
        profile_id="profile",
        stack=stack,
        brand_id=brand_id,
        model_id=model_id,
    )


def _event(
    descriptor: DeviceDescriptor, seconds: int, port: int, data: bytes
) -> UplinkEvent:
    return UplinkEvent(
        descriptor=descriptor,
        received_at=T0 + timedelta(seconds=seconds),
        f_port=port,
        data=data,
    )


def test_dds45lb_live_capture() -> None:
    assert DDS45LB.decode(2, LIVE) == DecodedPayload(
        {
            "battery_voltage": 3.324,
            "distance": 1310,
            "interrupt": False,
            "temperature": 327.6,
            "sensor_detected": True,
        }
    )


def test_dds45lb_status_capture() -> None:
    assert DDS45LB.decode(5, STATUS) == DecodedPayload(
        {
            "sensor_model": 0x28,
            "frequency_band": 1,
            "sub_band": 0,
            "battery_voltage": 3.324,
        },
        {"firmware_version": "1.1.0"},
    )


def test_dds45lb_manual_vectors() -> None:
    """Interrupt uplink, negative probe temperature and missing sensor."""
    values = DDS45LB.decode(2, bytes.fromhex("4b450b0501ff3f00")).values
    assert values == {
        "battery_voltage": 2.885,
        "distance": 2821,
        "interrupt": True,
        "temperature": -19.3,
        "sensor_detected": False,
    }


@pytest.mark.parametrize(
    ("raw", "distance"), [(0, None), (30, 30), (4500, 4500), (0xFFFF, 0xFFFF)]
)
def test_dds45lb_distance(raw: int, distance: int | None) -> None:
    payload = b"\x0c\xfc" + raw.to_bytes(2, "big") + b"\x00\x00\x00\x01"
    assert DDS45LB.decode(2, payload).values["distance"] == distance


def test_dds45lb_status_without_sub_band() -> None:
    values = DDS45LB.decode(5, bytes.fromhex("28011002ff0b45")).values
    assert values["frequency_band"] == 2
    assert values["sub_band"] is None
    assert values["battery_voltage"] == 2.885


@pytest.mark.parametrize("port", [1, 3, 4, 6])
def test_dds45lb_other_ports(port: int) -> None:
    """Datalog replies and unknown ports carry no live readings."""
    assert DDS45LB.decode(port, bytes(11)) == DecodedPayload()


@pytest.mark.parametrize(
    ("port", "payload"),
    [
        (2, ""),
        (2, "0cfc051e00"),
        (2, "0cfc051e000ccc"),
        (2, "0cfc051e000ccc0100"),
        (2, "0cfc051e020ccc01"),
        (2, "0cfc051e000ccc02"),
        (5, "2801100100"),
        (5, "28011001000cfc00"),
        (5, "20011001000cfc"),
        (5, "28011000000cfc"),
        (5, "2801100f000cfc"),
    ],
)
def test_dds45lb_rejects_malformed_frames(port: int, payload: str) -> None:
    with pytest.raises(ValueError):
        DDS45LB.decode(port, bytes.fromhex(payload))


def test_dds45lb_state_freshness_and_isolation() -> None:
    descriptor = _descriptor("chirpstack")
    device = DDS45LB(descriptor)
    other = DDS45LB(descriptor)
    notified = Mock()
    device.add_update_listener(notified)
    device.handle_event(_event(descriptor, 2, 2, LIVE))
    assert device.distance == 1310
    assert device.sensor_detected is True
    assert device.temperature == 327.6
    assert device.interrupt is False
    assert device.interrupt_at is None
    assert other.distance is None
    assert notified.call_count == 1
    # An older status report updates metadata but not the newer battery reading.
    device.handle_event(_event(descriptor, 1, 5, bytes.fromhex("28011001000b45")))
    assert device.firmware_version == "1.1.0"
    assert device.frequency_band == 1
    assert device.sensor_model == 0x28
    assert device.sub_band == 0
    assert device.battery_voltage == 3.324
    assert device.metadata_received_at("firmware_version") == T0 + timedelta(seconds=1)
    # Malformed and history frames are ignored.
    device.handle_event(_event(descriptor, 3, 2, bytes.fromhex("0cfc0000")))
    device.handle_event(_event(descriptor, 4, 3, bytes(11)))
    assert device.distance == 1310
    assert device.value_received_at("distance") == T0 + timedelta(seconds=2)
    device.handle_event(_event(descriptor, 5, 2, bytes.fromhex("0cfc0000010ccc01")))
    assert device.distance is None
    assert device.interrupt_at == T0 + timedelta(seconds=5)
    device.close()
    device.handle_event(_event(descriptor, 6, 2, LIVE))
    assert device.distance is None


@pytest.mark.parametrize("stack", ["chirpstack", "tts"])
async def test_dds45lb_discovery(stack: str) -> None:
    descriptor = _descriptor(stack)
    connection = MockConnection([descriptor], stack_type=stack)
    collection = DraginoDevices(connection)
    await collection.async_setup()
    device = collection.devices[descriptor.dev_eui]
    assert isinstance(device, DDS45LB)
    connection.emit(_event(descriptor, 0, 2, LIVE))
    assert device.distance == 1310
    collection.close()


@pytest.mark.asyncio
async def test_dds45lb_commands() -> None:
    device = DDS45LB(_descriptor("chirpstack"))
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    await device.async_request_device_status()
    await device.async_set_reporting_interval(1)
    await device.async_set_reporting_interval(1200)
    await device.async_set_reporting_interval(0xFFFFFF)
    for mode in range(4):
        await device.async_set_interrupt_mode(mode)
    await device.async_set_time_sync(False)
    await device.async_set_time_sync(True)
    assert [
        call.kwargs["data"] for call in device.async_send_downlink.await_args_list
    ] == [
        bytes.fromhex(value)
        for value in (
            "2601",
            "01000001",
            "010004b0",
            "01ffffff",
            "06000000",
            "06000001",
            "06000002",
            "06000003",
            "2800",
            "2801",
        )
    ]
    assert all(
        call.kwargs["f_port"] == 2 and call.kwargs["wait_for_ack"] is False
        for call in device.async_send_downlink.await_args_list
    )
    assert device.values == {}
    assert device.metadata == {}


@pytest.mark.parametrize(
    ("method", "value"),
    [
        ("async_set_reporting_interval", 0),
        ("async_set_reporting_interval", 0x1000000),
        ("async_set_reporting_interval", True),
        ("async_set_reporting_interval", 60.0),
        ("async_set_reporting_interval", "60"),
        ("async_set_interrupt_mode", -1),
        ("async_set_interrupt_mode", 4),
        ("async_set_interrupt_mode", False),
        ("async_set_interrupt_mode", None),
        ("async_set_time_sync", 1),
        ("async_set_time_sync", None),
    ],
)
@pytest.mark.asyncio
async def test_dds45lb_invalid_arguments(method: str, value: object) -> None:
    device = DDS45LB(_descriptor("chirpstack"))
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    with pytest.raises((TypeError, ValueError)):
        await getattr(device, method)(value)
    device.async_send_downlink.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "error", [RuntimeError("queue failed"), asyncio.CancelledError()]
)
async def test_dds45lb_commands_propagate_failures(error: BaseException) -> None:
    device = DDS45LB(_descriptor("chirpstack"))
    device.async_send_downlink = AsyncMock(side_effect=error)  # type: ignore[method-assign]
    with pytest.raises(type(error)):
        await device.async_request_device_status()
    assert device.values == {}
