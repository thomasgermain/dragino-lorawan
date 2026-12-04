"""LSE01 device model."""

from datetime import datetime
from typing import override

from ...device import DraginoDevice
from ...payload import DecodedPayload
from .decode import decode_lse01


class LSE01(DraginoDevice):
    """Soil moisture, temperature, and conductivity sensor."""

    identifiers = {"tts": ("dragino", "lse01")}
    model_name = "LSE01"
    _ports = (2,)

    @classmethod
    @override
    def decode(cls, f_port: int, data: bytes) -> DecodedPayload:
        return decode_lse01(f_port, data)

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
