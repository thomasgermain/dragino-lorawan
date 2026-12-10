"""Dragino device models for ChirpStack and The Things Stack."""

from lorawan_connection import DeviceCollection

from .device import VENDOR_ID, DraginoDevice
from .devices.contact import ContactDevice
from .devices.cpl03lb import CPL03LB
from .devices.dds45lb import DDS45LB
from .devices.ldds75 import LDDS75
from .devices.lds02 import LDS02
from .devices.lht52 import LHT52
from .devices.lht65 import LHT65
from .devices.lht65n import LHT65N
from .devices.lse01 import LSE01
from .devices.lt22222l import LT22222L
from .devices.lwl02 import LWL02
from .payload import DecodedPayload, Value


class DraginoDevices(DeviceCollection[DraginoDevice]):
    """Discover Dragino devices using official catalog identities."""

    DEVICES = (
        LT22222L,
        LHT65,
        LHT65N,
        LHT52,
        LDS02,
        LWL02,
        CPL03LB,
        LDDS75,
        LSE01,
        DDS45LB,
    )


__all__ = [
    "CPL03LB",
    "DDS45LB",
    "LDDS75",
    "LDS02",
    "LHT52",
    "LHT65",
    "LHT65N",
    "LSE01",
    "LT22222L",
    "LWL02",
    "VENDOR_ID",
    "ContactDevice",
    "DecodedPayload",
    "DraginoDevice",
    "DraginoDevices",
    "Value",
]
