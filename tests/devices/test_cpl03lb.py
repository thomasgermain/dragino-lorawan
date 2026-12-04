"""CPL03-LB decoder, device state, and downlink command tests."""

import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, Mock

from lorawan_connection import DeviceDescriptor, DownlinkError, UplinkEvent
import pytest

from dragino_lorawan import CPL03LB, DecodedPayload

T0 = datetime(2026, 1, 1, tzinfo=UTC)


def _seconds(seconds: int) -> datetime:
    return T0 + timedelta(seconds=seconds)


@pytest.mark.parametrize(
    ("port", "payload", "expected"),
    [
        (
            2,
            "37ffffff010203ffffffff",
            {
                "work_mode": "cpl01",
                "counts_are_cumulative": False,
                "contact_open": True,
                "alarm": True,
                "pulse_count": 16777215,
                "last_duration": 66051,
                "tdc_interval": True,
                "trigger1_mode": 1,
                "calculate_flag": None,
                "roc_byte": None,
                "interrupt_reserved_hex": None,
            },
        ),
        (
            2,
            "0000000200003c00000000",
            {"contact_open": False, "alarm": False, "last_duration": 60},
        ),
        (
            6,
            "3f800000ffffff01020305",
            {
                "work_mode": "cpl03",
                "counts_are_cumulative": False,
                "pa8_count": 8388608,
                "pa4_count": 16777215,
                "pb15_count": 66051,
                "tdc_interval": True,
                "calculate_flag": 7,
                "trigger1_mode": None,
            },
        ),
        (
            6,
            "08000005000006ffffff",
            {
                "counts_are_cumulative": True,
                "pa8_count": 5,
                "pa4_count": 6,
                "pb15_count": 16777215,
                "roc_flags": None,
            },
        ),
        (
            6,
            "08000005000006000007a5",
            {
                "pa8_count": 5,
                "pa4_count": 6,
                "pb15_count": 7,
                "roc_flags": 5,
                "roc_byte": 0xA5,
                "interrupt_reserved_hex": None,
            },
        ),
        (
            7,
            "19",
            {
                "pa8_open": False,
                "pa4_open": True,
                "pb15_open": False,
                "interrupt_reserved_hex": None,
                "roc_byte": None,
            },
        ),
        (
            7,
            "2a",
            {
                "pa8_triggered": True,
                "pa4_triggered": True,
                "pb15_triggered": True,
                "pa8_open": True,
                "pa4_open": True,
                "pb15_open": True,
            },
        ),
        (
            7,
            "26ffffffffffffffffffff",
            {
                "pa8_triggered": True,
                "pa4_triggered": False,
                "pb15_triggered": True,
                "pa8_open": True,
                "pa4_open": False,
                "pb15_open": True,
                "interrupt_reserved_hex": "ffffffffffffffffffff",
            },
        ),
        (
            5,
            "20011101ff0b45",
            {
                "sensor_model": 0x20,
                "frequency_band": 1,
                "sub_band": None,
                "firmware_version": "1.1.1",
                "battery_voltage": 2.885,
            },
        ),
        (
            5,
            "20011102030e10",
            {
                "sensor_model": 0x20,
                "frequency_band": 2,
                "sub_band": 3,
                "firmware_version": "1.1.1",
                "battery_voltage": 3.6,
            },
        ),
        (5, "20011102ff0e10", {"sub_band": None}),
        (
            4,
            "001c200101001e0201030a",
            {
                "reporting_interval_seconds": 7200,
                "event_reporting_disabled": True,
                "timeout_alarm_monitored_open": True,
                "timeout_alarm_seconds": 30,
                "pa8_trigger_selector": 2,
                "pa4_trigger_selector": 1,
                "pb15_trigger_selector": 3,
                "timeout_alarm_repeat_interval_minutes": 10,
            },
        ),
        (
            8,
            "3500000100000200000001",
            {
                "work_mode": "people",
                "counts_are_cumulative": False,
                "tdc_interval": True,
                "calculate_flag": 5,
                "pa8_to_pa4_count": 1,
                "pa4_to_pa8_count": 2,
                "device_time_seconds": 1,
                "trigger1_mode": None,
                "pa8_count": None,
                "contact_open": None,
                "roc_byte": None,
                "interrupt_reserved_hex": None,
            },
        ),
    ],
)
def test_cpl03lb_codec_examples(
    port: int, payload: str, expected: dict[str, object]
) -> None:
    """Match the ChirpStack catalog's unsigned values, units, and contact bits."""
    result = CPL03LB.decode(port, bytes.fromhex(payload))
    assert {**result.values, **result.metadata}.items() >= expected.items()


