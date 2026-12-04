"""LWL02 device model."""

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

    async def async_set_reporting_interval(self, seconds: int) -> None:
        """Queue a keep-alive interval in seconds."""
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
