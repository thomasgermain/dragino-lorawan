"""Decoder boundaries and behavior the reference codecs do not cover."""

import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, Mock

from lorawan_connection import DeviceDescriptor, DownlinkError, UplinkEvent
import pytest

from dragino_lorawan import LHT65N, DecodedPayload


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        # Without a probe, the four Ext value bytes may be omitted.
        ("cbf60b0d037600", {"temperature": 28.29, "battery_voltage": 3.062}),
        (
            "cbf60b0d0376017fff7fff",
            {"external_temperature": None, "external_sensor_disconnected": True},
        ),
        (
            "cbf60b0d03760b7fff7fff",
            {"external_temperature": None, "external_humidity": None},
        ),
        (
            "cbf60b0d0376040100ffff",
            {"external_input": True, "external_interrupt": False},
        ),
    ],
)
def test_lht65n_readings(payload: str, expected: dict[str, object]) -> None:
    """Decode short frames, absent probes, and interrupt frames without a counter."""
    values = LHT65N.decode(2, bytes.fromhex(payload)).values
    assert values.items() >= expected.items()
    assert "external_count" not in values


@pytest.mark.parametrize(
    ("port", "payload"),
    [
        (2, "cbf60b0d037601"),  # Probe frames carry the Ext value.
        (2, "cbf60b0d0376010add7fff00000000"),  # Only interrupt frames have 15 bytes.
        (2, "cbf60b0d0fff010add7fff"),
        (5, "1a014001ff0c4e"),  # LHT65N-PIR status report.
        (5, "0b014001ff0c"),
    ],
)
def test_lht65n_invalid_payload(port: int, payload: str) -> None:
    """Reject mismatched lengths, invalid humidity, and other models' status."""
    with pytest.raises(ValueError):
        LHT65N.decode(port, bytes.fromhex(payload))


@pytest.mark.parametrize(
    ("port", "payload"),
    [(2, "cbf60b0d03760f01020304"), (3, "0cec0101e8"), (99, "")],
)
def test_lht65n_non_measurements(port: int, payload: str) -> None:
    """Ignore probe identifiers, temperature-list replies, and unknown ports."""
    assert LHT65N.decode(port, bytes.fromhex(payload)) == DecodedPayload()


def test_lht65n_preserves_properties(
    descriptor: DeviceDescriptor,
) -> None:
    device = LHT65N(descriptor)
    device.handle_event(
        UplinkEvent(
            descriptor=descriptor,
            received_at=datetime.now(UTC),
            f_port=2,
            data=bytes.fromhex("cbf60b0d0376010add7fff"),
        )
    )
    assert (device.temperature, device.humidity, device.external_temperature) == (
        28.29,
        88.6,
        27.81,
    )
    assert device.battery_voltage == 3.062


@pytest.mark.parametrize("ext", [9, 10])
def test_timestamp_layout(ext: int) -> None:
    data = bytes.fromhex("ff9c0b0d437600ffffffff")
    data = data[:6] + bytes((ext | 0x30,)) + data[7:]
    values = LHT65N.decode(2, data).values
    assert values["external_temperature"] == -1
    assert values["reported_battery_status"] == 1
    assert values["device_time_seconds"] == 0xFFFFFFFF
    assert values["time_sync_ok"] is True
    assert values["time_sync_requested"] is True
    assert "battery_voltage" not in values


@pytest.mark.parametrize(
    "payload",
    ["cbf60b0d03760402007fff", "cbf60b0d03760400027fff", "cbf60b0d03760b09c40fff"],
)
def test_invalid_live_fields(payload: str) -> None:
    with pytest.raises(ValueError):
        LHT65N.decode(2, bytes.fromhex(payload))


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        (
            "010af9c02904",
            {
                "alarm_mode": 1,
                "alarm_sample_interval_seconds": 10,
                "alarm_low_temperature": -16.0,
                "alarm_high_temperature": 105.0,
            },
        ),
        (
            "020a02",
            {
                "alarm_mode": 2,
                "alarm_sample_interval_seconds": 10,
                "alarm_fluctuation_degrees": 2,
            },
        ),
    ],
)
def test_alarm_configuration(payload: str, expected: dict[str, object]) -> None:
    assert LHT65N.decode(8, bytes.fromhex(payload)).values.items() >= expected.items()


