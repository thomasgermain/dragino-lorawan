"""LWL02 decoding, state freshness, and downlink behavior."""

import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, Mock

from lorawan_connection import DeviceDescriptor, UplinkEvent
import pytest

from dragino_lorawan import LDS02, LWL02


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        (
            "cbd00300000000000001",
            {"work_mode": "combined", "active": True, "door_open": True},
        ),
        (
            "0bd002ffffff00002500",
            {
                "work_mode": "leak",
                "active": False,
                "door_open": None,
                "event_count": 0xFFFFFF,
                "last_duration": 37,
                "alarm": False,
            },
        ),
    ],
)
def test_live_modes(payload: str, expected: dict[str, object]) -> None:
    assert LWL02.decode(10, bytes.fromhex(payload)).values.items() >= expected.items()


def test_mode_changes_and_partial_alarm_freshness(descriptor: DeviceDescriptor) -> None:
    device = LWL02(descriptor)
    other = LWL02(descriptor)
    now = datetime(2026, 1, 1, tzinfo=UTC)
    event = UplinkEvent(
        descriptor=descriptor,
        received_at=now,
        f_port=10,
        data=bytes.fromhex("cbd00300000000000001"),
    )
    device.handle_event(event)
    assert device.work_mode == "combined"
    assert device.active is True
    assert device.door_open is True
    assert device.alarm is True
    device.handle_event(
        replace(event, data=bytes.fromhex("0bd002000005000007"), received_at=now)
    )
    assert device.work_mode == "leak"
    assert device.door_open is None
    assert device.event_count == 5
    assert device.alarm is True
    assert device.value_received_at("alarm") == now
    device.handle_event(
        replace(
            event,
            data=bytes.fromhex("0bd002000006000008"),
            received_at=now + timedelta(seconds=1),
        )
    )
    assert device.event_count == 6
    assert device.alarm is True
    assert device.value_received_at("alarm") == now
    assert device.value_received_at("event_count") == now + timedelta(seconds=1)
    device.handle_event(
        replace(
            event,
            received_at=now + timedelta(seconds=2),
            data=bytes.fromhex("4bd00300000000000000"),
        )
    )
    assert device.work_mode == "combined"
    assert device.event_count is None
    assert device.last_duration is None
    assert device.door_open is False
    device.handle_event(replace(event, data=bytes.fromhex("0bd00200000100000200")))
    assert device.work_mode == "combined"
    assert device.event_count is None
    assert other.work_mode is None


def test_invalid_or_unsupported_frames_do_not_update_state(
    descriptor: DeviceDescriptor,
) -> None:
    device = LWL02(descriptor)
    event = UplinkEvent(
        descriptor=descriptor,
        received_at=datetime(2026, 1, 1, tzinfo=UTC),
        f_port=10,
        data=bytes.fromhex("0bd00200000500000701"),
    )
    device.handle_event(event)
    for port, data in [
        (10, b"\x00"),
        (10, bytes(11)),
        (3, event.data),
        (4, event.data),
    ]:
        device.handle_event(replace(event, f_port=port, data=data))
    assert device.event_count == 5
    assert device.alarm is True


def test_listeners_and_close(descriptor: DeviceDescriptor) -> None:
    device = LWL02(descriptor)
    notified = Mock()
    remove_listener = device.add_update_listener(notified)
    event = UplinkEvent(
        descriptor=descriptor,
        received_at=datetime(2026, 1, 1, tzinfo=UTC),
        f_port=10,
        data=bytes.fromhex("0bd00200000500000701"),
    )
    device.handle_event(event)
    assert notified.call_count == 1
    remove_listener()
    device.handle_event(replace(event, data=bytes.fromhex("4bd00200000600000800")))
    assert notified.call_count == 1
    device.close()
    device.handle_event(replace(event, received_at=event.received_at + timedelta(1)))
    assert device.event_count == 6