@pytest.mark.parametrize(
    ("port", "payload"),
    [
        (port, data[:length])
        for port, data in (
            (2, bytes(11)),
            (5, bytes.fromhex("20011101ff0b45")),
            (6, bytes.fromhex("08000005000006000007")),
            (7, b"\x00"),
        )
        for length in range(len(data))
    ]
    + [
        (2, bytes(12)),
        (5, bytes.fromhex("20011101ff0b4500")),
        (6, b"\x08" + bytes(11)),
        (2, b"\x08" + bytes(10)),
        (6, bytes(10)),
        (5, bytes.fromhex("21011101ff0b45")),
        (5, bytes.fromhex("20011100ff0b45")),
        (5, bytes.fromhex("2001110fff0b45")),
        (4, bytes.fromhex("001c200201001e0201030a")),
        (4, bytes.fromhex("001c200102001e0201030a")),
    ],
)
def test_cpl03lb_invalid_payload(port: int, payload: bytes) -> None:
    """Reject truncated, oversized, mismatched-mode, and wrong-model packets."""
    with pytest.raises(ValueError):
        CPL03LB.decode(port, payload)


@pytest.mark.parametrize("port", [3, 99])
def test_cpl03lb_non_measurements(port: int) -> None:
    """Do not turn history or unknown layouts into live readings."""
    assert CPL03LB.decode(port, bytes(11)) == DecodedPayload()


def test_cpl03lb_partial_and_stale_updates(descriptor: DeviceDescriptor) -> None:
    """Retain independent reports and reject older values without notifying."""
    device = CPL03LB(descriptor)
    notified = Mock()
    device.add_update_listener(notified)
    event = UplinkEvent(
        descriptor=descriptor,
        received_at=T0,
        f_port=2,
        data=bytes.fromhex("0300000200003c00000000"),
    )
    device.handle_event(event)
    status = replace(
        event, received_at=_seconds(2), f_port=5, data=bytes.fromhex("20011101ff0b45")
    )
    device.handle_event(status)
    # A status report must not suppress a delayed but newer contact reading.
    contact = replace(event, received_at=_seconds(1), data=bytes(11))
    device.handle_event(contact)
    assert device.contact_open is False
    assert device.pulse_count == 0
    assert device.battery_voltage == 2.885
    assert device.firmware_version == "1.1.1"
    assert device.sensor_model == 0x20
    assert device.frequency_band == 1
    assert device.sub_band is None
    assert notified.call_count == 3
    for ignored in (
        event,
        replace(status, received_at=T0),
        replace(status, data=b""),
        replace(status, f_port=99),
        replace(status, f_port=3, data=bytes.fromhex("0800000100000200000001")),
    ):
        device.handle_event(ignored)
    assert notified.call_count == 3
    device.close()
    device.handle_event(replace(event, received_at=status.received_at))
    assert notified.call_count == 3
    assert device.contact_open is False


def test_cpl03lb_mode_changes(descriptor: DeviceDescriptor) -> None:
    """Clear all inactive-mode readings, including stale interrupt levels."""
    device = CPL03LB(descriptor)
    event = UplinkEvent(descriptor=descriptor, received_at=T0, f_port=7, data=b"\x2a")
    device.handle_event(event)
    assert device.work_mode == "interrupt"
    assert device.pa8_open is True
    assert device.pa8_triggered is True
    assert device.pa4_triggered is True
    assert device.pb15_triggered is True
    single = replace(
        event,
        received_at=_seconds(1),
        f_port=2,
        data=bytes.fromhex("0300000200003c00000000"),
    )
    device.handle_event(single)
    assert device.work_mode == "cpl01"
    assert device.contact_open is True
    assert device.pa8_open is None
    assert device.pa8_triggered is None
    assert device.pa8_count is None
    pulse = replace(
        event,
        received_at=_seconds(2),
        f_port=6,
        data=bytes.fromhex("0800000500000600000705"),
    )
    device.handle_event(pulse)
    assert device.work_mode == "cpl03"
    assert device.pa8_count == 5
    assert device.roc_flags == 5
    assert device.contact_open is None
    assert device.alarm is None
    assert device.pulse_count is None
    assert device.last_duration is None
    device.handle_event(single)
    device.handle_event(event)
    assert device.work_mode == "cpl03"
    assert device.pa8_count == 5
    assert device.pa8_open is None
    device.handle_event(replace(event, received_at=_seconds(3)))
    assert device.work_mode == "interrupt"
    assert device.pa8_count is None
    assert device.roc_flags is None
    assert device.pa8_open is True
    assert device.pa8_triggered is True
    assert device.counts_are_cumulative is None


