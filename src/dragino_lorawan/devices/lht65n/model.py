"""LHT65N device model."""

from typing import override

from ...device import VENDOR_ID
from ...payload import DecodedPayload
from ..lht65.model import LHT65
from .decode import decode_lht65n


class LHT65N(LHT65):
    """Successor of the LHT65 with TMP117 and SHT31 probes and status reports."""

    identifiers = {
        "chirpstack": (VENDOR_ID, "f60ee224-4023-4574-8bcc-45e237c4c02b"),
    }
    model_name = "LHT65N"
    _ports = (2, 5)

    @classmethod
    @override
    def decode(cls, f_port: int, data: bytes) -> DecodedPayload:
        return decode_lht65n(f_port, data)

    @property
    def external_humidity(self) -> float | None:
        """External SHT31 probe relative humidity in percent."""
        return self._float("external_humidity")

    @property
    def firmware_version(self) -> str | None:
        """Firmware version from the device-status report."""
        return self._str("firmware_version", metadata=True)

    async def async_request_device_status(self) -> None:
        """Queue a device-information request for the next receive window."""
        await self.async_send_downlink(data=b"\x26\x01", f_port=2, wait_for_ack=False)
