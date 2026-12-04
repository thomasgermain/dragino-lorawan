"""LWL02 device model."""

from datetime import datetime
from typing import override

from ...device import VENDOR_ID
from ...payload import DecodedPayload
from ..contact import ContactDevice
from .decode import LWL02_MODE, LWL02_STATUS_MASK, decode_lwl02


class LWL02(ContactDevice):
    """Water leak sensor."""

    identifiers = {
        "tts": ("dragino", "lwl02"),
        "chirpstack": (VENDOR_ID, "b9a99932-c5e0-40fb-a673-85c24640cf7c"),
    }
    model_name = "LWL02"
    mode = LWL02_MODE
    status_mask = LWL02_STATUS_MASK

    @classmethod
    @override
    def decode(cls, f_port: int, data: bytes) -> DecodedPayload:
        return decode_lwl02(f_port, data)

    @override
    def _apply_payload(self, payload: DecodedPayload, received_at: datetime) -> bool:
        # Nine-byte legacy frames expose alarm=None to direct decoder callers.
        if payload.values.get("alarm", False) is None:
            payload = DecodedPayload(
                {key: value for key, value in payload.values.items() if key != "alarm"},
                payload.metadata,
            )
        return super()._apply_payload(payload, received_at)

    def value_received_at(self, name: str) -> datetime | None:
        """Return the receive time of the last accepted value."""
        return self._value_times.get(name)

    @property
    def work_mode(self) -> str | None:
        """Reported live mode: leak or combined."""
        return self._str("work_mode")

    @property
    def door_open(self) -> bool | None:
        """Door contact state in combined mode, otherwise unknown."""
        return self._bool("door_open")

    async def async_set_reporting_interval(self, seconds: int) -> None:
        """Queue a keep-alive interval in seconds."""
        if isinstance(seconds, bool) or not isinstance(seconds, int):
            raise TypeError("Reporting interval must be an integer")
        if not 1 <= seconds <= 0xFFFFFF:
            raise ValueError(
                "Reporting interval must be between 1 and 16777215 seconds"
            )
        await self.async_send_downlink(
            data=b"\x01" + seconds.to_bytes(3, "big"),
            f_port=1,
            wait_for_ack=False,
        )

    async def async_reset_count(self) -> None:
        """Queue a reset of the event count and last leak duration."""
        await self.async_send_downlink(data=b"\xa6\x01", f_port=1, wait_for_ack=False)

    async def async_set_event_reporting(self, enabled: bool) -> None:
        """Enable or disable event-triggered uplinks in observed leak mode."""
        if not isinstance(enabled, bool):
            raise TypeError("enabled must be a bool")
        if self.work_mode != "leak":
            raise RuntimeError("Event reporting requires observed leak mode")
        await self.async_send_downlink(
            data=bytes((0xA7, int(not enabled))), f_port=1, wait_for_ack=False
        )