def test_configuration_report() -> None:
    """Decode all documented fields without inventing write-only readback."""
    payload = CPL03LB.decode(4, bytes.fromhex("001c200101001e0201030a"))
    assert payload.values == {
        "reporting_interval_seconds": 7200,
        "event_reporting_disabled": True,
        "timeout_alarm_monitored_open": True,
        "timeout_alarm_seconds": 30,
        "pa8_trigger_selector": 2,
        "pa4_trigger_selector": 1,
        "pb15_trigger_selector": 3,
        "timeout_alarm_repeat_interval_minutes": 10,
    }


@pytest.mark.parametrize("data", [bytes(10), bytes(12)])
def test_invalid_configuration_report(data: bytes) -> None:
    """Reject short frames and extensions rather than silently slicing them."""
    with pytest.raises(ValueError):
        CPL03LB.decode(4, data)


def test_configuration_preserves_mode_and_rejects_stale(
    descriptor: DeviceDescriptor,
) -> None:
    device = CPL03LB(descriptor)
    now = datetime(2026, 1, 1, tzinfo=UTC)
    event = UplinkEvent(descriptor=descriptor, received_at=now, f_port=7, data=b"\x00")
    device.handle_event(event)
    configuration = replace(
        event,
        received_at=now + timedelta(seconds=2),
        f_port=4,
        data=bytes.fromhex("001c200101001e0201030a"),
    )
    device.handle_event(configuration)
    assert device.work_mode == "interrupt"
    assert device.reporting_interval_seconds == 7200
    assert device.timeout_alarm_enabled is True
    assert device.timeout_alarm_seconds == 30
    assert device.event_reporting_disabled is True
    assert device.pa8_trigger_selector == 2
    assert device.value_received_at("reporting_interval_seconds") == (
        now + timedelta(seconds=2)
    )
    device.handle_event(replace(configuration, received_at=now, data=bytes(11)))
    assert device.reporting_interval_seconds == 7200
    assert device.value_received_at("reporting_interval_seconds") == (
        now + timedelta(seconds=2)
    )
    device.handle_event(
        replace(event, received_at=now + timedelta(seconds=1), data=b"\x01")
    )
    assert device.work_mode == "interrupt"
    assert device.pa8_open is False


_FRAMES = {
    "cpl01": (2, bytes.fromhex("0100000100000200000001")),
    "cpl03": (6, bytes.fromhex("08000001000002000003")),
    "interrupt": (7, b"\x00"),
    "people": (8, bytes.fromhex("3500000100000200000001")),
}


def test_people_frame() -> None:
    payload = CPL03LB.decode(8, _FRAMES["people"][1])
    assert (
        payload.values.items()
        >= {
            "work_mode": "people",
            "counts_are_cumulative": False,
            "pa8_to_pa4_count": 1,
            "pa4_to_pa8_count": 2,
            "device_time_seconds": 1,
        }.items()
    )


def test_people_frame_keeps_zero_time_explicit() -> None:
    payload = CPL03LB.decode(8, bytes(11))
    assert payload.values["device_time_seconds"] == 0


def test_single_contact_reports_device_time() -> None:
    payload = CPL03LB.decode(2, _FRAMES["cpl01"][1])
    assert payload.values["device_time_seconds"] == 1


def test_firmware_properties_distinguish_unknown_from_unsupported(
    descriptor: DeviceDescriptor,
) -> None:
    device = CPL03LB(descriptor)
    assert device.supports_interrupt_mode is None
    assert device.supports_report_on_change is None
    assert device.supports_people_counting is None
    now = datetime(2026, 1, 1, tzinfo=UTC)
    event = UplinkEvent(
        descriptor=descriptor,
        received_at=now,
        f_port=5,
        data=bytes.fromhex("20011001ff0b45"),
    )
    device.handle_event(event)
    assert device.supports_interrupt_mode is True
    assert device.supports_report_on_change is False
    assert device.supports_people_counting is False
    assert device.metadata_received_at("firmware_version") == now
    device.handle_event(replace(event, data=bytes.fromhex("20011301ff0b45")))
    assert device.supports_report_on_change is True
    assert device.supports_people_counting is True


