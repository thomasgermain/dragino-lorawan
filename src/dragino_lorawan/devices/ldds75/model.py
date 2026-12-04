"""LDDS75 device model."""

from datetime import datetime
from typing import ClassVar, override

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
    _EXTENDED_PAYLOAD_MIN_FIRMWARE: ClassVar[tuple[int, int, int]] = (1, 1, 4)

    @classmethod
    @override
    def decode(cls, f_port: int, data: bytes) -> DecodedPayload:
        return decode_ldds75(f_port, data)

    def value_received_at(self, name: str) -> datetime | None:
        """Receive time of the last accepted report for a value."""
        return self._value_times.get(name)

    @property
    def supports_extended_payload(self) -> bool | None:
        """Whether reported firmware supports the extended payload."""
        return self._supports_firmware(self._EXTENDED_PAYLOAD_MIN_FIRMWARE)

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

    async def async_set_reporting_interval(self, seconds: int) -> None:
        """Set the reporting interval to 1 through 0xFFFFFF seconds."""
        if isinstance(seconds, bool) or not isinstance(seconds, int):
            raise TypeError("Reporting interval must be an integer")
        if not 1 <= seconds <= 0xFFFFFF:
            raise ValueError("Reporting interval must be between 1 and 16777215")
        await self.async_send_downlink(
            data=b"\x01" + seconds.to_bytes(3, "big"),
            f_port=2,
            wait_for_ack=False,
        )
