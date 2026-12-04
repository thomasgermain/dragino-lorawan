"""LT-22222-L protocol, device state and downlink behavior."""

import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, Mock

from lorawan_connection import DeviceDescriptor, DownlinkError, UplinkEvent
import pytest

from dragino_lorawan import LT22222L, DecodedPayload


# The first payload is the example in Dragino's LT-22222-L manual:
# https://docs.dragino.com/docs/LoRaWAN-End-Node/io-controllers-sensor-nodes/lt-22222-l/#34226-query-firmware-version-frequency-band-subband-and-tdc-time
@pytest.mark.parametrize(
    ("payload", "firmware"),
    [
        ("01ff0160000258", "1.6.0"),
        ("0208f2ab0004b0", "2.10.11"),
        ("0fff0161000258", "1.6.1"),
    ],
)
def test_lt22222l_firmware(payload: str, firmware: str) -> None:
    """Decode the vendor example and boundary status reports."""
    result = LT22222L.decode(5, bytes.fromhex(payload))
    assert result.metadata["firmware_version"] == firmware
    assert result.values["reporting_interval_seconds"] == int(payload[8:], 16)


@pytest.mark.parametrize(
    "payload", ["01ff02200002", "01ff0220000258ff", "00ff0220000258", "10ff0220000258"]
)
def test_lt22222l_invalid_status(payload: str) -> None:
    """Reject truncated, oversized, and unknown-band status reports."""
    with pytest.raises(ValueError):
        LT22222L.decode(5, bytes.fromhex(payload))


@pytest.mark.parametrize("mode", [0, 0x3F])
def test_lt22222l_trigger_reports(mode: int) -> None:
    assert LT22222L.decode(2, bytes(10) + bytes([0x40 | mode])) == DecodedPayload()


def test_lt22222l_inactive_mode_fields() -> None:
    """Fields unused by the reported mode are explicitly cleared."""
    values = LT22222L.decode(2, bytes.fromhex("0000000a0000000bc00042")).values
    assert values["mode"] == 2
    assert values["relay_1"] is values["relay_2"] is True
    assert values["digital_count_1"] == 10
    assert values["digital_count_2"] == 11
    for name in ("voltage_1", "current_1", "digital_input_1", "voltage_count"):
        assert name in values
        assert values[name] is None


def _event(descriptor: DeviceDescriptor, mode: int, when: datetime) -> UplinkEvent:
    return UplinkEvent(
        descriptor=descriptor,
        received_at=when,
        f_port=2,
        data=bytes(10) + bytes([0x40 | mode]),
    )


def test_trigger_and_status_reports() -> None:
    trigger = LT22222L.decode(2, bytes.fromhex("a540070000000000000146")).values
    assert trigger == {
        "analog_trigger_enabled_flags": 0xA5,
        "analog_trigger_occurrence_flags": 0x40,
        "digital_trigger_enabled_flags": 3,
        "digital_trigger_occurrence_flags": 1,
        "trigger_mode_enabled": True,
    }
    status = LT22222L.decode(5, bytes.fromhex("02080160000258"))
    assert status.values == {
        "frequency_band": 2,
        "sub_band": 8,
        "reporting_interval_seconds": 600,
    }
    assert (
        LT22222L.decode(5, bytes.fromhex("01ff0160000258")).values["sub_band"] is None
    )
    for frame in (
        "0000f00000000000000146",
        "0000000000000000000246",
        "0000000000000000000081",
    ):
        with pytest.raises(ValueError):
            LT22222L.decode(2, bytes.fromhex(frame))


def test_freshness_and_trigger_isolation(descriptor: DeviceDescriptor) -> None:
    device = LT22222L(descriptor)
    now = datetime.now(UTC)
    live = _event(descriptor, 1, now)
    device.handle_event(live)
    device.handle_event(
        replace(
            live,
            received_at=now + timedelta(seconds=3),
            f_port=5,
            data=bytes.fromhex("01ff0160000258"),
        )
    )
    device.handle_event(
        replace(
            live,
            received_at=now + timedelta(seconds=2),
            data=bytes.fromhex("8040010000000000000146"),
        )
    )
    device.handle_event(_event(descriptor, 2, now + timedelta(seconds=1)))
    assert device.mode == 2
    assert device.trigger_mode_enabled is True
    assert device.analog_trigger_enabled_flags == 0x80
    assert device.analog_trigger_occurrence_flags == 0x40
    assert device.firmware_version == "1.6.0"
    assert device.reporting_interval_seconds == 600
    assert device.first_after_join is False
    device.handle_event(replace(live, received_at=now + timedelta(seconds=1)))
    assert device.mode == 1
    assert device.first_after_join is None