def test_tied_live_mode_reports_use_arrival_order(
    descriptor: DeviceDescriptor,
) -> None:
    first, second = CPL03LB(descriptor), CPL03LB(descriptor)
    now = datetime(2026, 1, 1, tzinfo=UTC)
    event = UplinkEvent(descriptor=descriptor, received_at=now, f_port=7, data=b"\x00")
    first.handle_event(event)
    first.handle_event(replace(event, f_port=8, data=_FRAMES["people"][1]))
    assert first.work_mode == "people"
    assert first.pa8_open is None
    assert second.work_mode is None
    assert second.supports_people_counting is None


def test_stale_live_report_cannot_restore_previous_mode(
    descriptor: DeviceDescriptor,
) -> None:
    device = CPL03LB(descriptor)
    now = datetime(2026, 1, 1, tzinfo=UTC)
    old = UplinkEvent(
        descriptor=descriptor, received_at=now, f_port=2, data=_FRAMES["cpl01"][1]
    )
    device.handle_event(old)
    device.handle_event(
        replace(
            old,
            received_at=now + timedelta(seconds=1),
            f_port=8,
            data=_FRAMES["people"][1],
        )
    )
    device.handle_event(old)
    assert device.work_mode == "people"
    assert device.contact_open is None
    assert device.pa8_to_pa4_count == 1


@pytest.mark.parametrize("length", [0, 10, 12])
def test_people_invalid_lengths(length: int) -> None:
    with pytest.raises(ValueError):
        CPL03LB.decode(8, bytes(length))


@pytest.mark.parametrize(
    ("before", "after"),
    [(a, b) for a in _FRAMES for b in _FRAMES if a != b],
)
def test_live_mode_transitions_clear_incompatible_fields(
    descriptor: DeviceDescriptor, before: str, after: str
) -> None:
    device = CPL03LB(descriptor)
    now = datetime(2026, 1, 1, tzinfo=UTC)
    port, data = _FRAMES[before]
    event = UplinkEvent(descriptor=descriptor, received_at=now, f_port=port, data=data)
    device.handle_event(event)
    port, data = _FRAMES[after]
    device.handle_event(
        replace(event, received_at=now + timedelta(seconds=1), f_port=port, data=data)
    )
    assert device.work_mode == after
    assert (device.contact_open is not None) == (after == "cpl01")
    assert (device.pa8_count is not None) == (after == "cpl03")
    assert (device.pa8_open is not None) == (after == "interrupt")
    assert (device.pa8_to_pa4_count is not None) == (after == "people")
    assert (device.pa4_to_pa8_count is not None) == (after == "people")


def observe_mode(device: CPL03LB, mode: str) -> None:
    device.values["work_mode"] = mode


def observe_firmware(device: CPL03LB, version: str) -> None:
    device.metadata["firmware_version"] = version


