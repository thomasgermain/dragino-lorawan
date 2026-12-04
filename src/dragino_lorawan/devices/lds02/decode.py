"""Decode LDS02 uplinks."""

from ...payload import DecodedPayload, unsigned

LDS02_MODE, LDS02_STATUS_MASK = 1, 0x80


def decode_lds02(f_port: int, data: bytes) -> DecodedPayload:
    """Decode a door/contact report or an EDC count report."""
    if f_port == 7:
        if len(data) != 5:
            raise ValueError("Invalid EDC report length")
        return DecodedPayload(
            {
                "battery_voltage": (unsigned(data[:2]) & 0x3FFF) / 1000,
                "edc_count_mode": "open" if data[0] & 0x80 else "close",
                "edc_count": unsigned(data[2:5]),
            }
        )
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
            "work_mode": "door" if counters else "combined",
            "water_leak": None if counters else bool(data[0] & 0x40),
            "alarm": bool(data[9] & 1),
            "event_count": unsigned(data[3:6]) if counters else None,
            "last_duration": unsigned(data[6:9]) if counters else None,
        }
    )
