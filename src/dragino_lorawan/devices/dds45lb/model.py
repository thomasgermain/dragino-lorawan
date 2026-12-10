"""DDS45-LB device model and downlink commands."""

from datetime import datetime
from typing import override

from ...device import VENDOR_ID, DraginoDevice
from ...payload import DecodedPayload
from .decode import decode_dds45lb


class DDS45LB(DraginoDevice):
    """Ultrasonic distance sensor with an optional DS18B20 temperature probe.

    Commands are queued on FPort 2 and never mutate reported state.
    """

    identifiers = {
        "chirpstack": (VENDOR_ID, "b4f09096-5470-4cc2-a29b-57d52cb981dd"),
        "tts": ("dragino", "dds45-lb"),
    }
    model_name = "DDS45-LB"
    _ports = (2, 5)

    @classmethod
    @override
    def decode(cls, f_port: int, data: bytes) -> DecodedPayload:
        return decode_dds45lb(f_port, data)

    @staticmethod
    def _integer(value: object, name: str, minimum: int, maximum: int) -> int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"{name} must be an integer")
        if not minimum <= value <= maximum:
            raise ValueError(f"{name} must be between {minimum} and {maximum}")
        return value

    async def _send(self, data: bytes) -> None:
        await self.async_send_downlink(data=data, f_port=2, wait_for_ack=False)

    def value_received_at(self, name: str) -> datetime | None:
        """Receive time of the last accepted report for a value."""
        return self._value_times.get(name)

    def metadata_received_at(self, name: str) -> datetime | None:
        """Receive time of the last accepted report for metadata."""
        return self._metadata_times.get(name)

    @property
    def distance(self) -> int | None:
        """Distance in millimetres, or `None` without a valid echo."""
        return self._int("distance")

    @property
    def battery_voltage(self) -> float | None:
        """Battery voltage in volts, from live or device-status reports."""
        return self._float("battery_voltage")

    @property
    def temperature(self) -> float | None:
        """DS18B20 probe temperature in degrees Celsius, as reported."""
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
        """Whether the ultrasonic sensor is connected."""
        return self._bool("sensor_detected")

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

    async def async_request_device_status(self) -> None:
        """Request a device-status uplink with 0x26 01."""
        await self._send(b"\x26\x01")

    async def async_set_reporting_interval(self, seconds: int) -> None:
        """Set the periodic TDC interval (1 through 0xFFFFFF seconds)."""
        seconds = self._integer(seconds, "Reporting interval", 1, 0xFFFFFF)
        await self._send(b"\x01" + seconds.to_bytes(3, "big"))

    async def async_set_interrupt_mode(self, mode: int) -> None:
        """Set the interrupt trigger: 0 off, 1 both edges, 2 falling, 3 rising."""
        mode = self._integer(mode, "Interrupt mode", 0, 3)
        await self._send(bytes((0x06, 0x00, 0x00, mode)))

    async def async_set_time_sync(self, enabled: bool) -> None:
        """Enable or disable LoRaWAN MAC time synchronization (SYNCMOD)."""
        if not isinstance(enabled, bool):
            raise TypeError("enabled must be a bool")
        await self._send(bytes((0x28, int(enabled))))
