"""LSE01 decoder and downlink command tests."""

import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

from lorawan_connection import DeviceDescriptor, DownlinkError, UplinkEvent
import pytest

from dragino_lorawan import LSE01, DecodedPayload

T0 = datetime(2026, 1, 1, tzinfo=UTC)


def _seconds(seconds: int) -> datetime:
    return T0 + timedelta(seconds=seconds)


def test_lse01_negative_soil_temperature() -> None:
    """Use two's complement; the vendor codecs subtract 0xFFFF and are one off."""
    values = LSE01.decode(2, bytes.fromhex("0d1300d508f7ff9c004e10")).values
    assert values["soil_temperature"] == -1


def test_lse01_raw_mode() -> None:
    """MOD=1 frames carry raw values, so soil readings are cleared."""
    values = LSE01.decode(2, bytes.fromhex("0d1300d5011803e800c890")).values
    assert values["soil_moisture"] is None
    assert values["soil_temperature"] is None
    assert values["soil_conductivity"] is None
    assert values["external_temperature"] == 21.3
    assert values["work_mode"] == "raw"
    assert values["soil_dielectric_constant"] == 28.0
    assert values["raw_soil_moisture"] == 1000
    assert values["raw_soil_conductivity"] == 200
    assert values["interrupt_flags"] == 0
    assert values["sensor_flag"] is True


def test_lse01_calibrated_mode_clears_raw_values() -> None:
    values = LSE01.decode(2, bytes.fromhex("0d1300d508f707a1004e10")).values
    assert values["work_mode"] == "calibrated"
    assert values["soil_moisture"] == 22.95
    assert values["soil_temperature"] == 19.53
    assert values["soil_conductivity"] == 78
    assert values["soil_dielectric_constant"] is None
    assert values["raw_soil_moisture"] is None
    assert values["raw_soil_conductivity"] is None


@pytest.mark.parametrize(
    "payload", ["0d1300d508f707a1004e", "0d1300d508f707a1004e1000"]
)
def test_lse01_invalid_payload(payload: str) -> None:
    """Reject truncated and oversized frames."""
    with pytest.raises(ValueError):
        LSE01.decode(2, bytes.fromhex(payload))


@pytest.mark.parametrize("port", [3, 5])
def test_lse01_other_ports(port: int) -> None:
    """Ignore configuration replies and unknown ports."""
    assert LSE01.decode(port, bytes(11)) == DecodedPayload()


@pytest.mark.asyncio
async def test_lse01_reporting_and_confirmation_commands(
    descriptor: DeviceDescriptor,
) -> None:
    device = LSE01(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]

    await device.async_set_reporting_interval(30)
    await device.async_set_reporting_interval(0xFFFFFF)
    await device.async_set_confirmed_uplinks(False)
    await device.async_set_confirmed_uplinks(True)

    assert [call.kwargs for call in device.async_send_downlink.await_args_list] == [
        {"data": bytes.fromhex("0100001e"), "f_port": 2, "wait_for_ack": False},
        {"data": bytes.fromhex("01ffffff"), "f_port": 2, "wait_for_ack": False},
        {"data": bytes.fromhex("05000000"), "f_port": 2, "wait_for_ack": False},
        {"data": bytes.fromhex("05000001"), "f_port": 2, "wait_for_ack": False},
    ]


@pytest.mark.parametrize("value", [0, -1, 0x1000000, True, 1.0, "30"])
@pytest.mark.asyncio
async def test_lse01_rejects_invalid_reporting_interval(
    descriptor: DeviceDescriptor, value: object
) -> None:
    device = LSE01(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    with pytest.raises((TypeError, ValueError)):
        await device.async_set_reporting_interval(value)  # type: ignore[arg-type]
    device.async_send_downlink.assert_not_awaited()


@pytest.mark.parametrize("enabled", [0, 1, None, "true"])
@pytest.mark.asyncio
async def test_lse01_confirmation_requires_bool(
    descriptor: DeviceDescriptor, enabled: object
) -> None:
    device = LSE01(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    with pytest.raises(TypeError):
        await device.async_set_confirmed_uplinks(enabled)  # type: ignore[arg-type]
    device.async_send_downlink.assert_not_awaited()


@pytest.mark.asyncio
async def test_lse01_raw_mode_command_requires_firmware(
    descriptor: DeviceDescriptor,
) -> None:
    device = LSE01(descriptor)
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]

    assert device.supports_raw_mode is None
    with pytest.raises(RuntimeError, match="recognized firmware"):
        await device.async_set_work_mode(1)

    device.metadata["firmware_version"] = "1.2.0"
    assert device.supports_raw_mode is False
    with pytest.raises(RuntimeError, match="1.2.1"):
        await device.async_set_work_mode(1)

    device.metadata["firmware_version"] = "1.2.1"
    assert device.supports_raw_mode is True
    await device.async_set_work_mode(1)
    device.async_send_downlink.assert_awaited_once_with(
        data=b"\x0a\x01",
        f_port=2,
        wait_for_ack=False,
    )


@pytest.mark.parametrize("mode", [-1, 2, True, 1.0, "raw"])
@pytest.mark.asyncio
async def test_lse01_rejects_invalid_work_mode(
    descriptor: DeviceDescriptor, mode: object
) -> None:
    device = LSE01(descriptor)
    device.metadata["firmware_version"] = "1.2.1"
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]
    with pytest.raises((TypeError, ValueError)):
        await device.async_set_work_mode(mode)  # type: ignore[arg-type]
    device.async_send_downlink.assert_not_awaited()


@pytest.mark.asyncio
async def test_lse01_mode_guard_releases_only_on_matching_live_frame(
    descriptor: DeviceDescriptor,
) -> None:
    device = LSE01(descriptor)
    device.metadata["firmware_version"] = "1.2.1"
    device.async_send_downlink = AsyncMock()  # type: ignore[method-assign]

    await device.async_set_work_mode(1)
    await device.async_set_reporting_interval(60)
    with pytest.raises(RuntimeError, match="pending"):
        await device.async_set_work_mode(0)

    old_mode = UplinkEvent(
        descriptor=descriptor,
        received_at=_seconds(1),
        f_port=2,
        data=bytes.fromhex("0d1300d508f707a1004e10"),
    )
    device.handle_event(old_mode)
    await device.async_set_reporting_interval(60)

    matching = replace(
        old_mode,
        received_at=_seconds(2),
        data=bytes.fromhex("0d1300d5011803e800c890"),
    )
    device.handle_event(matching)
    await device.async_set_reporting_interval(60)


@pytest.mark.asyncio
async def test_lse01_mode_guard_uncertain_and_local_failures(
    descriptor: DeviceDescriptor,
) -> None:
    device = LSE01(descriptor)
    device.metadata["firmware_version"] = "1.2.1"

    device.async_send_downlink = AsyncMock(side_effect=DownlinkError("No sender"))
    with pytest.raises(DownlinkError):
        await device.async_set_work_mode(1)
    assert device.async_send_downlink.await_count == 1
    device.async_send_downlink.side_effect = None
    await device.async_set_reporting_interval(60)

    uncertain = LSE01(descriptor)
    uncertain.metadata["firmware_version"] = "1.2.1"
    uncertain.async_send_downlink = AsyncMock(side_effect=asyncio.CancelledError())
    with pytest.raises(asyncio.CancelledError):
        await uncertain.async_set_work_mode(1)
    uncertain.async_send_downlink.side_effect = None
    await uncertain.async_set_reporting_interval(60)
