"""LDS02 device model."""

from typing import override

from ...device import VENDOR_ID
from ...payload import DecodedPayload
from ..contact import ContactDevice
from .decode import LDS02_MODE, LDS02_STATUS_MASK, decode_lds02


class LDS02(ContactDevice):
    """Door sensor."""

    identifiers = {
        "tts": ("dragino", "lds02"),
        "chirpstack": (VENDOR_ID, "55deef19-c13c-4b69-a10d-2e89f6398a02"),
    }
    model_name = "LDS02"
    mode = LDS02_MODE
    status_mask = LDS02_STATUS_MASK

    @classmethod
    @override
    def decode(cls, f_port: int, data: bytes) -> DecodedPayload:
        return decode_lds02(f_port, data)