@pytest.mark.parametrize("payload", ["", "01", "010af9c0290400", "020a", "020a0200"])
def test_bad_alarm_configuration(payload: str) -> None:
    with pytest.raises(ValueError):
        LHT65N.decode(8, bytes.fromhex(payload))


def test_device_status_details() -> None:
    result = LHT65N.decode(5, bytes.fromhex("0b014001ff0c4e"))
    assert result.values["sensor_model"] == 11
    assert result.values["frequency_band"] == 1
    assert result.values["sub_band"] is None


def test_live_mode_freshness_and_partial_counts(descriptor: DeviceDescriptor) -> None:
    device = LHT65N(descriptor)
    now = datetime.now(UTC)
    event = UplinkEvent(
        descriptor=descriptor,
        received_at=now,
        f_port=2,
        data=bytes.fromhex("cbf60b0d037604010000001200003c"),
    )
    device.handle_event(event)
    assert device.external_count == 18
    device.handle_event(
        replace(
            event,
            received_at=now + timedelta(seconds=1),
            data=bytes.fromhex("cbf60b0d03760400017fff"),
        )
    )
    assert device.external_count == 18
    device.handle_event(
        replace(
            event,
            received_at=now + timedelta(seconds=2),
            data=bytes.fromhex("cbf60b0d03760b09c4023a"),
        )
    )
    assert device.external_count is None
    assert device.external_input is None
    assert device.external_temperature == 25
    device.handle_event(replace(event, received_at=now + timedelta(seconds=1)))
    assert device.external_count is None
    assert device.external_sensor_type == 11
    device.handle_event(
        replace(
            event,
            received_at=now + timedelta(seconds=2),
            data=bytes.fromhex("cbf60b0d0376060bb87fff"),
        )
    )
    assert device.external_temperature is None
    assert device.external_humidity is None
    assert device.external_voltage == 3


@pytest.mark.asyncio
async def test_commands_and_no_fabricated_readback(
    descriptor: DeviceDescriptor,
) -> None:
    device = LHT65N(descriptor)
    device.metadata["firmware_version"] = "1.5.6"
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    await device.async_request_device_status()
    await device.async_request_alarm_configuration()
    await device.async_set_reporting_interval(60)
    await device.async_set_time_sync(True)
    await device.async_set_external_sensor_mode(6, 500)
    assert device.external_sensor_type is None
    assert [call.kwargs for call in device.async_send_downlink.await_args_list] == [
        {"data": bytes.fromhex(hex_data), "f_port": 2, "wait_for_ack": False}
        for hex_data in ("2601", "a5ff", "0100003c", "2801", "a20601f4")
    ]