async def test_command_vectors_and_no_optimistic_state(
    descriptor: DeviceDescriptor,
) -> None:
    device = LT22222L(descriptor)
    device.async_send_downlink = AsyncMock()
    device.handle_event(_event(descriptor, 2, datetime.now(UTC)))
    await device.async_request_device_status()
    await device.async_request_live_data()
    await device.async_request_trigger_settings()
    await device.async_set_reporting_interval(30)
    await device.async_set_trigger_mode(True)
    await device.async_set_digital_triggers(True, False)
    await device.async_set_input_trigger(2, 1, 100)
    await device.async_set_analog_trigger_limits(False, 3000, 6000, 0, 2000)
    await device.async_set_count(2, 0xFFFFFFFF)
    await device.async_clear_counts()
    assert [
        call.kwargs["data"].hex() for call in device.async_send_downlink.await_args_list
    ] == [
        "2601",
        "08ff",
        "ab06",
        "0100001e",
        "0a0601",
        "aa020100",
        "0902010064",
        "aa000bb81770000007d0",
        "a802ffffffff",
        "a601",
    ]
    assert all(
        call.kwargs["f_port"] == 2 and call.kwargs["wait_for_ack"] is False
        for call in device.async_send_downlink.await_args_list
    )
    assert device.reporting_interval_seconds is None
    assert device.digital_counts == {1: 0, 2: 0}
    assert device.trigger_mode_enabled is None


@pytest.mark.parametrize("channel,on", [(True, True), (1, 1), (0, True), (3, True)])
async def test_existing_outputs_validate_arguments(
    descriptor: DeviceDescriptor, channel: object, on: object
) -> None:
    device = LT22222L(descriptor)
    device.async_send_downlink = AsyncMock()
    for command in (device.async_set_relay, device.async_set_digital_output):
        with pytest.raises((TypeError, ValueError)):
            await command(channel, on)  # type: ignore[arg-type]
    device.async_send_downlink.assert_not_awaited()


async def test_mode_change_guard(descriptor: DeviceDescriptor) -> None:
    device = LT22222L(descriptor)
    device.async_send_downlink = AsyncMock()
    now = datetime.now(UTC)
    live = _event(descriptor, 2, now)
    device.handle_event(live)
    await device.async_set_work_mode(4)
    with pytest.raises(RuntimeError, match="pending"):
        await device.async_set_count(1, 1)
    with pytest.raises(RuntimeError, match="pending"):
        await device.async_set_work_mode(1)
    for ignored in (
        _event(descriptor, 4, now - timedelta(seconds=1)),
        _event(descriptor, 2, datetime.now(UTC)),
        replace(live, received_at=datetime.now(UTC), data=bytes(10) + b"\x46"),
        replace(live, received_at=datetime.now(UTC), data=b""),
        replace(
            live,
            received_at=datetime.now(UTC),
            f_port=5,
            data=bytes.fromhex("01ff0160000258"),
        ),
        replace(
            live, received_at=datetime.now(UTC), f_port=3, data=bytes(10) + b"\x44"
        ),
    ):
        device.handle_event(ignored)
        with pytest.raises(RuntimeError, match="pending"):
            await device.async_set_count(1, 1)
    device.handle_event(_event(descriptor, 4, datetime.now(UTC)))
    await device.async_set_count(3, 5)
    assert device.mode == 4
    assert device.voltage_count == 0


async def test_mode_submission_in_flight_and_listener(
    descriptor: DeviceDescriptor,
) -> None:
    device = LT22222L(descriptor)
    entered, finish = asyncio.Event(), asyncio.Event()

    async def send(**kwargs: object) -> None:
        entered.set()
        await finish.wait()

    device.async_send_downlink = AsyncMock(side_effect=send)
    device.handle_event(_event(descriptor, 2, datetime.now(UTC)))
    task = asyncio.create_task(device.async_set_work_mode(4))
    try:
        await entered.wait()
        device.handle_event(_event(descriptor, 4, datetime.now(UTC)))
        with pytest.raises(RuntimeError, match="pending"):
            await device.async_set_count(3, 1)
        finish.set()
        await task
        notified = Mock()
        device.add_update_listener(notified)
        device.handle_event(_event(descriptor, 4, datetime.now(UTC)))
        assert notified.call_count == 1
        device.async_send_downlink = AsyncMock()
        await device.async_set_count(3, 1)
    finally:
        finish.set()
        await task


