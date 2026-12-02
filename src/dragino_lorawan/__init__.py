"""Dragino device models for ChirpStack and The Things Stack."""

from lorawan_connection import DeviceCollection

from .device import DraginoDevice
from .models import (
    CPL03LB,
    LDDS75,
    LDS02,
    LHT52,
    LHT65,
    LHT65N,
    LSE01,
    LT22222,
    LWL02,
    VENDOR_ID,
    ContactDevice,
)
from .payload import DecodedPayload, Value


class DraginoDevices(DeviceCollection[DraginoDevice]):
    """Discover Dragino devices using official catalog identities."""

    DEVICES = (LT22222, LHT65, LHT65N, LHT52, LDS02, LWL02, CPL03LB, LDDS75, LSE01)


__all__ = [
    "CPL03LB",
    "LDDS75",
    "LDS02",
    "LHT52",
    "LHT65",
    "LHT65N",
    "LSE01",
    "LT22222",
    "LWL02",
    "VENDOR_ID",
    "ContactDevice",
    "DecodedPayload",
    "DraginoDevice",
    "DraginoDevices",
    "Value",
]
