"""LDDS75 device model."""

from datetime import datetime
from typing import override

from ...device import VENDOR_ID, DraginoDevice
from ...payload import DecodedPayload
from .decode import decode_ldds75


class LDDS75(DraginoDevice):
    """Ultrasonic distance sensor with an optional DS18B20 temperature probe."""

    identifiers = {
        "chirpstack": (VENDOR_ID, "eaaf6138-870f-48d3-b0ec-299350cb88af"),
        "tts": ("dragino", "ldds75"),
    }
    model_name = "LDDS75"
    _ports = (2,)

    @classmethod
    @override
    def decode(cls, f_port: int, data: bytes) -> DecodedPayload:
        return decode_ldds75(f_port, data)

    @property
    def distance(self) -> int | None:
        """Distance in millimetres, or `None` without a valid echo."""
        return self._int("distance")

    @property
    def battery_voltage(self) -> float | None:
        """Battery voltage in volts."""
        return self._float("battery_voltage")

    @property
    def temperature(self) -> float | None:
        """DS18B20 probe temperature in degrees Celsius (firmware v1.1.4+)."""
        return self._float("temperature")

    @property
    def interrupt(self) -> bool | None:
        """Whether the interrupt pin triggered this uplink."""
        return self._bool("interrupt")

    @property
    def interrupt_at(self) -> datetime | None:
        """Receive time of the latest reading, if the interrupt pin triggered it."""
        return self._value_times.get("interrupt") if self.interrupt else None

    @property
    def sensor_detected(self) -> bool | None:
        """Whether the ultrasonic sensor is connected (firmware v1.1.4+)."""
        return self._bool("sensor_detected")