async def test_requests_and_basic_commands(descriptor: DeviceDescriptor) -> None:
    device = CPL03LB(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    await device.async_request_device_status()
    await device.async_request_configuration()
    await device.async_set_reporting_interval(30)
    await device.async_set_power_output_duration(1000)
    assert [call.kwargs for call in device.async_send_downlink.await_args_list] == [
        {"data": bytes.fromhex(payload), "f_port": 2, "wait_for_ack": False}
        for payload in ("2601", "2602", "0100001e", "0703e8")
    ]
    assert device.values == {}
    assert device.metadata == {}


@pytest.mark.parametrize("value", [True, -1, 0x1000000, 1.5, "1"])
async def test_invalid_reporting_interval(
    descriptor: DeviceDescriptor, value: object
) -> None:
    device = CPL03LB(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    with pytest.raises((TypeError, ValueError)):
        await device.async_set_reporting_interval(value)  # type: ignore[arg-type]
    device.async_send_downlink.assert_not_awaited()


async def test_transport_failure_propagates(descriptor: DeviceDescriptor) -> None:
    device = CPL03LB(descriptor)
    device.async_send_downlink = AsyncMock(side_effect=RuntimeError("queue failed"))  # type: ignore[method-assign]
    with pytest.raises(RuntimeError, match="queue failed"):
        await device.async_request_configuration()


@pytest.mark.parametrize(
    ("method", "value", "payload"),
    [
        ("async_set_power_output_duration", 0, "070000"),
        ("async_set_power_output_duration", 500, "0701f4"),
        ("async_set_power_output_duration", 65535, "07ffff"),
    ],
)
async def test_power_output_vectors(
    descriptor: DeviceDescriptor, method: str, value: int, payload: str
) -> None:
    device = CPL03LB(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    await getattr(device, method)(value)
    device.async_send_downlink.assert_awaited_once_with(
        data=bytes.fromhex(payload), f_port=2, wait_for_ack=False
    )
    assert device.values == {}


@pytest.mark.parametrize("value", [True, -1, 65536, 1.5, "1"])
async def test_invalid_power_output_duration(
    descriptor: DeviceDescriptor, value: object
) -> None:
    device = CPL03LB(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    with pytest.raises((TypeError, ValueError)):
        await device.async_set_power_output_duration(value)  # type: ignore[arg-type]
    device.async_send_downlink.assert_not_awaited()


async def test_alarm_vectors(descriptor: DeviceDescriptor) -> None:
    device = CPL03LB(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    observe_mode(device, "cpl01")
    await device.async_set_event_reporting(False)
    await device.async_set_timeout_alarm(True, 30)
    await device.async_set_timeout_alarm(False, 0)
    await device.async_set_timeout_alarm_repeat_interval(60)
    assert [
        call.kwargs["data"] for call in device.async_send_downlink.await_args_list
    ] == [
        bytes.fromhex("a701"),
        bytes.fromhex("a901001e"),
        bytes.fromhex("a9000000"),
        bytes.fromhex("0c3c"),
    ]


@pytest.mark.parametrize("value", [0, 1, None, "true"])
async def test_alarm_requires_bool(descriptor: DeviceDescriptor, value: object) -> None:
    device = CPL03LB(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    observe_mode(device, "cpl01")
    with pytest.raises(TypeError):
        await device.async_set_event_reporting(value)  # type: ignore[arg-type]
    device.async_send_downlink.assert_not_awaited()


@pytest.mark.parametrize(
    ("seconds", "repeat"),
    [(-1, 0), (65536, 0), (30, -1), (30, 256), (30, True)],
)
async def test_alarm_ranges(
    descriptor: DeviceDescriptor, seconds: object, repeat: object
) -> None:
    device = CPL03LB(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    observe_mode(device, "cpl01")
    if isinstance(seconds, int) and seconds < 0:
        with pytest.raises((TypeError, ValueError)):
            await device.async_set_timeout_alarm(True, seconds)  # type: ignore[arg-type]
    elif isinstance(seconds, int) and seconds > 65535:
        with pytest.raises((TypeError, ValueError)):
            await device.async_set_timeout_alarm(True, seconds)  # type: ignore[arg-type]
    else:
        with pytest.raises((TypeError, ValueError)):
            await device.async_set_timeout_alarm_repeat_interval(repeat)  # type: ignore[arg-type]
    device.async_send_downlink.assert_not_awaited()


async def test_cancellation_propagates(descriptor: DeviceDescriptor) -> None:
    device = CPL03LB(descriptor)
    device.async_send_downlink = AsyncMock(side_effect=asyncio.CancelledError)
    with pytest.raises(asyncio.CancelledError):
        await device.async_request_configuration()


@pytest.mark.parametrize(
    ("method", "value", "payload"),
    [
        ("async_set_count_mode", True, "0b00"),
        ("async_set_count_mode", False, "0b01"),
        ("async_set_work_mode", 1, "0a01"),
        ("async_set_work_mode", 2, "0a02"),
        ("async_set_calculate_flag", 0, "a500"),
        ("async_set_calculate_flag", 7, "a507"),
    ],
)
async def test_verified_mode_vectors(
    descriptor: DeviceDescriptor, method: str, value: int | bool, payload: str
) -> None:
    device = CPL03LB(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    observe_mode(
        device,
        "cpl03"
        if method in ("async_set_calculate_flag",)
        else "cpl03"
        if method == "async_set_count_mode"
        else "cpl01",
    )
    await getattr(device, method)(value)
    device.async_send_downlink.assert_awaited_once_with(
        data=bytes.fromhex(payload), f_port=2, wait_for_ack=False
    )


@pytest.mark.parametrize("value", [0, 3, 4, True, -1, 1.5])
async def test_unverified_work_modes_blocked(
    descriptor: DeviceDescriptor, value: object
) -> None:
    device = CPL03LB(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    with pytest.raises((TypeError, ValueError)):
        await device.async_set_work_mode(value)  # type: ignore[arg-type]
    device.async_send_downlink.assert_not_awaited()


@pytest.mark.parametrize("mode", [None, "interrupt", "people", "cpl03"])
async def test_mod1_commands_reject_wrong_or_unknown_mode(
    descriptor: DeviceDescriptor, mode: str | None
) -> None:
    device = CPL03LB(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    if mode is not None:
        observe_mode(device, mode)
    with pytest.raises(RuntimeError, match="observed work mode cpl01"):
        await device.async_set_event_reporting(True)
    device.async_send_downlink.assert_not_awaited()


@pytest.mark.parametrize("mode", [None, "cpl01", "interrupt", "people"])
async def test_calculate_flag_requires_observed_mod2(
    descriptor: DeviceDescriptor, mode: str | None
) -> None:
    device = CPL03LB(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    if mode is not None:
        observe_mode(device, mode)
    with pytest.raises(RuntimeError, match="observed work mode cpl03"):
        await device.async_set_calculate_flag(3)
    device.async_send_downlink.assert_not_awaited()


@pytest.mark.parametrize("mode", [None, "interrupt", "people"])
async def test_count_mode_requires_documented_observed_mode(
    descriptor: DeviceDescriptor, mode: str | None
) -> None:
    device = CPL03LB(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    if mode is not None:
        observe_mode(device, mode)
    with pytest.raises(RuntimeError, match="observed work mode cpl01/cpl03"):
        await device.async_set_count_mode(True)
    device.async_send_downlink.assert_not_awaited()


async def test_time_sync_vector(descriptor: DeviceDescriptor) -> None:
    device = CPL03LB(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    await device.async_set_time_sync(True)
    device.async_send_downlink.assert_awaited_once_with(
        data=b"\x28\x01",
        f_port=2,
        wait_for_ack=False,
    )


async def test_mod1_cannot_write_other_channels(
    descriptor: DeviceDescriptor,
) -> None:
    device = CPL03LB(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    observe_mode(device, "cpl01")
    with pytest.raises(ValueError):
        await device.async_set_count(2, 1)
    device.async_send_downlink.assert_not_awaited()


@pytest.mark.parametrize(
    ("channel", "count"), [(True, 1), (0, 1), (4, 1), (1, True), (1, 0x1000000)]
)
async def test_invalid_counter_writes(
    descriptor: DeviceDescriptor, channel: object, count: object
) -> None:
    device = CPL03LB(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    observe_mode(device, "cpl03")
    with pytest.raises((TypeError, ValueError)):
        await device.async_set_count(channel, count)  # type: ignore[arg-type]
    device.async_send_downlink.assert_not_awaited()


async def test_clear_requires_counter_mode(descriptor: DeviceDescriptor) -> None:
    device = CPL03LB(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    with pytest.raises(RuntimeError):
        await device.async_clear_counts()
    device.async_send_downlink.assert_not_awaited()


async def test_count_reset_and_set_vectors(
    descriptor: DeviceDescriptor,
) -> None:
    device = CPL03LB(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    observe_mode(device, "cpl03")
    device.values["pa4_count"] = 42
    await device.async_set_count(2, 100)
    await device.async_clear_counts()
    assert [
        call.kwargs["data"] for call in device.async_send_downlink.await_args_list
    ] == [bytes.fromhex("a602000064"), bytes.fromhex("a601")]
    assert device.pa4_count == 42


async def test_roc_vectors(descriptor: DeviceDescriptor) -> None:
    device = CPL03LB(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    observe_mode(device, "cpl03")
    observe_firmware(device, "1.1.3")
    await device.async_set_report_on_change(True, 600, 0, 0)
    device.async_send_downlink.assert_awaited_once_with(
        data=bytes.fromhex("a801025800000000"),
        f_port=2,
        wait_for_ack=False,
    )


@pytest.mark.parametrize("mode", [None, "cpl01", "interrupt", "people"])
async def test_roc_requires_mod2(
    descriptor: DeviceDescriptor, mode: str | None
) -> None:
    device = CPL03LB(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    if mode is not None:
        observe_mode(device, mode)
    observe_firmware(device, "1.1.3")
    with pytest.raises(RuntimeError):
        await device.async_set_report_on_change(True, 1, 2, 3)
    device.async_send_downlink.assert_not_awaited()


async def test_roc_requires_firmware(descriptor: DeviceDescriptor) -> None:
    device = CPL03LB(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    observe_mode(device, "cpl03")
    observe_firmware(device, "1.1.0")
    with pytest.raises(RuntimeError, match="firmware"):
        await device.async_set_report_on_change(True, 1, 2, 3)
    device.async_send_downlink.assert_not_awaited()


async def test_mod2_trigger_vector(descriptor: DeviceDescriptor) -> None:
    device = CPL03LB(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    observe_mode(device, "cpl03")
    observe_firmware(device, "1.1.3")
    await device.async_set_mod2_trigger(2, True, 20)
    device.async_send_downlink.assert_awaited_once_with(
        data=bytes.fromhex("a402010014"),
        f_port=2,
        wait_for_ack=False,
    )


@pytest.mark.parametrize(
    ("channel", "rising", "delay"),
    [(True, True, 20), (4, True, 20), (1, 1, 20), (1, True, True), (1, True, 65536)],
)
async def test_invalid_trigger_inputs(
    descriptor: DeviceDescriptor, channel: object, rising: object, delay: object
) -> None:
    device = CPL03LB(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    observe_mode(device, "cpl03")
    observe_firmware(device, "1.1.3")
    with pytest.raises((TypeError, ValueError)):
        await device.async_set_mod2_trigger(channel, rising, delay)  # type: ignore[arg-type]
    device.async_send_downlink.assert_not_awaited()


async def test_trigger_requires_observed_new_enough_firmware(
    descriptor: DeviceDescriptor,
) -> None:
    device = CPL03LB(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    observe_mode(device, "cpl03")
    for version in (None, "1.1.2", "invalid"):
        if version is not None:
            observe_firmware(device, version)
        with pytest.raises(RuntimeError):
            await device.async_set_mod2_trigger(1, True, 20)
    device.async_send_downlink.assert_not_awaited()


async def test_random_offset_requires_firmware_and_encodes_seconds(
    descriptor: DeviceDescriptor,
) -> None:
    device = CPL03LB(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    with pytest.raises(RuntimeError, match="firmware"):
        await device.async_set_random_time_offset(30)
    observe_firmware(device, "1.1.3")
    with pytest.raises(RuntimeError, match="firmware"):
        await device.async_set_random_time_offset(30)
    observe_firmware(device, "1.1.4")
    await device.async_set_random_time_offset(30)
    device.async_send_downlink.assert_awaited_once_with(
        data=b"\x0f\x1e", f_port=2, wait_for_ack=False
    )


async def test_pending_mode_change_blocks_commands_until_matching_live_report(
    descriptor: DeviceDescriptor,
) -> None:
    device = CPL03LB(descriptor)
    device.async_send_downlink = AsyncMock()
    observe_mode(device, "cpl03")
    observe_firmware(device, "1.1.3")
    await device.async_set_work_mode(1)
    assert device.work_mode == "cpl03"
    with pytest.raises(RuntimeError, match="pending"):
        await device.async_set_mod2_trigger(2, True, 20)
    with pytest.raises(RuntimeError, match="pending"):
        await device.async_set_work_mode(2)
    await device.async_request_configuration()
    event = UplinkEvent(
        descriptor=descriptor,
        received_at=datetime.now(UTC),
        f_port=6,
        data=_FRAMES["cpl03"][1],
    )
    for report in (
        event,
        replace(event, f_port=4, data=bytes(11)),
        replace(event, f_port=5, data=bytes.fromhex("20011301ff0b45")),
        replace(event, f_port=2, data=b""),
        replace(event, f_port=3, data=_FRAMES["cpl01"][1]),
    ):
        device.handle_event(report)
        with pytest.raises(RuntimeError, match="pending"):
            await device.async_set_count_mode(True)
    device.handle_event(
        replace(
            event,
            received_at=datetime.now(UTC),
            f_port=2,
            data=_FRAMES["cpl01"][1],
        )
    )
    await device.async_set_event_reporting(True)
    assert device.work_mode == "cpl01"


async def test_pre_request_report_cannot_confirm_pending_mode(
    descriptor: DeviceDescriptor,
) -> None:
    device = CPL03LB(descriptor)
    device.async_send_downlink = AsyncMock()
    event = UplinkEvent(
        descriptor=descriptor,
        received_at=T0,
        f_port=6,
        data=_FRAMES["cpl03"][1],
    )
    device.handle_event(event)
    await device.async_set_work_mode(1)
    device.handle_event(
        replace(event, received_at=_seconds(1), f_port=2, data=_FRAMES["cpl01"][1])
    )
    with pytest.raises(RuntimeError, match="pending"):
        await device.async_set_event_reporting(True)
    now = datetime.now(UTC)
    device.handle_event(replace(event, received_at=now + timedelta(seconds=2)))
    device.handle_event(
        replace(
            event,
            received_at=now + timedelta(seconds=1),
            f_port=2,
            data=_FRAMES["cpl01"][1],
        )
    )
    with pytest.raises(RuntimeError, match="pending"):
        await device.async_set_calculate_flag(1)


@pytest.mark.parametrize(
    "error", [TimeoutError, RuntimeError, DownlinkError, asyncio.CancelledError]
)
async def test_uncertain_mode_submission_keeps_commands_blocked(
    descriptor: DeviceDescriptor, error: type[BaseException]
) -> None:
    device = CPL03LB(descriptor)
    device._send_downlink = AsyncMock(side_effect=error)
    observe_mode(device, "cpl03")
    with pytest.raises(error):
        await device.async_set_work_mode(1)
    with pytest.raises(RuntimeError, match="pending"):
        await device.async_set_calculate_flag(1)
    device.handle_event(
        UplinkEvent(
            descriptor=descriptor,
            received_at=datetime.now(UTC),
            f_port=2,
            data=_FRAMES["cpl01"][1],
        )
    )
    device.async_send_downlink = AsyncMock()
    await device.async_set_event_reporting(True)


async def test_local_mode_submission_failure_does_not_block_commands(
    descriptor: DeviceDescriptor,
) -> None:
    device = CPL03LB(descriptor)
    observe_mode(device, "cpl03")
    with pytest.raises(DownlinkError, match="No downlink sender"):
        await device.async_set_work_mode(1)
    device.async_send_downlink = AsyncMock()
    await device.async_set_calculate_flag(1)
    with pytest.raises(ValueError):
        await device.async_set_work_mode(3)
    await device.async_set_calculate_flag(1)


async def test_pending_mode_change_is_device_local(
    descriptor: DeviceDescriptor,
) -> None:
    first, second = CPL03LB(descriptor), CPL03LB(descriptor)
    first.async_send_downlink = AsyncMock()
    second.async_send_downlink = AsyncMock()
    observe_mode(first, "cpl03")
    observe_mode(second, "cpl03")
    await first.async_set_work_mode(1)
    await second.async_set_calculate_flag(1)
    with pytest.raises(RuntimeError, match="pending"):
        await first.async_set_calculate_flag(1)


async def test_mode_change_blocks_commands_while_submission_is_in_flight(
    descriptor: DeviceDescriptor,
) -> None:
    device = CPL03LB(descriptor)
    entered, finish = asyncio.Event(), asyncio.Event()

    async def send(**kwargs: object) -> None:
        if not entered.is_set():
            entered.set()
            await finish.wait()

    device.async_send_downlink = AsyncMock(side_effect=send)
    observe_mode(device, "cpl03")
    task = asyncio.create_task(device.async_set_work_mode(1))
    try:
        await entered.wait()
        with pytest.raises(RuntimeError, match="pending"):
            await device.async_set_calculate_flag(1)
        device.handle_event(
            UplinkEvent(
                descriptor=descriptor,
                received_at=datetime.now(UTC),
                f_port=2,
                data=_FRAMES["cpl01"][1],
            )
        )
        with pytest.raises(RuntimeError, match="pending"):
            await device.async_set_event_reporting(True)
    finally:
        finish.set()
        await task
    with pytest.raises(RuntimeError, match="pending"):
        await device.async_set_event_reporting(True)
