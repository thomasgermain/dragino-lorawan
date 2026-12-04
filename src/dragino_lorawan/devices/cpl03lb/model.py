"""CPL03LB device model."""

from typing import override

from ...device import VENDOR_ID, DraginoDevice
from ...payload import DecodedPayload
from .decode import decode_cpl03lb


class CPL03LB(DraginoDevice):
    """A single-contact, three-counter, or three-interrupt sensor."""

    identifiers = {
        "chirpstack": (VENDOR_ID, "621f921e-4685-4421-b8a0-b4cc6b5d77b8"),
        "tts": ("dragino", "cpl03-lb"),
    }
    model_name = "CPL03-LB"
    _ports = (2, 5, 6, 7)

    @classmethod
    @override
    def decode(cls, f_port: int, data: bytes) -> DecodedPayload:
        return decode_cpl03lb(f_port, data)

    @property
    def work_mode(self) -> str | None:
        """Reported input mode: cpl01, cpl03, or interrupt."""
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

    async def async_request_device_status(self) -> None:
        """Queue a device-information request for the next receive window."""
        await self.async_send_downlink(data=b"\x26\x01", f_port=2, wait_for_ack=False)
