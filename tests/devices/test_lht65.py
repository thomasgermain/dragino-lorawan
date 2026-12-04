"""Decoder boundaries and behavior the reference codecs do not cover."""

import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

from lorawan_connection import DeviceDescriptor, DownlinkError, UplinkEvent
import pytest

from dragino_lorawan import LHT65, DecodedPayload

_MODE_TAILS = {
    1: "0add7fff",
    4: "01007fff",
    5: "00647fff",
    6: "0bb87fff",
    7: "00067fff",
    8: "00010005",
    9: "6007ec00",
}
_PAST = datetime(2026, 1, 1, tzinfo=UTC)


def _live_frame(
    descriptor: DeviceDescriptor, mode: int, received_at: datetime
) -> UplinkEvent:
    data = (
        "cbf60b0d037600"
        if mode == 0
        else f"0add0b0d0376{mode:02x}{_MODE_TAILS.get(mode, '7fff7fff')}"
    )
    return UplinkEvent(
        descriptor=descriptor,
        received_at=received_at,
        f_port=2,
        data=bytes.fromhex(data),
    )


def _device(descriptor: DeviceDescriptor, observed: int | None = None) -> LHT65:
    device = LHT65(descriptor)
    device._send_downlink = AsyncMock(return_value="1")
    if observed is not None:
        device.handle_event(_live_frame(descriptor, observed, _PAST))
    return device


def _sent(device: LHT65) -> list[bytes]:
    sender = device._send_downlink
    assert isinstance(sender, AsyncMock)
    for call in sender.await_args_list:
        assert call.args[0].f_port == 2
        assert call.args[0].confirmed is False
    return [call.args[0].data for call in sender.await_args_list]


@pytest.mark.parametrize(
    ("payload", "key", "expected"),
    [
        ("cbeaff9c026d01ff387fff", "external_temperature", -2),
        ("cbf60b0d0376817fff7fff", "external_temperature", None),
        ("cbf60b0d03760500647fff", "illuminance", 100),
        ("cbf60b0d0376060bb87fff", "external_voltage", 3),
        ("cbf60b0d0376080000000a", "external_count", 10),
    ],
)
def test_lht65_extensions(payload: str, key: str, expected: float | None) -> None:
    """Decode external probes and disconnected sensors."""
    assert LHT65.decode(2, bytes.fromhex(payload)).values[key] == expected


@pytest.mark.parametrize(
    "payload",
    [
        "cbea0105026d4101aa7fff",  # Datalog reply.
        "cbf60b0d03760f01020304",  # External probe identifier.
    ],
)
def test_lht65_non_measurements(payload: str) -> None:
    """Ignore frames that do not carry a current reading."""
    assert LHT65.decode(2, bytes.fromhex(payload)) == DecodedPayload()


@pytest.mark.parametrize("payload", ["01", "cbf60b0d037601", "cbf60b0d0fff010add7fff"])
def test_lht65_invalid_payload(payload: str) -> None:
    """Reject incomplete frames and invalid humidity."""
    with pytest.raises(ValueError):
        LHT65.decode(2, bytes.fromhex(payload))


def test_lht65_timestamp_layout() -> None:
    """Decode timestamp flags and treat the unavailable probe sentinel explicitly."""
    values = LHT65.decode(2, bytes.fromhex("7fff0b0dc3763900000000")).values
    assert values["external_sensor_mode"] == 9
    assert values["external_temperature"] is None
    assert values["external_sensor_disconnected"] is True
    assert values["device_time_seconds"] == 0
    assert values["time_sync_succeeded"] is True
    assert values["time_sync_requested"] is True
    assert values["reported_battery_status"] == 3
    assert "battery_voltage" not in values


def test_lht65_no_external_probe_short_frame() -> None:
    values = LHT65.decode(2, bytes.fromhex("cbf60b0d037600")).values
    assert values["external_sensor_mode"] == 0
    assert values["temperature"] == 28.29


def test_lht65_timestamp_reserved_bit_is_not_connection_status() -> None:
    values = LHT65.decode(2, bytes.fromhex("0add0b0dc3768900000001")).values
    assert values["external_temperature"] == 27.81
    assert values["external_sensor_disconnected"] is None
    assert values["time_sync_succeeded"] is False
    assert values["time_sync_requested"] is False
    assert values["device_time_seconds"] == 1


@pytest.mark.parametrize(
    "payload", ["cbf60b0d03760000", "cbf60b0d0376000000000000", "cbf60b0d037601"]
)
def test_lht65_invalid_live_lengths(payload: str) -> None:
    with pytest.raises(ValueError):
        LHT65.decode(2, bytes.fromhex(payload))


