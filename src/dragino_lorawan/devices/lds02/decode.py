"""Decode LDS02 uplinks."""

from ...payload import DecodedPayload, unsigned

LDS02_MODE, LDS02_STATUS_MASK = 1, 0x80


def decode_lds02(f_port: int, data: bytes) -> DecodedPayload:
    """Decode an LDS02 door report."""
    if f_port != 10:
        return DecodedPayload()
    if len(data) < 3:
        raise ValueError("Truncated contact sensor data")
    if data[2] not in (LDS02_MODE, 3):
        raise ValueError("Unexpected work mode")
    if len(data) != 10:
        raise ValueError("Invalid contact sensor frame length")
    counters = data[2] == LDS02_MODE
    return DecodedPayload(
        {
            "active": bool(data[0] & LDS02_STATUS_MASK),
            "battery_voltage": (unsigned(data[:2]) & 0x3FFF) / 1000,
            "alarm": bool(data[9] & 1),
            "event_count": unsigned(data[3:6]) if counters else None,
            "last_duration": unsigned(data[6:9]) if counters else None,
        }
    )
