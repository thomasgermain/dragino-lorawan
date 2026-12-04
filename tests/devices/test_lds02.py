"""LDS02 decoder, state freshness, and command behavior."""

import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, Mock

from lorawan_connection import DeviceDescriptor, UplinkEvent
import pytest

from dragino_lorawan import LDS02, LWL02, DecodedPayload


@pytest.mark.parametrize(
    ("model", "payload", "expected"),
    [
        (
            LDS02,
            "8bd00100000500000700",
            {"active": True, "event_count": 5, "last_duration": 7, "alarm": False},
        ),
        (
            LWL02,
            "4bd002000003000004",
            {"active": True, "event_count": 3, "last_duration": 4, "alarm": None},
        ),
        (
            LWL02,
            "8bd00300000000000001",
            {"active": False, "event_count": None, "last_duration": None},
        ),
    ],
)
def test_contact_modes(
    model: type[LDS02 | LWL02], payload: str, expected: dict[str, object]
) -> None:
    """Decode each model's own status bit; combined mode has no counters."""
    values = model.decode(10, bytes.fromhex(payload)).values
    assert values.items() >= expected.items()
    assert values["battery_voltage"] == 3.024


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        ("0c60000000", {"edc_count_mode": "close", "edc_count": 0}),
        ("8c60ffffff", {"edc_count_mode": "open", "edc_count": 0xFFFFFF}),
    ],
)
def test_edc_report(payload: str, expected: dict[str, object]) -> None:
    report = LDS02.decode(7, bytes.fromhex(payload))
    assert report.values.items() >= expected.items()
    assert report.values["battery_voltage"] == 3.168
    assert "active" not in report.values
    assert "work_mode" not in report.values


@pytest.mark.parametrize("data", [b"", bytes(4), bytes(6)])
def test_edc_report_requires_exact_length(data: bytes) -> None:
    with pytest.raises(ValueError):
        LDS02.decode(7, data)


def test_edc_selector_does_not_mean_door_state() -> None:
    report = LDS02.decode(7, bytes.fromhex("cc60ffffff")).values
    assert report["edc_count_mode"] == "open"
    assert "active" not in report
    assert "water_leak" not in report


@pytest.mark.parametrize(
    "data", [bytes(9), bytes(11), bytes.fromhex("00000200000000000000")]
)
def test_door_report_rejects_bad_length_or_mode(data: bytes) -> None:
    with pytest.raises(ValueError):
        LDS02.decode(10, data)


def test_combined_mode_and_independent_fields(descriptor: DeviceDescriptor) -> None:
    device = LDS02(descriptor)
    other = LDS02(descriptor)
    now = datetime(2026, 1, 1, tzinfo=UTC)
    event = UplinkEvent(
        descriptor=descriptor,
        received_at=now,
        f_port=10,
        data=bytes.fromhex("8bd00100000500000701"),
    )
    device.handle_event(event)
    assert device.work_mode == "door"
    assert device.active is True
    assert device.water_leak is None
    assert device.event_count == 5
    assert device.supports_edc is None

    device.handle_event(
        replace(
            event,
            f_port=7,
            data=bytes.fromhex("0c60000014"),
            received_at=now + timedelta(seconds=2),
        )
    )
    assert device.edc_count_mode == "close"
    assert device.edc_count == 20
    assert device.work_mode == "door"
    assert device.active is True
    assert device.value_received_at("edc_count") == now + timedelta(seconds=2)

    device.handle_event(
        replace(
            event,
            data=bytes.fromhex("4bd00300000000000000"),
            received_at=now + timedelta(seconds=1),
        )
    )
    assert device.work_mode == "combined"
    assert device.active is False
    assert device.water_leak is True
    assert device.event_count is None
    assert device.last_duration is None
    assert device.edc_count == 20
    assert device.battery_voltage == 3.168
    assert device.value_received_at("work_mode") == now + timedelta(seconds=1)
    device.handle_event(
        replace(event, f_port=7, data=bytes.fromhex("8c60000001"), received_at=now)
    )
    assert device.edc_count_mode == "close"
    assert device.edc_count == 20

    device.handle_event(replace(event, data=bytes.fromhex("cbd00300000000000001")))
    assert device.work_mode == "combined"
    assert device.water_leak is True
    device.handle_event(
        replace(
            event,
            data=bytes.fromhex("0bd00100000000000000"),
            received_at=now + timedelta(seconds=1),
        )
    )
    assert device.work_mode == "door"
    assert device.water_leak is None
    assert device.event_count == 0
    assert other.work_mode is None


@pytest.mark.parametrize(
    ("firmware", "supported"),
    [(None, None), ("invalid", None), ("1.8.1", False), ("1.8.2", True)],
)
def test_edc_capability_uses_reported_firmware(
    descriptor: DeviceDescriptor, firmware: str | None, supported: bool | None
) -> None:
    device = LDS02(descriptor)
    if firmware is not None:
        device.metadata["firmware_version"] = firmware
    assert device.supports_edc is supported