async def test_downlinks_preserve_reported_state(descriptor: DeviceDescriptor) -> None:
    device = LWL02(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    device.values["event_count"] = 7
    device.values["work_mode"] = "leak"
    await device.async_set_reporting_interval(60)
    await device.async_reset_count()
    await device.async_set_event_reporting(True)
    await device.async_set_event_reporting(False)
    assert [call.kwargs for call in device.async_send_downlink.await_args_list] == [
        {"data": bytes.fromhex(data), "f_port": 1, "wait_for_ack": False}
        for data in ("0100003c", "a601", "a700", "a701")
    ]
    assert device.event_count == 7


@pytest.mark.parametrize(("seconds", "data"), [(1, "01000001"), (0xFFFFFF, "01ffffff")])
async def test_interval_boundaries(
    descriptor: DeviceDescriptor, seconds: int, data: str
) -> None:
    device = LWL02(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    await device.async_set_reporting_interval(seconds)
    device.async_send_downlink.assert_awaited_once_with(
        data=bytes.fromhex(data), f_port=1, wait_for_ack=False
    )


@pytest.mark.parametrize(
    "error", [RuntimeError("queue failed"), asyncio.CancelledError()]
)
async def test_send_errors_propagate(
    descriptor: DeviceDescriptor, error: BaseException
) -> None:
    device = LWL02(descriptor)
    device.async_send_downlink = AsyncMock(side_effect=error)  # type: ignore[method-assign]
    with pytest.raises(type(error)):
        await device.async_set_reporting_interval(60)


@pytest.mark.parametrize("value", [True, False, 1.0, "60", None])
async def test_reporting_interval_rejects_non_integers(
    descriptor: DeviceDescriptor, value: object
) -> None:
    device = LWL02(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    with pytest.raises(TypeError):
        await device.async_set_reporting_interval(value)  # type: ignore[arg-type]
    device.async_send_downlink.assert_not_awaited()


@pytest.mark.parametrize(
    "payload",
    [
        "0bd0020000000000",
        "0bd0020000000000000000",
        "0bd003000000000000",
        "0bd0030000000000000000",
        "0bd00400000000000000",
    ],
)
def test_invalid_modes_and_lengths(payload: str) -> None:
    with pytest.raises(ValueError):
        LWL02.decode(10, bytes.fromhex(payload))


@pytest.mark.parametrize("value", [0, -1, 0x1000000])
async def test_reporting_interval_rejects_out_of_range(
    descriptor: DeviceDescriptor, value: int
) -> None:
    device = LWL02(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    with pytest.raises(ValueError):
        await device.async_set_reporting_interval(value)
    device.async_send_downlink.assert_not_awaited()


@pytest.mark.parametrize("value", [0, 1, "true", None])
async def test_event_reporting_requires_bool(
    descriptor: DeviceDescriptor, value: object
) -> None:
    device = LWL02(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    with pytest.raises(TypeError):
        await device.async_set_event_reporting(value)  # type: ignore[arg-type]
    device.async_send_downlink.assert_not_awaited()


@pytest.mark.parametrize("mode", [None, "combined"])
async def test_event_reporting_requires_leak_mode(
    descriptor: DeviceDescriptor, mode: str | None
) -> None:
    device = LWL02(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    device.values["work_mode"] = mode
    with pytest.raises(RuntimeError, match="observed leak mode"):
        await device.async_set_event_reporting(True)
    device.async_send_downlink.assert_not_awaited()


@pytest.mark.parametrize(
    ("model", "payload"),
    [
        (LDS02, "0bd0020000000000000000"),  # Leak mode on a door sensor.
        (LWL02, "0bd0010000000000000000"),  # Door mode on a leak sensor.
        (LDS02, "0bd001000000000000"),  # Door mode requires the alarm byte.
        (LWL02, "0bd0"),
    ],
)
def test_contact_invalid_payload(model: type[LDS02 | LWL02], payload: str) -> None:
    """Reject other models' modes and truncated frames."""
    with pytest.raises(ValueError):
        model.decode(10, bytes.fromhex(payload))
