"""LHT65N device model."""

from datetime import UTC, datetime
from typing import ClassVar, override

from lorawan_connection import DeviceDescriptor, DownlinkError

from ...device import VENDOR_ID, DraginoDevice
from ...payload import DecodedPayload
from .decode import decode_lht65n


class LHT65N(DraginoDevice):
    """Temperature and humidity sensor with optional external probes."""

    identifiers = {
        "chirpstack": (VENDOR_ID, "f60ee224-4023-4574-8bcc-45e237c4c02b"),
    }
    model_name = "LHT65N"
    _ports = (2, 5, 8)
    _EXTERNAL_MODES_MIN_FIRMWARE: ClassVar[tuple[int, int, int]] = (1, 3, 0)
    _ALARM_CONFIGURATION_MIN_FIRMWARE: ClassVar[tuple[int, int, int]] = (1, 3, 1)
    _PROBE_ID_MIN_FIRMWARE: ClassVar[tuple[int, int, int]] = (1, 5, 6)
    _EXTERNAL_FIELDS: ClassVar[tuple[str, ...]] = (
        "external_temperature",
        "external_humidity",
        "external_sensor_disconnected",
        "external_input",
        "external_interrupt",
        "external_count",
        "external_voltage",
        "illuminance",
        "device_time_seconds",
        "time_sync_ok",
        "time_sync_requested",
    )

    def __init__(self, descriptor: DeviceDescriptor) -> None:
        super().__init__(descriptor)
        self._pending_external_mode: int | None = None
        self._pending_external_mode_since: datetime | None = None

    @classmethod
    @override
    def decode(cls, f_port: int, data: bytes) -> DecodedPayload:
        return decode_lht65n(f_port, data)

    @override
    def _apply_payload(self, payload: DecodedPayload, received_at: datetime) -> bool:
        mode = payload.values.get("external_sensor_type")
        if isinstance(mode, int) and not isinstance(mode, bool):
            previous_time = self._value_times.get("external_sensor_type")
            if previous_time is not None and received_at < previous_time:
                return False
            if mode != self.external_sensor_type:
                payload = DecodedPayload(
                    {
                        **dict.fromkeys(self._EXTERNAL_FIELDS),
                        **payload.values,
                    },
                    payload.metadata,
                )
        changed = super()._apply_payload(payload, received_at)
        if (
            self._pending_external_mode is not None
            and self._pending_external_mode_since is not None
            and received_at >= self._pending_external_mode_since
            and mode == self._pending_external_mode
            and self._value_times.get("external_sensor_type") == received_at
        ):
            self._pending_external_mode = None
            self._pending_external_mode_since = None
        return changed

    def value_received_at(self, name: str) -> datetime | None:
        """Receive time of the last accepted report for a value."""
        return self._value_times.get(name)

    def metadata_received_at(self, name: str) -> datetime | None:
        """Receive time of the last accepted report for metadata."""
        return self._metadata_times.get(name)

    @property
    def temperature(self) -> float | None:
        """Internal temperature in degrees Celsius."""
        return self._float("temperature")

    @property
    def humidity(self) -> float | None:
        """Internal relative humidity in percent."""
        return self._float("humidity")

    @property
    def external_temperature(self) -> float | None:
        """External temperature in degrees Celsius."""
        return self._float("external_temperature")

    @property
    def external_humidity(self) -> float | None:
        """External SHT31 probe relative humidity in percent."""
        return self._float("external_humidity")

    @property
    def battery_voltage(self) -> float | None:
        """Last reported battery voltage in volts."""
        return self._float("battery_voltage")

    @property
    def external_voltage(self) -> float | None:
        """External ADC voltage in volts."""
        return self._float("external_voltage")

    @property
    def illuminance(self) -> float | None:
        """External illuminance in lux."""
        return self._float("illuminance")

    @property
    def external_count(self) -> int | None:
        """Last reported external interrupt count."""
        return self._int("external_count")

    @property
    def external_input(self) -> bool | None:
        """External interrupt input level, not UI contact polarity."""
        return self._bool("external_input")

    @property
    def external_interrupt(self) -> bool | None:
        """Whether the external interrupt triggered this uplink."""
        return self._bool("external_interrupt")

    @property
    def external_sensor_disconnected(self) -> bool | None:
        """Whether a temperature-probe sentinel indicates disconnection."""
        return self._bool("external_sensor_disconnected")

    @property
    def reported_battery_status(self) -> int | None:
        """Reported battery status from 0 (ultra low) to 3 (good)."""
        return self._int("reported_battery_status")

    @property
    def external_sensor_type(self) -> int | None:
        """Raw external sensor selector from the last live report."""
        return self._int("external_sensor_type")

    @property
    def external_status_flags(self) -> int | None:
        """Raw status byte bits 4 and 5 from the live report."""
        return self._int("external_status_flags")

    @property
    def device_time_seconds(self) -> int | None:
        """Raw Unix time in seconds, including zero for an unset clock."""
        return self._int("device_time_seconds")

    @property
    def time_sync_ok(self) -> bool | None:
        """Reported time synchronization flag in timestamp mode."""
        return self._bool("time_sync_ok")

    @property
    def time_sync_requested(self) -> bool | None:
        """Reported time request flag in timestamp mode."""
        return self._bool("time_sync_requested")

    @property
    def sensor_model(self) -> int | None:
        """Raw model identifier from the status report."""
        return self._int("sensor_model")

    @property
    def frequency_band(self) -> int | None:
        """Raw frequency band identifier from the status report."""
        return self._int("frequency_band")

    @property
    def sub_band(self) -> int | None:
        """Reported sub-band, or None for the 0xFF sentinel."""
        return self._int("sub_band")

    @property
    def firmware_version(self) -> str | None:
        """Firmware version from the device-status report."""
        return self._str("firmware_version", metadata=True)

    @property
    def ds18b20_sensor_id(self) -> str | None:
        """Last reported DS18B20 identifier as hexadecimal."""
        return self._str("ds18b20_sensor_id", metadata=True)

    @property
    def sht31_sensor_id(self) -> str | None:
        """Last reported SHT31 identifier as hexadecimal."""
        return self._str("sht31_sensor_id", metadata=True)

    @property
    def tmp117_sensor_id(self) -> str | None:
        """Last reported TMP117 identifier as hexadecimal."""
        return self._str("tmp117_sensor_id", metadata=True)

    @property
    def alarm_mode(self) -> int | None:
        """Alarm mode from a configuration report, independent of probe mode."""
        return self._int("alarm_mode")

    @property
    def alarm_sample_interval_seconds(self) -> int | None:
        """Alarm sampling interval in seconds."""
        return self._int("alarm_sample_interval_seconds")

    @property
    def alarm_low_temperature(self) -> float | None:
        """Threshold alarm lower bound in degrees Celsius."""
        return self._float("alarm_low_temperature")

    @property
    def alarm_high_temperature(self) -> float | None:
        """Threshold alarm upper bound in degrees Celsius."""
        return self._float("alarm_high_temperature")

    @property
    def alarm_fluctuation_degrees(self) -> int | None:
        """Fluctuation alarm threshold in degrees Celsius."""
        return self._int("alarm_fluctuation_degrees")

    @property
    def supports_external_modes(self) -> bool | None:
        """Whether firmware supports TMP117, interrupt and counting modes."""
        return self._supports_firmware(self._EXTERNAL_MODES_MIN_FIRMWARE)

    @property
    def supports_alarm_configuration(self) -> bool | None:
        """Whether firmware supports the documented alarm configuration query."""
        return self._supports_firmware(self._ALARM_CONFIGURATION_MIN_FIRMWARE)

    @property
    def supports_additional_probe_ids(self) -> bool | None:
        """Whether firmware supports SHT31 and TMP117 ID reporting controls."""
        return self._supports_firmware(self._PROBE_ID_MIN_FIRMWARE)

    @staticmethod
    def _integer(value: object, name: str, minimum: int, maximum: int) -> int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"{name} must be an integer")
        if not minimum <= value <= maximum:
            raise ValueError(f"{name} must be between {minimum} and {maximum}")
        return value

    async def _send(self, data: bytes) -> None:
        await self.async_send_downlink(data=data, f_port=2, wait_for_ack=False)

    def _require_external_mode(self, *modes: int) -> None:
        if self._pending_external_mode is not None:
            raise RuntimeError(
                "Command blocked while an external mode change is pending"
            )
        if self.external_sensor_type not in modes:
            raise RuntimeError("Command requires an applicable observed external mode")

    async def async_request_device_status(self) -> None:
        """Queue a device-information request for the next receive window."""
        await self._send(b"\x26\x01")

    async def async_request_alarm_configuration(self) -> None:
        """Request the alarm configuration on firmware 1.3.1 or later."""
        self._require_firmware(self._ALARM_CONFIGURATION_MIN_FIRMWARE)
        await self._send(b"\xa5\xff")

    async def async_set_reporting_interval(self, seconds: int) -> None:
        """Set the reporting interval in seconds (1 through 0xFFFFFF)."""
        seconds = self._integer(seconds, "Reporting interval", 1, 0xFFFFFF)
        await self._send(b"\x01" + seconds.to_bytes(3, "big"))

    async def async_set_time_sync(self, enabled: bool) -> None:
        """Enable or disable LoRaWAN MAC time synchronization."""
        if not isinstance(enabled, bool):
            raise TypeError("enabled must be a bool")
        await self._send(bytes((0x28, int(enabled))))

    async def async_set_confirmed_uplinks(
        self, enabled: bool, max_retries: int, increment_frame_counter: bool
    ) -> None:
        """Configure confirmed uplinks, retries and retry frame-counter behavior."""
        if not isinstance(enabled, bool) or not isinstance(
            increment_frame_counter, bool
        ):
            raise TypeError("enabled and increment_frame_counter must be bools")
        max_retries = self._integer(max_retries, "Maximum retries", 0, 7)
        await self._send(
            bytes((0x05, int(enabled), max_retries, int(increment_frame_counter)))
        )

    async def async_set_external_sensor_mode(
        self, mode: int, parameter: int | None = None
    ) -> None:
        """Set a documented external mode and its mode-specific parameter."""
        mode = self._integer(mode, "External mode", 0, 0xFF)
        if mode in (1, 2, 9):
            if parameter is not None:
                raise ValueError("This external mode takes no parameter")
            data = bytes((0xA2, mode))
        elif mode == 4:
            parameter = self._integer(parameter, "Interrupt edge", 1, 3)
            data = bytes((0xA2, mode, parameter))
        elif mode == 6:
            parameter = self._integer(parameter, "Power duration", 0, 0xFFFF)
            data = bytes((0xA2, mode)) + parameter.to_bytes(2, "big")
        elif mode == 8:
            parameter = self._integer(parameter, "Counting edge", 0, 1)
            data = bytes((0xA2, mode, 1, parameter))
        else:
            raise ValueError("Unsupported external mode")
        if mode in (2, 4, 8):
            self._require_firmware(self._EXTERNAL_MODES_MIN_FIRMWARE)
        if self._pending_external_mode is not None:
            raise RuntimeError("An external mode change is already pending")
        locally_unavailable = self.closed or self._send_downlink is None
        self._pending_external_mode = mode
        try:
            await self._send(data)
        except DownlinkError:
            if locally_unavailable:
                self._pending_external_mode = None
            raise
        finally:
            if self._pending_external_mode is not None:
                self._pending_external_mode_since = datetime.now(UTC)

    async def async_set_count(self, count: int) -> None:
        """Set the mode-8 counter to an unsigned 32-bit value."""
        count = self._integer(count, "Count", 0, 0xFFFFFFFF)
        self._require_external_mode(8)
        self._require_firmware(self._EXTERNAL_MODES_MIN_FIRMWARE)
        await self._send(b"\xa2\x08\x02" + count.to_bytes(4, "big"))

    async def async_set_probe_id_reporting(self, enabled: bool) -> None:
        """Set DS18B20 identifier reporting in external mode 1 or 9."""
        if not isinstance(enabled, bool):
            raise TypeError("enabled must be a bool")
        self._require_external_mode(1, 9)
        await self._send(bytes((0xA8, int(enabled))))

    async def async_set_sht31_id_reporting(self, enabled: bool) -> None:
        """Set SHT31 ID reporting on firmware 1.5.6 or later."""
        if not isinstance(enabled, bool):
            raise TypeError("enabled must be a bool")
        self._require_external_mode(11)
        self._require_firmware(self._PROBE_ID_MIN_FIRMWARE)
        await self._send(bytes((0xA9, 1, int(enabled))))

    async def async_set_tmp117_id_reporting(self, enabled: bool) -> None:
        """Set TMP117 ID reporting on firmware 1.5.6 or later."""
        if not isinstance(enabled, bool):
            raise TypeError("enabled must be a bool")
        self._require_external_mode(2, 10)
        self._require_firmware(self._PROBE_ID_MIN_FIRMWARE)
        await self._send(bytes((0xA9, 2, int(enabled))))