@pytest.mark.parametrize("error", [RuntimeError, TimeoutError, asyncio.CancelledError])
async def test_uncertain_mode_submission_keeps_guard(
    descriptor: DeviceDescriptor, error: type[BaseException]
) -> None:
    device = LT22222L(descriptor)
    device._send_downlink = AsyncMock(side_effect=error)
    device.handle_event(_event(descriptor, 2, datetime.now(UTC)))
    with pytest.raises(error):
        await device.async_set_work_mode(4)
    with pytest.raises(RuntimeError, match="pending"):
        await device.async_clear_counts()
    device.handle_event(_event(descriptor, 4, datetime.now(UTC)))
    device.async_send_downlink = AsyncMock()
    await device.async_clear_counts()


async def test_local_rejection_and_count_applicability(
    descriptor: DeviceDescriptor,
) -> None:
    device = LT22222L(descriptor)
    device.handle_event(_event(descriptor, 2, datetime.now(UTC)))
    with pytest.raises(DownlinkError):
        await device.async_set_work_mode(4)
    device.async_send_downlink = AsyncMock()
    for channel, count in ((True, 1), (3, 1), (1, True), (1, -1), (1, 2**32)):
        with pytest.raises((TypeError, ValueError, RuntimeError)):
            await device.async_set_count(channel, count)
    device.async_send_downlink.assert_not_awaited()


@pytest.mark.parametrize("old_mode", range(1, 6))
@pytest.mark.parametrize("new_mode", range(1, 6))
def test_all_mode_transitions_clear_incompatible_fields(
    descriptor: DeviceDescriptor, old_mode: int, new_mode: int
) -> None:
    device = LT22222L(descriptor)
    now = datetime.now(UTC)
    for offset, mode in enumerate((old_mode, new_mode)):
        device.handle_event(
            UplinkEvent(
                descriptor=descriptor,
                received_at=now + timedelta(seconds=offset),
                f_port=2,
                data=b"\x00\x01\x00\x02\x00\x03\x00\x04\xff\x00"
                + bytes((0x40 | mode,)),
            )
        )
    assert device.mode == new_mode
    assert (device.digital_inputs[1] is not None) == (new_mode == 1)
    assert (device.voltages[1] is not None) == (new_mode in (1, 5))
    assert (device.currents[1] is not None) == (new_mode in (1, 3, 5))
    assert (device.currents[2] is not None) == (new_mode in (1, 3))
    assert (device.digital_counts[1] is not None) == (new_mode in (2, 3, 4, 5))
    assert (device.digital_counts[2] is not None) == (new_mode == 2)
    assert (device.voltage_count is not None) == (new_mode == 4)


@pytest.mark.parametrize("mode", [2, 3, 4])
def test_count_boundaries(mode: int) -> None:
    payload = bytes.fromhex("ffffffffffffffff2000") + bytes((0x40 | mode,))
    result = LT22222L.decode(2, payload).values
    assert result["digital_count_1"] == 0xFFFFFFFF
    assert result["first_after_join"] is True
    if mode == 2:
        assert result["digital_count_2"] == 0xFFFFFFFF
    if mode == 4:
        assert result["voltage_count"] == 0xFFFFFFFF
    assert (
        LT22222L.decode(2, bytes(6) + b"\xff\xff\x00\x00\x45").values["digital_count_1"]
        == 0xFFFF
    )


@pytest.mark.parametrize("length", list(range(11)) + [12])
def test_io_invalid_length(length: int) -> None:
    with pytest.raises(ValueError):
        LT22222L.decode(2, bytes(length))


async def test_timed_outputs_and_firmware_gates(descriptor: DeviceDescriptor) -> None:
    device = LT22222L(descriptor)
    device.async_send_downlink = AsyncMock()
    assert device.supports_long_latch is None
    assert device.supports_saved_outputs is None
    await device.async_set_digital_output_timed(2, True, True, 2000)
    await device.async_set_relays_timed(True, False, False, 2000)
    with pytest.raises(RuntimeError, match="firmware"):
        await device.async_set_digital_output_timed(1, False, False, 65536)
    with pytest.raises(RuntimeError, match="firmware"):
        await device.async_set_save_interval(30)
    status = _event(descriptor, 1, datetime.now(UTC))
    device.handle_event(replace(status, f_port=5, data=bytes.fromhex("01ff015f000258")))
    assert device.supports_long_latch is False
    with pytest.raises(RuntimeError, match="firmware"):
        await device.async_set_relays_timed(True, False, True, 65536)
    device.handle_event(replace(status, f_port=5, data=bytes.fromhex("01ff0160000258")))
    assert device.supports_long_latch is True
    assert device.supports_saved_outputs is True
    await device.async_set_digital_output_timed(1, False, False, 65536)
    await device.async_set_relays_timed(True, True, True, 65536)
    await device.async_set_save_interval(30)
    assert [
        call.kwargs["data"].hex() for call in device.async_send_downlink.await_args_list
    ] == [
        "a90111011107d0",
        "05001007d0",
        "a90000111100010000",
        "05011100010000",
        "a700001e",
    ]


