"""CPL03LB device model and downlink commands."""

from datetime import UTC, datetime
from typing import ClassVar, override

from lorawan_connection import DeviceDescriptor, DownlinkError

from ...device import VENDOR_ID, DraginoDevice
from ...payload import DecodedPayload
from .decode import decode_cpl03lb


class CPL03LB(DraginoDevice):
    """A single-contact, three-counter, interrupt, or people-counting sensor.

    Commands are queued on FPort 2 and never mutate reported state. Commands
    with firmware or work-mode applicability are gated on an observed uplink.
    """

    identifiers = {
        "chirpstack": (VENDOR_ID, "621f921e-4685-4421-b8a0-b4cc6b5d77b8"),
        "tts": ("dragino", "cpl03-lb"),
    }
    model_name = "CPL03-LB"
    _ports = (2, 4, 5, 6, 7, 8)
    _INTERRUPT_MODE_MIN_FIRMWARE: ClassVar[tuple[int, int, int]] = (1, 1, 0)
    _REPORT_ON_CHANGE_MIN_FIRMWARE: ClassVar[tuple[int, int, int]] = (1, 1, 1)
    _PEOPLE_COUNTING_MIN_FIRMWARE: ClassVar[tuple[int, int, int]] = (1, 1, 3)
    _TRIGGER_MIN_FIRMWARE: ClassVar[tuple[int, int, int]] = (1, 1, 3)
    _RANDOM_OFFSET_MIN_FIRMWARE: ClassVar[tuple[int, int, int]] = (1, 1, 4)

    def __init__(self, descriptor: DeviceDescriptor) -> None:
        super().__init__(descriptor)
        self._pending_work_mode: str | None = None
        self._pending_work_mode_since: datetime | None = None

    @classmethod
    @override
    def decode(cls, f_port: int, data: bytes) -> DecodedPayload:
        return decode_cpl03lb(f_port, data)

    @override
    def _apply_payload(self, payload: DecodedPayload, received_at: datetime) -> bool:
        changed = super()._apply_payload(payload, received_at)
        if (
            self._pending_work_mode is not None
            and self._pending_work_mode_since is not None
            and received_at >= self._pending_work_mode_since
            and self._value_times.get("work_mode") == received_at
            and payload.values.get("work_mode") == self._pending_work_mode
        ):
            self._pending_work_mode = None
            self._pending_work_mode_since = None
        return changed

    @staticmethod
    def _integer(value: object, name: str, minimum: int, maximum: int) -> int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"{name} must be an integer")
        if not minimum <= value <= maximum:
            raise ValueError(f"{name} must be between {minimum} and {maximum}")
        return value

    async def _send(self, data: bytes) -> None:
        await self.async_send_downlink(
            data=data,
            f_port=2,
            wait_for_ack=False,
        )

    def _require_work_mode(self, *modes: str) -> str:
        if self._pending_work_mode is not None:
            raise RuntimeError("Command blocked while a work mode change is pending")
        mode = self._str("work_mode")
        if mode is None or mode not in modes:
            observed = "unknown" if mode is None else str(mode)
            raise RuntimeError(
                f"Command requires observed work mode {'/'.join(modes)}; "
                f"observed {observed}"
            )
        return mode

    def value_received_at(self, name: str) -> datetime | None:
        """Receive time of the last accepted report for a value."""
        return self._value_times.get(name)

    def metadata_received_at(self, name: str) -> datetime | None:
        """Receive time of the last accepted report for metadata."""
        return self._metadata_times.get(name)

    @property
    def supports_interrupt_mode(self) -> bool | None:
        """Whether firmware documents interrupt mode; unknown if firmware is unknown."""
        return self._supports_firmware(self._INTERRUPT_MODE_MIN_FIRMWARE)

    @property
    def supports_report_on_change(self) -> bool | None:
        """Whether firmware supports report-on-change; unknown if unknown."""
        return self._supports_firmware(self._REPORT_ON_CHANGE_MIN_FIRMWARE)

    @property
    def supports_people_counting(self) -> bool | None:
        """Whether firmware documents people counting; unknown if unknown."""
        return self._supports_firmware(self._PEOPLE_COUNTING_MIN_FIRMWARE)

    @property
    def work_mode(self) -> str | None:
        """Reported input mode: cpl01, cpl03, interrupt, or people."""
        return self._str("work_mode")

    @property
    def counts_are_cumulative(self) -> bool | None:
        """Whether counters accumulate rather than reset after each uplink."""
        return self._bool("counts_are_cumulative")

    @property
    def contact_open(self) -> bool | None:
        """Single-contact mode: whether the contact is open."""
        return self._bool("contact_open")

    @property
    def alarm(self) -> bool | None:
        """Single-contact mode: whether the open-duration alarm is active."""
        return self._bool("alarm")

    @property
    def pulse_count(self) -> int | None:
        """Single-contact mode: pulse count."""
        return self._int("pulse_count")

    @property
    def last_duration(self) -> int | None:
        """Single-contact mode: duration of the last open event in seconds."""
        return self._int("last_duration")

    @property
    def pa8_count(self) -> int | None:
        """Three-counter mode: PA8 pulse count."""
        return self._int("pa8_count")

    @property
    def pa4_count(self) -> int | None:
        """Three-counter mode: PA4 pulse count."""
        return self._int("pa4_count")

    @property
    def pb15_count(self) -> int | None:
        """Three-counter mode: PB15 pulse count."""
        return self._int("pb15_count")

    @property
    def pa8_to_pa4_count(self) -> int | None:
        """People counting mode: PA8-to-PA4 count."""
        return self._int("pa8_to_pa4_count")

    @property
    def pa4_to_pa8_count(self) -> int | None:
        """People counting mode: PA4-to-PA8 count."""
        return self._int("pa4_to_pa8_count")

    @property
    def device_time_seconds(self) -> int | None:
        """Raw device Unix time in seconds, including zero for an unset clock."""
        return self._int("device_time_seconds")

    @property
    def tdc_interval(self) -> bool | None:
        """Raw periodic-report flag from an applicable live frame."""
        return self._bool("tdc_interval")

    @property
    def calculate_flag(self) -> int | None:
        """Raw three-bit calculation flag from a counter or people frame."""
        return self._int("calculate_flag")

    @property
    def trigger1_mode(self) -> int | None:
        """Raw single-contact trigger-mode bit."""
        return self._int("trigger1_mode")

    @property
    def roc_flags(self) -> int | None:
        """Raw PA8/PA4/PB15 report-on-change bits from 11-byte pulse reports."""
        return self._int("roc_flags")

    @property
    def roc_byte(self) -> int | None:
        """Raw ROC byte, including reserved bits."""
        return self._int("roc_byte")

    @property
    def interrupt_reserved_hex(self) -> str | None:
        """Uninterpreted trailing bytes from an interrupt report, as hex."""
        return self._str("interrupt_reserved_hex")

    @property
    def pa8_triggered(self) -> bool | None:
        """Whether the latest interrupt-mode uplink was triggered by PA8."""
        return self._bool("pa8_triggered")

    @property
    def pa4_triggered(self) -> bool | None:
        """Whether the latest interrupt-mode uplink was triggered by PA4."""
        return self._bool("pa4_triggered")

    @property
    def pb15_triggered(self) -> bool | None:
        """Whether the latest interrupt-mode uplink was triggered by PB15."""
        return self._bool("pb15_triggered")

    @property
    def pa8_open(self) -> bool | None:
        """Interrupt mode: whether the PA8 contact is open."""
        return self._bool("pa8_open")

    @property
    def pa4_open(self) -> bool | None:
        """Interrupt mode: whether the PA4 contact is open."""
        return self._bool("pa4_open")

    @property
    def pb15_open(self) -> bool | None:
        """Interrupt mode: whether the PB15 contact is open."""
        return self._bool("pb15_open")

    @property
    def battery_voltage(self) -> float | None:
        """Battery voltage in volts from the device-status report."""
        return self._float("battery_voltage")

    @property
    def firmware_version(self) -> str | None:
        """Firmware version from the device-status report."""
        return self._str("firmware_version", metadata=True)

    @property
    def sensor_model(self) -> int | None:
        """Raw sensor model identifier from the device-status report."""
        return self._int("sensor_model")

    @property
    def frequency_band(self) -> int | None:
        """Raw frequency-band identifier from the device-status report."""
        return self._int("frequency_band")

    @property
    def sub_band(self) -> int | None:
        """Raw sub-band identifier from the device-status report."""
        return self._int("sub_band")

    @property
    def reporting_interval_seconds(self) -> int | None:
        """Configured interval for total pulse count reports."""
        return self._int("reporting_interval_seconds")

    @property
    def event_reporting_disabled(self) -> bool | None:
        """Whether event-triggered uplinks are disabled."""
        return self._bool("event_reporting_disabled")

    @property
    def timeout_alarm_monitored_open(self) -> bool | None:
        """Whether the timeout alarm monitors the open state."""
        return self._bool("timeout_alarm_monitored_open")

    @property
    def timeout_alarm_seconds(self) -> int | None:
        """Configured timeout before a state alarm, in seconds."""
        return self._int("timeout_alarm_seconds")

    @property
    def timeout_alarm_enabled(self) -> bool | None:
        """Whether a non-zero timeout alarm is configured."""
        seconds = self.timeout_alarm_seconds
        return seconds > 0 if seconds is not None else None

    @property
    def pa8_trigger_selector(self) -> int | None:
        """Raw PA8 trigger selector from the configuration report."""
        return self._int("pa8_trigger_selector")

    @property
    def pa4_trigger_selector(self) -> int | None:
        """Raw PA4 trigger selector from the configuration report."""
        return self._int("pa4_trigger_selector")

    @property
    def pb15_trigger_selector(self) -> int | None:
        """Raw PB15 trigger selector from the configuration report."""
        return self._int("pb15_trigger_selector")

    @property
    def timeout_alarm_repeat_interval_minutes(self) -> int | None:
        """Configured repeat interval after a timeout alarm, in minutes."""
        return self._int("timeout_alarm_repeat_interval_minutes")

    async def async_request_device_status(self) -> None:
        """Request a device-status uplink with 0x26 01."""
        await self._send(b"\x26\x01")

    async def async_request_configuration(self) -> None:
        """Request a sensor-configuration uplink with 0x26 02."""
        await self._send(b"\x26\x02")

    async def async_set_reporting_interval(self, seconds: int) -> None:
        """Set the periodic TDC interval (1 through 0xFFFFFF seconds)."""
        seconds = self._integer(seconds, "Reporting interval", 1, 0xFFFFFF)
        await self._send(b"\x01" + seconds.to_bytes(3, "big"))

    async def async_set_power_output_duration(self, milliseconds: int) -> None:
        """Set the 5 V external-sensor power duration (0 through 65535 ms)."""
        milliseconds = self._integer(milliseconds, "Power output duration", 0, 0xFFFF)
        await self._send(b"\x07" + milliseconds.to_bytes(2, "big"))

    async def async_set_random_time_offset(self, seconds: int) -> None:
        """Set the periodic random offset, in seconds, on firmware 1.1.4+."""
        self._require_firmware(self._RANDOM_OFFSET_MIN_FIRMWARE)
        seconds = self._integer(seconds, "Random time offset", 0, 0xFF)
        await self._send(bytes((0x0F, seconds)))

    async def async_set_event_reporting(self, enabled: bool) -> None:
        """Enable or disable MOD1 event-triggered uplinks."""
        self._require_work_mode("cpl01")
        if not isinstance(enabled, bool):
            raise TypeError("enabled must be a bool")
        await self._send(bytes((0xA7, int(not enabled))))

    async def async_set_timeout_alarm(self, monitored_open: bool, seconds: int) -> None:
        """Configure the MOD1 timeout alarm status and 0 through 65535 seconds."""
        self._require_work_mode("cpl01")
        if not isinstance(monitored_open, bool):
            raise TypeError("monitored_open must be a bool")
        seconds = self._integer(seconds, "Timeout alarm", 0, 0xFFFF)
        await self._send(
            bytes((0xA9, int(monitored_open))) + seconds.to_bytes(2, "big")
        )

    async def async_set_timeout_alarm_repeat_interval(self, minutes: int) -> None:
        """Set the MOD1 repeated timeout-alarm interval (0 through 255 minutes)."""
        self._require_work_mode("cpl01")
        minutes = self._integer(minutes, "Alarm repeat interval", 0, 0xFF)
        await self._send(bytes((0x0C, minutes)))

    async def async_set_count_mode(self, cumulative: bool) -> None:
        """Set cumulative or per-TDC count mode in observed MOD1 or MOD2."""
        self._require_work_mode("cpl01", "cpl03")
        if not isinstance(cumulative, bool):
            raise TypeError("cumulative must be a bool")
        await self._send(bytes((0x0B, int(not cumulative))))

    async def async_set_work_mode(self, mode: int) -> None:
        """Set verified MOD1 or MOD2. MOD3 and MOD4 are intentionally omitted."""
        mode = self._integer(mode, "Work mode", 1, 2)
        if self._pending_work_mode is not None:
            raise RuntimeError("A work mode change is already pending")
        locally_unavailable = self.closed or self._send_downlink is None
        self._pending_work_mode = {1: "cpl01", 2: "cpl03"}[mode]
        try:
            await self._send(bytes((0x0A, mode)))
        except DownlinkError:
            if locally_unavailable:
                self._pending_work_mode = None
            raise
        finally:
            # Submission failures may still have queued the command remotely.
            if self._pending_work_mode is not None:
                self._pending_work_mode_since = datetime.now(UTC)

    async def async_set_calculate_flag(self, flag: int) -> None:
        """Set the MOD2 calculation flag (0 through 7)."""
        self._require_work_mode("cpl03")
        flag = self._integer(flag, "Calculate flag", 0, 7)
        await self._send(bytes((0xA5, flag)))

    async def async_set_time_sync(self, enabled: bool) -> None:
        """Enable or disable LoRaWAN MAC time synchronization."""
        if not isinstance(enabled, bool):
            raise TypeError("enabled must be a bool")
        await self._send(bytes((0x28, int(enabled))))

    async def async_set_count(self, channel: int, count: int) -> None:
        """Set one MOD1 or MOD2 counter (channel 1-3, count 0-0xFFFFFF)."""
        mode = self._require_work_mode("cpl01", "cpl03")
        channel = self._integer(channel, "Counter channel", 1, 3)
        if mode == "cpl01" and channel != 1:
            raise ValueError("MOD1 only supports counter channel 1")
        count = self._integer(count, "Counter value", 0, 0xFFFFFF)
        await self._send(bytes((0xA6, channel)) + count.to_bytes(3, "big"))

    async def async_clear_counts(self) -> None:
        """Clear all CPL03 counter values with the documented 0xA6 01 command."""
        self._require_work_mode("cpl01", "cpl03")
        await self._send(b"\xa6\x01")

    async def async_set_report_on_change(
        self,
        enabled: bool,
        pa8_threshold: int,
        pa4_threshold: int,
        pb15_threshold: int,
    ) -> None:
        """Set MOD2 report-on-change thresholds (firmware 1.1.1 or newer)."""
        self._require_work_mode("cpl03")
        self._require_firmware(self._REPORT_ON_CHANGE_MIN_FIRMWARE)
        if not isinstance(enabled, bool):
            raise TypeError("enabled must be a bool")
        thresholds = (
            pa8_threshold,
            pa4_threshold,
            pb15_threshold,
        )
        values = tuple(
            self._integer(value, "ROC threshold", 0, 0xFFFF) for value in thresholds
        )
        await self._send(
            bytes((0xA8, int(enabled)))
            + values[0].to_bytes(2, "big")
            + values[1].to_bytes(2, "big")
            + values[2].to_bytes(2, "big")
        )

    async def async_set_mod2_trigger(
        self, channel: int, rising: bool, delay_milliseconds: int
    ) -> None:
        """Set one MOD2 count trigger edge and debounce (firmware 1.1.3+)."""
        self._require_work_mode("cpl03")
        self._require_firmware(self._TRIGGER_MIN_FIRMWARE)
        channel = self._integer(channel, "Trigger channel", 1, 3)
        if not isinstance(rising, bool):
            raise TypeError("rising must be a bool")
        delay_milliseconds = self._integer(
            delay_milliseconds, "Trigger delay", 0, 0xFFFF
        )
        await self._send(
            bytes((0xA4, channel, int(rising))) + delay_milliseconds.to_bytes(2, "big")
        )
