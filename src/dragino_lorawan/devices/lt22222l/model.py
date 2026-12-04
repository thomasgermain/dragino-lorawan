"""LT22222-L device model."""

from datetime import UTC, datetime
from typing import ClassVar, override

from lorawan_connection import DeviceDescriptor, DownlinkError

from ...device import VENDOR_ID, DraginoDevice
from ...payload import DecodedPayload
from .decode import CHANNELS, decode_lt22222l


class LT22222L(DraginoDevice):
    """Two-relay, two-output I/O controller with analog and digital inputs."""

    identifiers = {
        "chirpstack": (VENDOR_ID, "cb0a7bef-eaa0-4c61-a0b6-ce33e6ecbc4f"),
        "tts": ("dragino", "lt22222-l"),
    }
    model_name = "LT22222-L"
    _ports = (2, 5)
    _LONG_LATCH_MIN_FIRMWARE: ClassVar[tuple[int, int, int]] = (1, 6, 0)
    _SAVE_OUTPUT_MIN_FIRMWARE: ClassVar[tuple[int, int, int]] = (1, 6, 0)

    def __init__(self, descriptor: DeviceDescriptor) -> None:
        super().__init__(descriptor)
        self._pending_mode: int | None = None
        self._pending_mode_since: datetime | None = None

    @classmethod
    @override
    def decode(cls, f_port: int, data: bytes) -> DecodedPayload:
        return decode_lt22222l(f_port, data)

    @override
    def _apply_payload(self, payload: DecodedPayload, received_at: datetime) -> bool:
        changed = super()._apply_payload(payload, received_at)
        if (
            self._pending_mode is not None
            and self._pending_mode_since is not None
            and received_at >= self._pending_mode_since
            and self._value_times.get("mode") == received_at
            and payload.values.get("mode") == self._pending_mode
        ):
            self._pending_mode = None
            self._pending_mode_since = None
        return changed

    @staticmethod
    def _integer(value: object, name: str, minimum: int, maximum: int) -> int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"{name} must be an integer")
        if not minimum <= value <= maximum:
            raise ValueError(f"{name} must be between {minimum} and {maximum}")
        return value

    @staticmethod
    def _boolean(value: object, name: str) -> bool:
        if not isinstance(value, bool):
            raise TypeError(f"{name} must be a bool")
        return value

    async def _send(self, data: bytes) -> None:
        await self.async_send_downlink(data=data, f_port=2, wait_for_ack=False)

    def _require_mode(self, *modes: int) -> int:
        if self._pending_mode is not None:
            raise RuntimeError("Command blocked while a work mode change is pending")
        mode = self.mode
        if mode not in modes:
            raise RuntimeError(
                f"Command requires observed mode {modes}; observed {mode}"
            )
        assert mode is not None
        return mode

    def value_received_at(self, name: str) -> datetime | None:
        """Receive time of the last accepted value."""
        return self._value_times.get(name)

    def metadata_received_at(self, name: str) -> datetime | None:
        """Receive time of the last accepted metadata field."""
        return self._metadata_times.get(name)

    @property
    def mode(self) -> int | None:
        """Reported work mode, from 1 to 5."""
        return self._int("mode")

    @property
    def relays(self) -> dict[int, bool | None]:
        """Relay states by channel."""
        return {channel: self._bool(f"relay_{channel}") for channel in CHANNELS}

    @property
    def digital_outputs(self) -> dict[int, bool | None]:
        """Active-low digital output states by channel."""
        return {
            channel: self._bool(f"digital_output_{channel}") for channel in CHANNELS
        }

    @property
    def digital_inputs(self) -> dict[int, bool | None]:
        """Digital input levels by channel, reported in mode 1."""
        return {channel: self._bool(f"digital_input_{channel}") for channel in CHANNELS}

    @property
    def voltages(self) -> dict[int, float | None]:
        """Analog input voltages in volts by channel."""
        return {channel: self._float(f"voltage_{channel}") for channel in CHANNELS}

    @property
    def currents(self) -> dict[int, float | None]:
        """Analog input currents in milliamperes by channel."""
        return {channel: self._float(f"current_{channel}") for channel in CHANNELS}

    @property
    def digital_counts(self) -> dict[int, int | None]:
        """Digital input pulse counts by channel."""
        return {channel: self._int(f"digital_count_{channel}") for channel in CHANNELS}

    @property
    def voltage_count(self) -> int | None:
        """Analog-voltage-triggered count, reported in mode 4."""
        return self._int("voltage_count")

    @property
    def firmware_version(self) -> str | None:
        """Firmware version from the device-status report."""
        return self._str("firmware_version", metadata=True)

    @property
    def frequency_band(self) -> int | None:
        """Frequency-band selector reported by the device."""
        return self._int("frequency_band")

    @property
    def sub_band(self) -> int | None:
        """Sub-band selector, or None when absent or reported as 0xFF."""
        return self._int("sub_band")

    @property
    def reporting_interval_seconds(self) -> int | None:
        """Reporting interval in seconds from a status report."""
        return self._int("reporting_interval_seconds")

    @property
    def first_after_join(self) -> bool | None:
        """Whether a counting-mode report is the first after joining."""
        return self._bool("first_after_join")

    @property
    def trigger_mode_enabled(self) -> bool | None:
        """Whether supplemental trigger mode was reported enabled."""
        return self._bool("trigger_mode_enabled")

    @property
    def analog_trigger_enabled_flags(self) -> int | None:
        """Configured analog trigger bits, in the device's original bit order."""
        return self._int("analog_trigger_enabled_flags")

    @property
    def analog_trigger_occurrence_flags(self) -> int | None:
        """Analog trigger occurrence bits from the latest trigger report."""
        return self._int("analog_trigger_occurrence_flags")

    @property
    def digital_trigger_enabled_flags(self) -> int | None:
        """Configured DI1/DI2 trigger bits, at bit positions 0 and 1."""
        return self._int("digital_trigger_enabled_flags")

    @property
    def digital_trigger_occurrence_flags(self) -> int | None:
        """DI1/DI2 trigger occurrence bits, at bit positions 0 and 1."""
        return self._int("digital_trigger_occurrence_flags")

    @property
    def supports_long_latch(self) -> bool | None:
        """Whether four-byte output latch durations are supported."""
        return self._supports_firmware(self._LONG_LATCH_MIN_FIRMWARE)

    @property
    def supports_saved_outputs(self) -> bool | None:
        """Whether the firmware supports saving relay output state."""
        return self._supports_firmware(self._SAVE_OUTPUT_MIN_FIRMWARE)

    def _latch_duration(self, milliseconds: int) -> bytes:
        milliseconds = self._integer(milliseconds, "Duration", 0, 0xFFFFFFFF)
        width = 2
        if milliseconds > 0xFFFF:
            self._require_firmware(self._LONG_LATCH_MIN_FIRMWARE)
            width = 4
        return milliseconds.to_bytes(width, "big")

    async def async_set_relay(
        self, channel: int, on: bool, *, expires_at: datetime | None = None
    ) -> None:
        """Set a relay and wait for acknowledgement."""
        channel = self._integer(channel, "Relay channel", 1, 2)
        self._boolean(on, "on")
        states = [0x11, 0x11]
        states[channel - 1] = int(on)
        await self.async_send_downlink(
            data=bytes((0x03, *states)),
            f_port=2,
            expires_at=expires_at,
        )

    async def async_set_digital_output(
        self, channel: int, on: bool, *, expires_at: datetime | None = None
    ) -> None:
        """Enable an active-low output and await its command acknowledgement."""
        channel = self._integer(channel, "Digital output channel", 1, 2)
        self._boolean(on, "on")
        # The protocol includes DO3 even though this model has no third output.
        states = [0x11, 0x11, 0x11]
        states[channel - 1] = int(on)
        await self.async_send_downlink(
            data=bytes((0x02, *states)),
            f_port=2,
            expires_at=expires_at,
        )

    async def async_request_device_status(self) -> None:
        """Request firmware, band, sub-band and TDC."""
        await self._send(b"\x26\x01")

    async def async_request_live_data(self) -> None:
        """Request a normal I/O report."""
        await self._send(b"\x08\xff")

    async def async_request_trigger_settings(self) -> None:
        """Request a supplemental trigger report."""
        await self._send(b"\xab\x06")

    async def async_set_reporting_interval(self, seconds: int) -> None:
        """Set the reporting interval in seconds."""
        seconds = self._integer(seconds, "Reporting interval", 1, 0xFFFFFF)
        await self._send(b"\x01" + seconds.to_bytes(3, "big"))

    async def async_set_work_mode(self, mode: int) -> None:
        """Request normal work mode 1 through 5."""
        mode = self._integer(mode, "Work mode", 1, 5)
        if self._pending_mode is not None:
            raise RuntimeError("A work mode change is already pending")
        locally_unavailable = self.closed or self._send_downlink is None
        self._pending_mode = mode
        try:
            await self._send(bytes((0x0A, mode)))
        except DownlinkError:
            if locally_unavailable:
                self._pending_mode = None
            raise
        finally:
            if self._pending_mode is not None:
                self._pending_mode_since = datetime.now(UTC)

    async def async_set_trigger_mode(self, enabled: bool) -> None:
        """Enable or disable supplemental trigger mode."""
        self._boolean(enabled, "enabled")
        await self._send(bytes((0x0A, 0x06, int(enabled))))

    async def async_set_digital_triggers(self, di1: bool, di2: bool) -> None:
        """Set DI1 and DI2 supplemental trigger enablement."""
        self._boolean(di1, "di1")
        self._boolean(di2, "di2")
        await self._send(bytes((0xAA, 0x02, int(di1), int(di2))))

    async def async_set_input_trigger(
        self, channel: int, edge: int, duration_milliseconds: int
    ) -> None:
        """Configure DI trigger edge and minimum signal duration."""
        channel = self._integer(channel, "Input channel", 1, 2)
        edge = self._integer(edge, "Edge", 0, 2)
        duration_milliseconds = self._integer(
            duration_milliseconds, "Duration", 0, 0xFFFF
        )
        mode = self._require_mode(1, 2, 3, 4, 5)
        if edge == 2 and mode != 1:
            raise ValueError("Both-edge triggering is only documented for mode 1")
        if channel == 2 and mode not in (1, 2):
            raise ValueError("DI2 triggering is not documented in this mode")
        await self._send(
            bytes((0x09, channel, edge)) + duration_milliseconds.to_bytes(2, "big")
        )

    async def async_set_analog_trigger_limits(
        self, current: bool, low1: int, high1: int, low2: int, high2: int
    ) -> None:
        """Set analog limits in mV or microamperes; zero disables a limit."""
        self._boolean(current, "current")
        limits = [
            self._integer(value, "Trigger limit", 0, 0xFFFF)
            for value in (low1, high1, low2, high2)
        ]
        await self._send(
            bytes((0xAA, int(current)))
            + b"".join(value.to_bytes(2, "big") for value in limits)
        )

    async def async_set_trigger_interval(self, minutes: int) -> None:
        """Set the analog trigger minimum interval in minutes."""
        minutes = self._integer(minutes, "Trigger interval", 6, 0xFFFF)
        await self._send(b"\xac" + minutes.to_bytes(2, "big"))

    async def async_set_voltage_count_threshold(
        self, millivolts: int, above: bool
    ) -> None:
        """Set the MOD4 AVI1 counting threshold and comparison direction."""
        millivolts = self._integer(millivolts, "Voltage threshold", 0, 0xFFFF)
        self._boolean(above, "above")
        self._require_mode(4)
        await self._send(b"\xa5" + millivolts.to_bytes(2, "big") + bytes((int(above),)))

    async def async_set_count(self, channel: int, count: int) -> None:
        """Set DI count 1/2 or AVI1 count 3, where applicable."""
        channel = self._integer(channel, "Counter", 1, 3)
        count = self._integer(count, "Count", 0, 0xFFFFFFFF)
        mode = self._require_mode(2, 3, 4, 5)
        if (channel == 2 and mode != 2) or (channel == 3 and mode != 4):
            raise ValueError("Counter is unavailable in the observed mode")
        if mode == 5 and count > 0xFFFF:
            raise ValueError("Mode 5 count must fit its 16-bit report")
        await self._send(bytes((0xA8, channel)) + count.to_bytes(4, "big"))

    async def async_clear_counts(self) -> None:
        """Clear counts in the observed counting mode."""
        self._require_mode(2, 3, 4, 5)
        await self._send(b"\xa6\x01")

    async def async_set_save_interval(self, seconds: int) -> None:
        """Set the counter and output state flash-save interval in seconds."""
        seconds = self._integer(seconds, "Save interval", 30, 0xFFFFFF)
        self._require_firmware(self._SAVE_OUTPUT_MIN_FIRMWARE)
        await self._send(b"\xa7" + seconds.to_bytes(3, "big"))

    async def async_set_digital_output_timed(
        self, channel: int, on: bool, revert: bool, milliseconds: int
    ) -> None:
        """Set an output temporarily, reverting or inverting after the duration."""
        channel = self._integer(channel, "Digital output channel", 1, 2)
        self._boolean(on, "on")
        self._boolean(revert, "revert")
        duration = self._latch_duration(milliseconds)
        states = [0x11, 0x11, 0x11]
        states[channel - 1] = int(on)
        await self._send(bytes((0xA9, int(revert), *states)) + duration)

    async def async_set_relays_timed(
        self, relay1: bool, relay2: bool, revert: bool, milliseconds: int
    ) -> None:
        """Set both relays temporarily, then revert or invert their states."""
        self._boolean(relay1, "relay1")
        self._boolean(relay2, "relay2")
        self._boolean(revert, "revert")
        duration = self._latch_duration(milliseconds)
        states = (int(relay1) << 4) | int(relay2)
        await self._send(bytes((0x05, int(revert), states)) + duration)