def test_lht65_mode_changes_clear_incompatible_values(
    descriptor: DeviceDescriptor,
) -> None:
    device = LHT65(descriptor)
    start = datetime(2026, 1, 1, tzinfo=UTC)
    event = UplinkEvent(
        descriptor=descriptor,
        received_at=start,
        f_port=2,
        data=bytes.fromhex("cbf60b0d0376010add7fff"),
    )
    device.handle_event(event)
    assert device.external_temperature == 27.81
    device.handle_event(
        replace(
            event,
            received_at=start + timedelta(seconds=2),
            data=bytes.fromhex("cbf60b0d03760500647fff"),
        )
    )
    assert device.external_sensor_mode == 5
    assert device.illuminance == 100
    assert device.external_temperature is None
    device.handle_event(replace(event, received_at=start + timedelta(seconds=1)))
    assert device.external_sensor_mode == 5
    assert device.illuminance == 100
    assert device.external_temperature is None
    device.handle_event(
        replace(
            event,
            received_at=start + timedelta(seconds=2),
            data=bytes.fromhex("cbf60b0d037600"),
        )
    )
    assert device.external_sensor_mode == 0
    assert device.illuminance is None


@pytest.mark.parametrize(
    ("mode", "tail", "field", "expected"),
    [
        (1, "0add7fff", "external_temperature", 27.81),
        (4, "01007fff", "external_input", True),
        (5, "00647fff", "illuminance", 100),
        (6, "0bb87fff", "external_voltage", 3.0),
        (7, "ffff7fff", "external_count", 65535),
        (8, "ffffffff", "external_count", 4294967295),
        (9, "ffffffff", "device_time_seconds", 4294967295),
    ],
)
def test_lht65_mode_values_and_clearing(
    descriptor: DeviceDescriptor, mode: int, tail: str, field: str, expected: object
) -> None:
    device = LHT65(descriptor)
    event = UplinkEvent(
        descriptor=descriptor,
        received_at=datetime(2026, 1, 1, tzinfo=UTC),
        f_port=2,
        data=bytes.fromhex(f"0add0b0d0376{mode:02x}{tail}"),
    )
    device.handle_event(event)
    assert device.value(field) == expected
    device.handle_event(
        replace(
            event,
            received_at=event.received_at + timedelta(seconds=1),
            data=bytes.fromhex("cbf60b0d037600"),
        )
    )
    assert device.value(field) is None


def test_lht65_history_and_invalid_frames_do_not_change_live_state(
    descriptor: DeviceDescriptor,
) -> None:
    device = LHT65(descriptor)
    event = UplinkEvent(
        descriptor=descriptor,
        received_at=datetime(2026, 1, 1, tzinfo=UTC),
        f_port=2,
        data=bytes.fromhex("cbf60b0d0376010add7fff"),
    )
    device.handle_event(event)
    for data in ("7fff089801464160065f97", "cbf60b0d037601", "cbf60b0d0fff0401010000"):
        device.handle_event(
            replace(
                event,
                received_at=event.received_at + timedelta(seconds=1),
                data=bytes.fromhex(data),
            )
        )
    assert device.external_sensor_mode == 1
    assert device.external_temperature == 27.81


