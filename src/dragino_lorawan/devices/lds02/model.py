"""LDS02 device model."""

from datetime import datetime
from typing import ClassVar, override

from ...device import VENDOR_ID
from ...payload import DecodedPayload
from ..contact import ContactDevice
from .decode import LDS02_MODE, LDS02_STATUS_MASK, decode_lds02


class LDS02(ContactDevice):
    """Door sensor with optional EDC reports."""

    identifiers = {
        "tts": ("dragino", "lds02"),
        "chirpstack": (VENDOR_ID, "55deef19-c13c-4b69-a10d-2e89f6398a02"),
    }
    model_name = "LDS02"
    # ContactDevice infers a one-port tuple, unlike DraginoDevice's port contract.
    _ports = (7, 10)  # type: ignore[assignment]
    _EDC_MIN_FIRMWARE: ClassVar[tuple[int, int, int]] = (1, 8, 2)
    mode = LDS02_MODE
    status_mask = LDS02_STATUS_MASK

    @classmethod
    @override
    def decode(cls, f_port: int, data: bytes) -> DecodedPayload:
        return decode_lds02(f_port, data)

    def value_received_at(self, name: str) -> datetime | None:
        """Return the receive time of the last accepted value."""
        return self._value_times.get(name)

    @property
    def work_mode(self) -> str | None:
        """Reported contact mode: door or combined."""
        return self._str("work_mode")

    @property
    def water_leak(self) -> bool | None:
        """Water-leak state in combined mode, otherwise unknown."""
        return self._bool("water_leak")

    @property
    def edc_count_mode(self) -> str | None:
        """Count selector in the last EDC report: open or close."""
        return self._str("edc_count_mode")

    @property
    def edc_count(self) -> int | None:
        """Device-reported count for the last EDC report's selector."""
        return self._int("edc_count")

    @property
    def supports_edc(self) -> bool | None:
        """Whether reported firmware supports EDC; unknown without firmware."""
        return self._supports_firmware(self._EDC_MIN_FIRMWARE)

    def _require_door_mode(self) -> None:
        if self.work_mode != "door":
            raise RuntimeError("Command requires observed door mode")

    @staticmethod
    def _integer(value: object, name: str, minimum: int, maximum: int) -> int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"{name} must be an integer")
        if not minimum <= value <= maximum:
            raise ValueError(f"{name} must be between {minimum} and {maximum}")
        return value

    async def _send(self, data: bytes) -> None:
        await self.async_send_downlink(data=data, f_port=1, wait_for_ack=False)

    async def async_set_reporting_interval(self, seconds: int) -> None:
        """Set the keep-alive interval from 1 through 16777215 seconds."""
        seconds = self._integer(seconds, "Reporting interval", 1, 0xFFFFFF)
        await self._send(b"\x01" + seconds.to_bytes(3, "big"))

    async def async_reset_count(self) -> None:
        """Reset the door event count and last opening duration."""
        self._require_door_mode()
        await self._send(b"\xa6\x01")

    async def async_set_event_reporting(self, enabled: bool) -> None:
        """Enable or disable door open/close event-triggered uplinks."""
        if not isinstance(enabled, bool):
            raise TypeError("enabled must be a bool")
        self._require_door_mode()
        await self._send(bytes((0xA7, int(not enabled))))

    async def async_set_open_timeout_alarm(self, seconds: int) -> None:
        """Set an open-door timeout in seconds, or zero to disable it."""
        seconds = self._integer(seconds, "Timeout", 0, 0xFFFF)
        self._require_door_mode()
        await self._send(bytes((0xA9, int(seconds > 0))) + seconds.to_bytes(2, "big"))