async def test_command_limits_and_applicability(descriptor: DeviceDescriptor) -> None:
    device = LT22222L(descriptor)
    device.async_send_downlink = AsyncMock()
    event = _event(descriptor, 1, datetime.now(UTC))
    device.handle_event(event)
    await device.async_set_input_trigger(1, 2, 65535)
    with pytest.raises(RuntimeError):
        await device.async_clear_counts()
    with pytest.raises(RuntimeError):
        await device.async_set_voltage_count_threshold(20000, True)
    with pytest.raises(ValueError):
        await device.async_set_trigger_interval(5)
    for value in (True, -1, 65536):
        with pytest.raises((TypeError, ValueError)):
            await device.async_set_analog_trigger_limits(False, value, 0, 0, 0)
    device.handle_event(
        replace(event, received_at=datetime.now(UTC), data=bytes(10) + b"\x44")
    )
    await device.async_set_voltage_count_threshold(20000, False)
    await device.async_set_trigger_interval(6)
    with pytest.raises(ValueError):
        await device.async_set_input_trigger(2, 1, 100)
    with pytest.raises(ValueError):
        await device.async_set_input_trigger(1, 2, 100)
    device.handle_event(
        replace(event, received_at=datetime.now(UTC), data=bytes(10) + b"\x45")
    )
    with pytest.raises(ValueError):
        await device.async_set_count(1, 65536)
    assert [
        call.kwargs["data"].hex() for call in device.async_send_downlink.await_args_list
    ] == ["090102ffff", "a54e2000", "ac0006"]


async def test_existing_output_ack_contract(descriptor: DeviceDescriptor) -> None:
    device = LT22222L(descriptor)
    device.async_send_downlink = AsyncMock()
    await device.async_set_relay(2, True)
    await device.async_set_digital_output(1, False)
    assert [call.kwargs for call in device.async_send_downlink.await_args_list] == [
        {"data": bytes.fromhex("031101"), "f_port": 2, "expires_at": None},
        {"data": bytes.fromhex("02001111"), "f_port": 2, "expires_at": None},
    ]
    assert device.relays == {1: None, 2: None}


async def test_mode_guard_device_isolation_and_listener(
    descriptor: DeviceDescriptor,
) -> None:
    first, second = LT22222L(descriptor), LT22222L(descriptor)
    first.async_send_downlink = AsyncMock()
    second.async_send_downlink = AsyncMock()
    first.handle_event(_event(descriptor, 2, datetime.now(UTC)))
    second.handle_event(_event(descriptor, 2, datetime.now(UTC)))
    await first.async_set_work_mode(4)
    await second.async_set_count(1, 1)
    observed: list[int | None] = []
    first.add_update_listener(lambda: observed.append(first._pending_mode))
    first.handle_event(_event(descriptor, 4, datetime.now(UTC)))
    assert observed == [None]
    await first.async_set_count(3, 1)


@pytest.mark.parametrize("old_mode", range(1, 6))
@pytest.mark.parametrize("new_mode", range(1, 6))
async def test_each_mode_request_requires_fresh_confirmation(
    descriptor: DeviceDescriptor, old_mode: int, new_mode: int
) -> None:
    device = LT22222L(descriptor)
    device.async_send_downlink = AsyncMock()
    device.handle_event(_event(descriptor, old_mode, datetime.now(UTC)))
    await device.async_set_work_mode(new_mode)
    device.async_send_downlink.assert_awaited_once_with(
        data=bytes((0x0A, new_mode)), f_port=2, wait_for_ack=False
    )
    assert device.mode == old_mode
    with pytest.raises(RuntimeError, match="pending"):
        await device.async_set_input_trigger(1, 0, 0)
    device.handle_event(_event(descriptor, new_mode, datetime.now(UTC)))
    await device.async_set_input_trigger(1, 0, 0)
    assert device.mode == new_mode