def test_ignored_frames_and_lifecycle(descriptor: DeviceDescriptor) -> None:
    device = LDS02(descriptor)
    notify = Mock()
    unsubscribe = device.add_update_listener(notify)
    event = UplinkEvent(
        descriptor=descriptor,
        received_at=datetime(2026, 1, 1, tzinfo=UTC),
        f_port=10,
        data=bytes.fromhex("8bd00100000500000701"),
    )
    device.handle_event(event)
    assert notify.call_count == 1
    for port, data in [
        (7, bytes(4)),
        (10, bytes(11)),
        (3, event.data),
        (4, event.data),
    ]:
        device.handle_event(replace(event, f_port=port, data=data))
    assert device.event_count == 5
    assert notify.call_count == 1
    assert LDS02.decode(3, event.data) == DecodedPayload()
    unsubscribe()
    device.handle_event(replace(event, data=bytes.fromhex("0bd00100000600000800")))
    assert notify.call_count == 1
    device.close()
    device.handle_event(
        replace(event, received_at=event.received_at + timedelta(seconds=1))
    )
    assert device.event_count == 6


async def test_downlinks_do_not_fabricate_state(descriptor: DeviceDescriptor) -> None:
    device = LDS02(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    device.values.update(work_mode="door", event_count=7, alarm=True)
    await device.async_set_reporting_interval(60)
    await device.async_reset_count()
    await device.async_set_event_reporting(True)
    await device.async_set_event_reporting(False)
    await device.async_set_open_timeout_alarm(30)
    await device.async_set_open_timeout_alarm(0)
    assert [call.kwargs for call in device.async_send_downlink.await_args_list] == [
        {"data": bytes.fromhex(data), "f_port": 1, "wait_for_ack": False}
        for data in ("0100003c", "a601", "a700", "a701", "a901001e", "a9000000")
    ]
    assert device.event_count == 7
    assert device.alarm is True


@pytest.mark.parametrize(
    ("method", "value", "data"),
    [
        ("async_set_reporting_interval", 1, "01000001"),
        ("async_set_reporting_interval", 0xFFFFFF, "01ffffff"),
        ("async_set_open_timeout_alarm", 1, "a9010001"),
        ("async_set_open_timeout_alarm", 0xFFFF, "a901ffff"),
    ],
)
async def test_command_boundaries(
    descriptor: DeviceDescriptor, method: str, value: int, data: str
) -> None:
    device = LDS02(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    device.values["work_mode"] = "door"
    await getattr(device, method)(value)
    device.async_send_downlink.assert_awaited_once_with(
        data=bytes.fromhex(data), f_port=1, wait_for_ack=False
    )


@pytest.mark.parametrize("value", [True, False, 1.0, "60", None])
@pytest.mark.parametrize(
    "method", ["async_set_reporting_interval", "async_set_open_timeout_alarm"]
)
async def test_integer_validation(
    descriptor: DeviceDescriptor, method: str, value: object
) -> None:
    device = LDS02(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    device.values["work_mode"] = "door"
    with pytest.raises(TypeError):
        await getattr(device, method)(value)
    device.async_send_downlink.assert_not_awaited()


@pytest.mark.parametrize(
    ("method", "value"),
    [
        ("async_set_reporting_interval", 0),
        ("async_set_reporting_interval", 0x1000000),
        ("async_set_open_timeout_alarm", -1),
        ("async_set_open_timeout_alarm", 0x10000),
    ],
)
async def test_range_validation(
    descriptor: DeviceDescriptor, method: str, value: int
) -> None:
    device = LDS02(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    device.values["work_mode"] = "door"
    with pytest.raises(ValueError):
        await getattr(device, method)(value)
    device.async_send_downlink.assert_not_awaited()


@pytest.mark.parametrize("value", [0, 1, "true", None])
async def test_event_reporting_requires_bool(
    descriptor: DeviceDescriptor, value: object
) -> None:
    device = LDS02(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    device.values["work_mode"] = "door"
    with pytest.raises(TypeError):
        await device.async_set_event_reporting(value)  # type: ignore[arg-type]
    device.async_send_downlink.assert_not_awaited()


@pytest.mark.parametrize("mode", [None, "combined"])
async def test_mode_sensitive_commands_require_door_mode(
    descriptor: DeviceDescriptor, mode: str | None
) -> None:
    device = LDS02(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    device.values["work_mode"] = mode
    for command in (
        device.async_reset_count(),
        device.async_set_event_reporting(True),
        device.async_set_open_timeout_alarm(30),
    ):
        with pytest.raises(RuntimeError, match="observed door mode"):
            await command
    device.async_send_downlink.assert_not_awaited()


@pytest.mark.parametrize(
    "error", [RuntimeError("queue failed"), asyncio.CancelledError()]
)
async def test_transport_errors_propagate(
    descriptor: DeviceDescriptor, error: BaseException
) -> None:
    device = LDS02(descriptor)
    device.async_send_downlink = AsyncMock(side_effect=error)  # type: ignore[method-assign]
    with pytest.raises(type(error)):
        await device.async_set_reporting_interval(60)