async def test_reporting_interval_command(descriptor: DeviceDescriptor) -> None:
    device = LHT65(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    await device.async_set_reporting_interval(30)
    await device.async_set_reporting_interval(0xFFFFFF)
    assert [call.kwargs for call in device.async_send_downlink.await_args_list] == [
        {"data": bytes.fromhex("0100001e"), "f_port": 2, "wait_for_ack": False},
        {"data": bytes.fromhex("01ffffff"), "f_port": 2, "wait_for_ack": False},
    ]
    assert device.values == {}


@pytest.mark.parametrize("value", [0, -1, 0x1000000, True, 1.0, "30"])
async def test_reporting_interval_rejects_invalid_values(
    descriptor: DeviceDescriptor, value: object
) -> None:
    device = LHT65(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    with pytest.raises((TypeError, ValueError)):
        await device.async_set_reporting_interval(value)  # type: ignore[arg-type]
    device.async_send_downlink.assert_not_awaited()


@pytest.mark.parametrize(
    "error", [RuntimeError("queue failed"), asyncio.CancelledError()]
)
async def test_reporting_interval_propagates_transport_failure(
    descriptor: DeviceDescriptor, error: BaseException
) -> None:
    device = LHT65(descriptor)
    device.async_send_downlink = AsyncMock(side_effect=error)  # type: ignore[method-assign]
    with pytest.raises(type(error)):
        await device.async_set_reporting_interval(60)
    assert not device.values


@pytest.mark.parametrize(
    ("observed", "mode", "parameter", "expected"),
    [
        (None, 1, None, "a201"),
        (0, 1, None, "a201"),
        (4, 4, 1, "a20401"),
        (7, 4, 3, "a20403"),
        (4, 5, None, "a205"),
        (5, 6, 0, "a2060000"),
        (6, 6, 1000, "a20603e8"),
        (9, 6, 0xFFFF, "a206ffff"),
        (8, 8, 0, "a2080100"),
        (9, 8, 1, "a2080101"),
        (8, 9, None, "a209"),
    ],
)
async def test_external_mode_command_bytes(
    descriptor: DeviceDescriptor,
    observed: int | None,
    mode: int,
    parameter: int | None,
    expected: str,
) -> None:
    device = _device(descriptor, observed)
    values = dict(device.values)
    await device.async_set_external_sensor_mode(mode, parameter)
    assert _sent(device) == [bytes.fromhex(expected)]
    assert device.values == values


@pytest.mark.parametrize(
    ("observed", "mode", "parameter"),
    [
        (None, 4, 1),
        (None, 5, None),
        (None, 6, 1000),
        (0, 5, None),
        (1, 4, 1),
        (3, 6, 1000),  # An unknown selector proves nothing about firmware.
        (None, 8, 0),
        (1, 9, None),
        (4, 8, 0),
        (7, 9, None),
    ],
)
async def test_external_mode_requires_observed_firmware_evidence(
    descriptor: DeviceDescriptor, observed: int | None, mode: int, parameter: int | None
) -> None:
    device = _device(descriptor, observed)
    with pytest.raises(RuntimeError):
        await device.async_set_external_sensor_mode(mode, parameter)
    assert _sent(device) == []


def test_firmware_evidence_capabilities(descriptor: DeviceDescriptor) -> None:
    device = LHT65(descriptor)
    assert device.supports_external_modes is None
    assert device.supports_extended_external_modes is None
    device.handle_event(_live_frame(descriptor, 1, _PAST))
    assert device.supports_external_modes is None
    device.handle_event(_live_frame(descriptor, 7, _PAST + timedelta(seconds=1)))
    assert device.supports_external_modes is True
    assert device.supports_extended_external_modes is None
    device.handle_event(_live_frame(descriptor, 9, _PAST + timedelta(seconds=2)))
    assert device.supports_extended_external_modes is True
    device.handle_event(_live_frame(descriptor, 1, _PAST + timedelta(seconds=3)))
    assert device.external_sensor_mode == 1
    assert device.supports_external_modes is True
    assert device.supports_extended_external_modes is True
    assert LHT65(descriptor).supports_external_modes is None


@pytest.mark.parametrize(
    ("mode", "parameter", "error"),
    [
        (0, None, ValueError),
        (2, None, ValueError),
        (3, None, ValueError),
        (7, 0, ValueError),
        (10, None, ValueError),
        (-1, None, ValueError),
        (True, None, TypeError),
        ("1", None, TypeError),
        (1, 0, ValueError),
        (5, 1, ValueError),
        (9, 0, ValueError),
        (4, None, TypeError),
        (4, 0, ValueError),
        (4, 4, ValueError),
        (4, True, TypeError),
        (6, -1, ValueError),
        (6, 0x10000, ValueError),
        (6, 1.0, TypeError),
        (8, 2, ValueError),
        (8, False, TypeError),
    ],
)
async def test_external_mode_rejects_invalid_arguments(
    descriptor: DeviceDescriptor, mode: object, parameter: object, error: type
) -> None:
    device = _device(descriptor, 8)
    with pytest.raises(error):
        await device.async_set_external_sensor_mode(mode, parameter)  # type: ignore[arg-type]
    assert _sent(device) == []
    await device.async_set_external_sensor_mode(1)


@pytest.mark.parametrize(
    ("count", "expected"),
    [(0, "a207020000"), (60, "a20702003c"), (0xFFFF, "a20702ffff")],
)
async def test_set_count_command(
    descriptor: DeviceDescriptor, count: int, expected: str
) -> None:
    device = _device(descriptor, 7)
    await device.async_set_count(count)
    assert _sent(device) == [bytes.fromhex(expected)]
    assert device.external_count == 6


@pytest.mark.parametrize(
    ("observed", "count", "error"),
    [
        (7, -1, ValueError),
        (7, 0x10000, ValueError),
        (7, True, TypeError),
        (7, 1.0, TypeError),
        (None, 1, RuntimeError),
        (4, 1, RuntimeError),
        (8, 1, RuntimeError),  # The four-byte count write has no documented downlink.
    ],
)
async def test_set_count_rejects_invalid_requests(
    descriptor: DeviceDescriptor, observed: int | None, count: object, error: type
) -> None:
    device = _device(descriptor, observed)
    with pytest.raises(error):
        await device.async_set_count(count)  # type: ignore[arg-type]
    assert _sent(device) == []


async def test_mode_guard_lifecycle(descriptor: DeviceDescriptor) -> None:
    device = _device(descriptor, 7)
    other = _device(descriptor, 7)
    release = asyncio.Event()
    started = asyncio.Event()

    async def slow_send(_: object) -> str:
        started.set()
        await release.wait()
        return "1"

    device._send_downlink = AsyncMock(side_effect=slow_send)
    task = asyncio.create_task(device.async_set_external_sensor_mode(4, 2))
    await started.wait()
    with pytest.raises(RuntimeError):
        await device.async_set_count(1)
    with pytest.raises(RuntimeError):
        await device.async_set_external_sensor_mode(1)
    device.handle_event(_live_frame(descriptor, 4, datetime.now(UTC)))
    assert device.external_sensor_mode == 4
    release.set()
    await task
    with pytest.raises(RuntimeError):
        await device.async_set_external_sensor_mode(1)

    await other.async_set_count(5)  # Pending state is per device.
    assert _sent(other) == [bytes.fromhex("a207020005")]

    now = datetime.now(UTC)
    stale = _live_frame(descriptor, 4, _PAST + timedelta(seconds=1))
    old_mode = _live_frame(descriptor, 7, now + timedelta(seconds=1))
    history = replace(
        old_mode,
        received_at=now + timedelta(seconds=2),
        data=bytes.fromhex("0add0b0d0376440100" + "7fff"),
    )
    probe_id = replace(
        old_mode,
        received_at=now + timedelta(seconds=2),
        data=bytes.fromhex("cbf60b0d03760f01020304"),
    )
    malformed = replace(old_mode, data=bytes.fromhex("0add0b0d037604"))
    for event in (stale, old_mode, history, probe_id, malformed):
        device.handle_event(event)
        with pytest.raises(RuntimeError, match="pending"):
            await device.async_set_external_sensor_mode(1)
    assert device.external_sensor_mode == 7

    observed: list[bool] = []
    device.add_update_listener(
        lambda: observed.append(device._pending_external_mode is None)
    )
    device.handle_event(_live_frame(descriptor, 4, now + timedelta(seconds=3)))
    assert observed == [True]
    assert device.external_sensor_mode == 4
    await device.async_set_external_sensor_mode(1)


async def test_mode_guard_ignores_frame_older_than_merged_mode(
    descriptor: DeviceDescriptor,
) -> None:
    device = _device(descriptor, 4)
    await device.async_set_external_sensor_mode(5)
    now = datetime.now(UTC)
    device.handle_event(_live_frame(descriptor, 4, now + timedelta(seconds=2)))
    device.handle_event(_live_frame(descriptor, 5, now + timedelta(seconds=1)))
    assert device.external_sensor_mode == 4
    with pytest.raises(RuntimeError, match="pending"):
        await device.async_set_external_sensor_mode(1)


async def test_mode_guard_releases_on_definite_local_rejection(
    descriptor: DeviceDescriptor,
) -> None:
    device = LHT65(descriptor)
    with pytest.raises(DownlinkError):
        await device.async_set_external_sensor_mode(1)
    with pytest.raises(DownlinkError):
        await device.async_set_external_sensor_mode(1)


@pytest.mark.parametrize(
    "error", [DownlinkError("queue failed"), TimeoutError(), asyncio.CancelledError()]
)
async def test_mode_guard_kept_after_uncertain_failure(
    descriptor: DeviceDescriptor, error: BaseException
) -> None:
    device = _device(descriptor, 7)
    device._send_downlink = AsyncMock(side_effect=error)
    with pytest.raises(type(error)):
        await device.async_set_external_sensor_mode(1)
    with pytest.raises(RuntimeError, match="pending"):
        await device.async_set_count(1)
    with pytest.raises(RuntimeError, match="pending"):
        await device.async_set_external_sensor_mode(1)
    device.handle_event(_live_frame(descriptor, 1, datetime.now(UTC)))
    device._send_downlink = AsyncMock(return_value="2")
    await device.async_set_external_sensor_mode(4, 1)
    assert _sent(device) == [bytes.fromhex("a20401")]