@pytest.mark.parametrize("value", [True, 0, -1, 0x1000000, 1.0, "1"])
@pytest.mark.asyncio
async def test_reporting_interval_validation(
    descriptor: DeviceDescriptor, value: object
) -> None:
    device = LHT65N(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    with pytest.raises((ValueError, TypeError)):
        await device.async_set_reporting_interval(value)  # type: ignore[arg-type]
    device.async_send_downlink.assert_not_awaited()


@pytest.mark.parametrize(
    ("mode", "parameter"), [(True, None), (6, None), (4, 0), (8, 2), (1, 1), (12, None)]
)
@pytest.mark.asyncio
async def test_external_mode_validation(
    descriptor: DeviceDescriptor, mode: object, parameter: object
) -> None:
    device = LHT65N(descriptor)
    device.metadata["firmware_version"] = "1.5.6"
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    with pytest.raises((ValueError, TypeError)):
        await device.async_set_external_sensor_mode(mode, parameter)  # type: ignore[arg-type]
    device.async_send_downlink.assert_not_awaited()


@pytest.mark.asyncio
async def test_mode_guard(descriptor: DeviceDescriptor) -> None:
    device = LHT65N(descriptor)
    device.metadata["firmware_version"] = "1.5.6"
    started = asyncio.Event()
    finish = asyncio.Event()

    async def send(**kwargs: object) -> None:
        started.set()
        await finish.wait()

    device.async_send_downlink = AsyncMock(side_effect=send)  # type: ignore[method-assign]
    event = UplinkEvent(
        descriptor=descriptor,
        received_at=datetime.now(UTC),
        f_port=2,
        data=bytes.fromhex("cbf60b0d03760801020304"),
    )
    task = asyncio.create_task(device.async_set_external_sensor_mode(8, 0))
    await started.wait()
    device.handle_event(event)
    with pytest.raises(RuntimeError, match="pending"):
        await device.async_set_count(7)
    finish.set()
    await task
    with pytest.raises(RuntimeError, match="pending"):
        await device.async_set_external_sensor_mode(1)
    device.handle_event(
        replace(
            event,
            received_at=datetime.now(UTC),
            f_port=5,
            data=bytes.fromhex("0b015601ff0c4e"),
        )
    )
    with pytest.raises(RuntimeError, match="pending"):
        await device.async_set_count(7)
    device.handle_event(
        replace(event, received_at=datetime.now(UTC) + timedelta(seconds=1))
    )
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    await device.async_set_count(0xFFFFFFFF)
    device.async_send_downlink.assert_awaited_once_with(
        data=bytes.fromhex("a20802ffffffff"), f_port=2, wait_for_ack=False
    )


@pytest.mark.asyncio
async def test_mode_guard_retains_uncertain_failure(
    descriptor: DeviceDescriptor,
) -> None:
    device = LHT65N(descriptor)
    device.async_send_downlink = AsyncMock(side_effect=asyncio.CancelledError())  # type: ignore[method-assign]
    with pytest.raises(asyncio.CancelledError):
        await device.async_set_external_sensor_mode(1)
    with pytest.raises(RuntimeError, match="pending"):
        await device.async_set_external_sensor_mode(1)
    other = LHT65N(descriptor)
    with pytest.raises(DownlinkError):
        await other.async_set_external_sensor_mode(1)
    with pytest.raises(DownlinkError):
        await other.async_set_external_sensor_mode(1)


@pytest.mark.parametrize(
    ("payload", "field", "expected"),
    [
        ("cbf6010203040f01020304", None, None),
        ("cbf6010203041005060708", "sht31_sensor_id", "01020304"),
        ("cbf6010203042005060708", "tmp117_sensor_id", "010203040708"),
        ("cbf6010203041505060708", "ds18b20_sensor_id", "0102030405060708"),
    ],
)
def test_identifier_frames(
    payload: str, field: str | None, expected: str | None
) -> None:
    result = LHT65N.decode(2, bytes.fromhex(payload))
    assert result.values == {}
    if field is None:
        assert result.metadata == {}
    else:
        assert result.metadata[field] == expected


@pytest.mark.parametrize(
    ("mode", "parameter", "payload"),
    [
        (1, None, "a201"),
        (2, None, "a202"),
        (4, 3, "a20403"),
        (6, 65535, "a206ffff"),
        (8, 1, "a2080101"),
        (9, None, "a209"),
    ],
)
@pytest.mark.asyncio
async def test_external_mode_vectors(
    descriptor: DeviceDescriptor, mode: int, parameter: int | None, payload: str
) -> None:
    device = LHT65N(descriptor)
    device.metadata["firmware_version"] = "1.5.6"
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    await device.async_set_external_sensor_mode(mode, parameter)
    device.async_send_downlink.assert_awaited_once_with(
        data=bytes.fromhex(payload), f_port=2, wait_for_ack=False
    )


@pytest.mark.asyncio
async def test_mode_firmware_and_id_commands(descriptor: DeviceDescriptor) -> None:
    device = LHT65N(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    assert device.supports_external_modes is None
    with pytest.raises(RuntimeError, match="firmware"):
        await device.async_set_external_sensor_mode(2)
    device.metadata["firmware_version"] = "1.2.9"
    assert device.supports_external_modes is False
    with pytest.raises(RuntimeError, match="firmware"):
        await device.async_set_external_sensor_mode(8, 0)
    device.metadata["firmware_version"] = "1.5.6"
    event = UplinkEvent(
        descriptor=descriptor,
        received_at=datetime.now(UTC),
        f_port=2,
        data=bytes.fromhex("cbf60b0d0376010add7fff"),
    )
    device.handle_event(event)
    await device.async_set_probe_id_reporting(True)
    with pytest.raises(RuntimeError, match="applicable"):
        await device.async_set_sht31_id_reporting(True)
    device.handle_event(
        replace(
            event,
            received_at=event.received_at + timedelta(seconds=1),
            data=bytes.fromhex("cbf60b0d03760b09c4023a"),
        )
    )
    await device.async_set_sht31_id_reporting(False)
    device.handle_event(
        replace(
            event,
            received_at=event.received_at + timedelta(seconds=2),
            data=bytes.fromhex("cbf60b0d0376020add7fff"),
        )
    )
    await device.async_set_tmp117_id_reporting(True)
    assert [
        call.kwargs["data"] for call in device.async_send_downlink.await_args_list
    ] == [bytes.fromhex(x) for x in ("a801", "a90100", "a90201")]


@pytest.mark.asyncio
async def test_confirmation_settings_are_explicit(descriptor: DeviceDescriptor) -> None:
    device = LHT65N(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    await device.async_set_confirmed_uplinks(True, 7, False)
    device.async_send_downlink.assert_awaited_once_with(
        data=bytes.fromhex("05010700"), f_port=2, wait_for_ack=False
    )
    with pytest.raises(TypeError):
        await device.async_set_confirmed_uplinks(1, 0, False)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        await device.async_set_confirmed_uplinks(True, 8, False)
    with pytest.raises(TypeError):
        await device.async_set_confirmed_uplinks(True, True, False)


def test_config_and_live_freshness(descriptor: DeviceDescriptor) -> None:
    device = LHT65N(descriptor)
    now = datetime.now(UTC)
    event = UplinkEvent(
        descriptor=descriptor,
        received_at=now,
        f_port=8,
        data=bytes.fromhex("010af9c02904"),
    )
    device.handle_event(event)
    device.handle_event(
        replace(
            event,
            received_at=now - timedelta(seconds=1),
            f_port=2,
            data=bytes.fromhex("cbf60b0d03760801020304"),
        )
    )
    assert device.external_sensor_type == 8
    assert device.alarm_low_temperature == -16
    device.handle_event(
        replace(event, received_at=now, f_port=8, data=bytes.fromhex("020a02"))
    )
    assert device.alarm_mode == 2
    assert device.alarm_low_temperature is None
    assert device.alarm_fluctuation_degrees == 2
    device.handle_event(replace(event, received_at=now - timedelta(seconds=1)))
    assert device.alarm_mode == 2


@pytest.mark.asyncio
async def test_guard_rejects_non_authoritative_frames(
    descriptor: DeviceDescriptor,
) -> None:
    device = LHT65N(descriptor)
    device.metadata["firmware_version"] = "1.5.6"
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    before = datetime.now(UTC) - timedelta(seconds=5)
    event = UplinkEvent(
        descriptor=descriptor,
        received_at=before,
        f_port=2,
        data=bytes.fromhex("cbf60b0d0376010add7fff"),
    )
    device.handle_event(event)
    await device.async_set_external_sensor_mode(8, 0)
    future = datetime.now(UTC) + timedelta(seconds=1)
    matching = bytes.fromhex("cbf60b0d03760801020304")
    for candidate in (
        replace(event, data=matching),
        replace(event, received_at=future),
        replace(event, received_at=future, data=matching[:8]),
        replace(event, received_at=future, data=matching[:6] + b"\x48" + matching[7:]),
        replace(event, received_at=future, f_port=8, data=bytes.fromhex("020a02")),
        replace(
            event,
            received_at=future,
            f_port=2,
            data=bytes.fromhex("cbf6010203041005060708"),
        ),
    ):
        device.handle_event(candidate)
        with pytest.raises(RuntimeError, match="pending"):
            await device.async_set_count(1)
    device.handle_event(replace(event, received_at=future, data=matching))
    await device.async_set_count(1)


@pytest.mark.asyncio
async def test_uncertain_remote_failure_keeps_guard(
    descriptor: DeviceDescriptor,
) -> None:
    device = LHT65N(descriptor)
    device._send_downlink = AsyncMock()  # type: ignore[assignment]
    device.async_send_downlink = AsyncMock(side_effect=DownlinkError("Queue failed"))  # type: ignore[method-assign]
    with pytest.raises(DownlinkError):
        await device.async_set_external_sensor_mode(1)
    with pytest.raises(RuntimeError, match="pending"):
        await device.async_set_external_sensor_mode(1)


@pytest.mark.parametrize("value", [-1, 0x100000000, True, 1.0, "1"])
@pytest.mark.asyncio
async def test_counter_validation(descriptor: DeviceDescriptor, value: object) -> None:
    device = LHT65N(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    with pytest.raises((TypeError, ValueError)):
        await device.async_set_count(value)  # type: ignore[arg-type]
    device.async_send_downlink.assert_not_awaited()


@pytest.mark.parametrize("payload", ["cbf60102030410", "cbf6010203042005"])
def test_identifier_length_validation(payload: str) -> None:
    with pytest.raises(ValueError):
        LHT65N.decode(2, bytes.fromhex(payload))


_MODE_FRAMES = {
    1: "cbf60b0d0376010add7fff",
    2: "cbf60b0d0376020add7fff",
    4: "cbf60b0d03760401007fff",
    6: "cbf60b0d0376060bb87fff",
    8: "cbf60b0d03760801020304",
    9: "ff9c0b0d43760900000000",
}
_MODE_PARAMETERS = {1: None, 2: None, 4: 1, 6: 500, 8: 0, 9: None}


@pytest.mark.parametrize(
    ("source", "target"),
    [
        (source, target)
        for source in _MODE_FRAMES
        for target in _MODE_FRAMES
        if source != target
    ],
)
@pytest.mark.asyncio
async def test_directed_mode_transitions(
    descriptor: DeviceDescriptor, source: int, target: int
) -> None:
    device = LHT65N(descriptor)
    device.metadata["firmware_version"] = "1.5.6"
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    listener = Mock()
    device.add_update_listener(listener)
    now = datetime.now(UTC)
    event = UplinkEvent(
        descriptor=descriptor,
        received_at=now,
        f_port=2,
        data=bytes.fromhex(_MODE_FRAMES[source]),
    )
    device.handle_event(event)
    await device.async_set_external_sensor_mode(target, _MODE_PARAMETERS[target])
    assert device.external_sensor_type == source
    device.handle_event(
        replace(
            event,
            received_at=datetime.now(UTC) + timedelta(seconds=1),
            data=bytes.fromhex(_MODE_FRAMES[target]),
        )
    )
    assert device.external_sensor_type == target
    assert listener.call_count == 2
    if target not in (1, 2, 9):
        assert device.external_temperature is None
    if target != 4:
        assert device.external_input is None
    if target != 8:
        assert device.external_count is None
    await device.async_set_external_sensor_mode(source, _MODE_PARAMETERS[source])
    device.close()
