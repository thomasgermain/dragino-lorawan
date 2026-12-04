"""LHT52 device model and downlink commands."""

from datetime import datetime
from typing import override

from ...device import DraginoDevice
from ...payload import DecodedPayload
from .decode import decode_lht52


class LHT52(DraginoDevice):
    """Indoor temperature and humidity sensor with an optional DS18B20 probe.

    Commands are queued on FPort 1 and never mutate reported state.
    """

    identifiers = {"tts": ("dragino", "lht52")}
    model_name = "LHT52"
    _ports = (2, 4, 5)

    @classmethod
    @override
    def decode(cls, f_port: int, data: bytes) -> DecodedPayload:
        return decode_lht52(f_port, data)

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
        """Relative humidity in percent."""
        return self._float("humidity")

    @property
    def external_temperature(self) -> float | None:
        """AS-01 probe temperature in degrees Celsius, if available."""
        return self._float("external_temperature")

    @property
    def external_sensor_disconnected(self) -> bool | None:
        """Whether the AS-01 probe is disconnected; unknown for other types."""
        return self._bool("external_sensor_disconnected")

    @property
    def external_sensor_type(self) -> int | None:
        """Raw external sensor selector; 1 identifies an AS-01 probe."""
        return self._int("external_sensor_type")

    @property
    def external_sensor_raw(self) -> int | None:
        """Raw unsigned external-sensor field before interpreting its type."""
        return self._int("external_sensor_raw")

    @property
    def device_time_seconds(self) -> int | None:
        """Raw device Unix time in seconds, including zero for an unset clock."""
        return self._int("device_time_seconds")

    @property
    def external_sensor_id(self) -> str | None:
        """Last reported DS18B20 identifier as 16 hexadecimal digits."""
        return self._str("external_sensor_id", metadata=True)

    @property
    def battery_voltage(self) -> float | None:
        """Battery voltage in volts, from the periodic status report."""
        return self._float("battery_voltage")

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
    def firmware_version(self) -> str | None:
        """Firmware version from the device-status report."""
        return self._str("firmware_version", metadata=True)

    async def _send(self, data: bytes) -> None:
        await self.async_send_downlink(data=data, f_port=1, wait_for_ack=False)

    async def async_request_device_status(self) -> None:
        """Request the LHT52 device-status report with 0x23 01."""
        await self._send(b"\x23\x01")

    async def async_request_external_sensor_id(self) -> None:
        """Request the DS18B20 identifier with 0x23 02."""
        await self._send(b"\x23\x02")

    async def async_set_reporting_interval(self, seconds: int) -> None:
        """Set the periodic reporting interval to 1 through 0xFFFFFF seconds."""
        if isinstance(seconds, bool) or not isinstance(seconds, int):
            raise TypeError("Reporting interval must be an integer")
        if not 1 <= seconds <= 0xFFFFFF:
            raise ValueError("Reporting interval must be between 1 and 16777215")
        await self._send(b"\x01" + seconds.to_bytes(3, "big"))

    async def async_set_confirmed_uplinks(self, enabled: bool) -> None:
        """Enable or disable confirmed sensor uplinks."""
        if not isinstance(enabled, bool):
            raise TypeError("enabled must be a bool")
        await self._send(bytes((0x05, int(enabled))))
