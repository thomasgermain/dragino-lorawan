"""LSE01 device model."""

from datetime import UTC, datetime
from typing import ClassVar, override

from lorawan_connection import DeviceDescriptor, DownlinkError

from ...device import DraginoDevice
from ...payload import DecodedPayload
from .decode import decode_lse01


class LSE01(DraginoDevice):
    """Soil moisture, temperature, and conductivity sensor."""

    identifiers = {"tts": ("dragino", "lse01")}
    model_name = "LSE01"
    _ports = (2,)
    _RAW_MODE_MIN_FIRMWARE: ClassVar[tuple[int, int, int]] = (1, 2, 1)

    def __init__(self, descriptor: DeviceDescriptor) -> None:
        super().__init__(descriptor)
        self._pending_work_mode: str | None = None
        self._pending_work_mode_since: datetime | None = None

    @classmethod
    @override
    def decode(cls, f_port: int, data: bytes) -> DecodedPayload:
        return decode_lse01(f_port, data)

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
        await self.async_send_downlink(data=data, f_port=2, wait_for_ack=False)

    @property
    def supports_raw_mode(self) -> bool | None:
        """Whether firmware supports changing MOD; unknown if firmware is unknown."""
        return self._supports_firmware(self._RAW_MODE_MIN_FIRMWARE)

    @property
    def work_mode(self) -> str | None:
        """Reported payload mode: calibrated or raw."""
        return self._str("work_mode")

    @property
    def interrupt_flags(self) -> int | None:
        """Raw four-bit digital interrupt flag from the status byte."""
        return self._int("interrupt_flags")

    @property
    def sensor_flag(self) -> bool | None:
        """Whether the sensor-detected flag is set in the status byte."""
        return self._bool("sensor_flag")

    @property
    def soil_dielectric_constant(self) -> float | None:
        """Raw dielectric constant in the MOD=1 report, in tenths."""
        return self._float("soil_dielectric_constant")

    @property
    def raw_soil_moisture(self) -> int | None:
        """Raw soil moisture AD value from a MOD=1 report."""
        return self._int("raw_soil_moisture")

    @property
    def raw_soil_conductivity(self) -> int | None:
        """Raw soil conductivity value from a MOD=1 report."""
        return self._int("raw_soil_conductivity")

    @property
    def soil_moisture(self) -> float | None:
        """Volumetric soil water content in percent."""
        return self._float("soil_moisture")

    @property
    def soil_temperature(self) -> float | None:
        """Soil temperature in degrees Celsius."""
        return self._float("soil_temperature")

    @property
    def soil_conductivity(self) -> int | None:
        """Soil electrical conductivity in µS/cm."""
        return self._int("soil_conductivity")

    @property
    def external_temperature(self) -> float | None:
        """Optional DS18B20 probe temperature in degrees Celsius."""
        return self._float("external_temperature")

    @property
    def battery_voltage(self) -> float | None:
        """Battery voltage in volts."""
        return self._float("battery_voltage")

    @property
    def interrupt(self) -> bool | None:
        """Whether the interrupt pin triggered this uplink."""
        return self._bool("interrupt")

    @property
    def interrupt_at(self) -> datetime | None:
        """Receive time of the latest reading, if the interrupt pin triggered it."""
        return self._value_times.get("interrupt") if self.interrupt else None

    async def async_set_reporting_interval(self, seconds: int) -> None:
        """Set the TDC uplink interval to 1 through 0xFFFFFF seconds."""
        seconds = self._integer(seconds, "Reporting interval", 1, 0xFFFFFF)
        await self._send(b"\x01" + seconds.to_bytes(3, "big"))

    async def async_set_confirmed_uplinks(self, enabled: bool) -> None:
        """Set confirmed uplinks with the LSE01 4-byte CFM payload."""
        if not isinstance(enabled, bool):
            raise TypeError("enabled must be a bool")
        await self._send(bytes.fromhex("050000") + bytes((int(enabled),)))

    async def async_set_work_mode(self, mode: int) -> None:
        """Set MOD 0 calibrated or MOD 1 raw firmware 1.2.1 or newer."""
        mode = self._integer(mode, "Work mode", 0, 1)
        self._require_firmware(self._RAW_MODE_MIN_FIRMWARE)
        if self._pending_work_mode is not None:
            raise RuntimeError("A work mode change is already pending")
        locally_unavailable = self.closed or self._send_downlink is None
        requested = "raw" if mode else "calibrated"
        self._pending_work_mode = requested
        try:
            await self._send(bytes((0x0A, mode)))
        except DownlinkError:
            if locally_unavailable:
                self._pending_work_mode = None
            raise
        finally:
            if self._pending_work_mode is not None:
                self._pending_work_mode_since = datetime.now(UTC)
