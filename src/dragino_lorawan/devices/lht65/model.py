"""LHT65 device model."""

from datetime import UTC, datetime
from typing import ClassVar, override

from lorawan_connection import DeviceDescriptor, DownlinkError

from ...device import DraginoDevice
from ...payload import DecodedPayload
from .decode import decode_lht65

type _FirmwareVersion = tuple[int, int, int]


class LHT65(DraginoDevice):
    """Temperature and humidity sensor with an optional external probe."""

    identifiers = {"tts": ("dragino", "lht65")}
    model_name = "LHT65"
    _ports: ClassVar[tuple[int, ...]] = (2,)
    _EXTERNAL_MODES_MIN_FIRMWARE: ClassVar[_FirmwareVersion] = (1, 7, 0)
    _EXTENDED_MODES_MIN_FIRMWARE: ClassVar[_FirmwareVersion] = (1, 8, 0)

    def __init__(self, descriptor: DeviceDescriptor) -> None:
        super().__init__(descriptor)
        self._observed_firmware_floor: _FirmwareVersion | None = None
        self._pending_external_mode: int | None = None
        self._pending_external_mode_since: datetime | None = None

    @classmethod
    @override
    def decode(cls, f_port: int, data: bytes) -> DecodedPayload:
        return decode_lht65(f_port, data)

    @override
    def _apply_payload(self, payload: DecodedPayload, received_at: datetime) -> bool:
        mode = payload.values.get("external_sensor_mode")
        floor = (
            self._EXTENDED_MODES_MIN_FIRMWARE
            if mode in (8, 9)
            else self._EXTERNAL_MODES_MIN_FIRMWARE
            if mode in (4, 5, 6, 7)
            else None
        )
        if floor is not None and (
            self._observed_firmware_floor is None
            or floor > self._observed_firmware_floor
        ):
            self._observed_firmware_floor = floor
        changed = super()._apply_payload(payload, received_at)
        if (
            self._pending_external_mode is not None
            and self._pending_external_mode_since is not None
            and received_at >= self._pending_external_mode_since
            and self._value_times.get("external_sensor_mode") == received_at
            and mode == self._pending_external_mode
        ):
            self._pending_external_mode = None
            self._pending_external_mode_since = None
        return changed

    def _supports_observed(self, minimum: _FirmwareVersion) -> bool | None:
        floor = self._observed_firmware_floor
        return True if floor is not None and floor >= minimum else None

    @property
    def temperature(self) -> float | None:
        """Internal temperature in degrees Celsius."""
        return self._float("temperature")

    @property
    def humidity(self) -> float | None:
        """Relative humidity in percent."""
        return self._float("humidity")

    @property
    def external_temperature(self) -> float | None:
        """External probe temperature in degrees Celsius."""
        return self._float("external_temperature")

    @property
    def battery_voltage(self) -> float | None:
        """Battery voltage in volts."""
        return self._float("battery_voltage")

    @property
    def external_voltage(self) -> float | None:
        """External ADC voltage in volts."""
        return self._float("external_voltage")

    @property
    def illuminance(self) -> float | None:
        """External light sensor illuminance in lux."""
        return self._float("illuminance")

    @property
    def external_count(self) -> int | None:
        """External interrupt count."""
        return self._int("external_count")

    @property
    def external_input(self) -> bool | None:
        """External interrupt pin level."""
        return self._bool("external_input")

    @property
    def external_interrupt(self) -> bool | None:
        """Whether the external interrupt triggered this uplink."""
        return self._bool("external_interrupt")

    @property
    def external_sensor_disconnected(self) -> bool | None:
        """Whether the external probe is disconnected."""
        return self._bool("external_sensor_disconnected")

    @property
    def reported_battery_status(self) -> int | None:
        """Vendor battery status, from 0 (ultra low) to 3 (good)."""
        return self._int("reported_battery_status")

    @property
    def external_sensor_mode(self) -> int | None:
        """Raw external sensor selector from an LHT65 live reading."""
        return self._int("external_sensor_mode")

    @property
    def device_time_seconds(self) -> int | None:
        """Raw Unix time in seconds in timestamp mode; zero denotes unset."""
        return self._int("device_time_seconds")

    @property
    def time_sync_succeeded(self) -> bool | None:
        """Timestamp-mode time synchronization flag."""
        return self._bool("time_sync_succeeded")

    @property
    def time_sync_requested(self) -> bool | None:
        """Timestamp-mode time synchronization request flag."""
        return self._bool("time_sync_requested")

    @property
    def supports_external_modes(self) -> bool | None:
        """Whether a live mode 4-9 frame proved firmware 1.7 external modes."""
        return self._supports_observed(self._EXTERNAL_MODES_MIN_FIRMWARE)

    @property
    def supports_extended_external_modes(self) -> bool | None:
        """Whether a live mode 8 or 9 frame proved firmware 1.8 modes."""
        return self._supports_observed(self._EXTENDED_MODES_MIN_FIRMWARE)

    @staticmethod
    def _integer(value: object, name: str, minimum: int, maximum: int) -> int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"{name} must be an integer")
        if not minimum <= value <= maximum:
            raise ValueError(f"{name} must be between {minimum} and {maximum}")
        return value

    async def _send(self, data: bytes) -> None:
        await self.async_send_downlink(data=data, f_port=2, wait_for_ack=False)

    async def async_set_reporting_interval(self, seconds: int) -> None:
        """Queue a periodic reporting interval of 1 through 0xFFFFFF seconds."""
        seconds = self._integer(seconds, "Reporting interval", 1, 0xFFFFFF)
        await self._send(b"\x01" + seconds.to_bytes(3, "big"))

    async def async_set_external_sensor_mode(
        self, mode: int, parameter: int | None = None
    ) -> None:
        """Queue external mode 1, 4, 5, 6, 8 or 9 with its documented parameter.

        Mode 4 takes interrupt edge 1-3, mode 6 the ADC power duration in
        milliseconds and mode 8 counting edge 0 (falling) or 1 (rising).
        """
        mode = self._integer(mode, "External mode", 0, 0xFF)
        if mode in (1, 5, 9):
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
        if mode in (8, 9):
            required = self.supports_extended_external_modes
        elif mode != 1:
            required = self.supports_external_modes
        else:
            required = True
        if not required:
            raise RuntimeError(
                "External mode requires firmware proven by an observed live mode"
            )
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
        """Queue a new two-byte count while external mode 7 is reported."""
        count = self._integer(count, "Count", 0, 0xFFFF)
        if self._pending_external_mode is not None:
            raise RuntimeError(
                "Command blocked while an external mode change is pending"
            )
        if self.external_sensor_mode != 7:
            raise RuntimeError("Count requires observed external mode 7")
        await self._send(b"\xa2\x07\x02" + count.to_bytes(2, "big"))
