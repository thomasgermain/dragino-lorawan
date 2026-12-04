"""LHT65 device model."""

from typing import ClassVar, override

from ...device import DraginoDevice
from ...payload import DecodedPayload
from .decode import decode_lht65


class LHT65(DraginoDevice):
    """Temperature and humidity sensor with an optional external probe."""

    identifiers = {"tts": ("dragino", "lht65")}
    model_name = "LHT65"
    _ports: ClassVar[tuple[int, ...]] = (2,)

    @classmethod
    @override
    def decode(cls, f_port: int, data: bytes) -> DecodedPayload:
        return decode_lht65(f_port, data)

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
