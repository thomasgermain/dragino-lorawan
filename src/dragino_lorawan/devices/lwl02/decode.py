"""Decode LWL02 uplinks."""

from ...payload import DecodedPayload, unsigned

LWL02_MODE, LWL02_STATUS_MASK = 2, 0x40


def decode_lwl02(f_port: int, data: bytes) -> DecodedPayload:
    """Decode an LWL02 water leak report."""
    if f_port != 10:
        return DecodedPayload()
    if len(data) < 3:
        raise ValueError("Truncated contact sensor data")
    if data[2] not in (LWL02_MODE, 3):
        raise ValueError("Unexpected work mode")
    if len(data) not in ((9, 10) if data[2] == LWL02_MODE else (10,)):
        raise ValueError("Invalid contact sensor frame length")
    counters = data[2] == LWL02_MODE
    return DecodedPayload(
        {
            "active": bool(data[0] & LWL02_STATUS_MASK),
            "battery_voltage": (unsigned(data[:2]) & 0x3FFF) / 1000,
            "work_mode": "leak" if counters else "combined",
            "door_open": None if counters else bool(data[0] & 0x80),
            "alarm": bool(data[9] & 1) if len(data) == 10 else None,
            "event_count": unsigned(data[3:6]) if counters else None,
            "last_duration": unsigned(data[6:9]) if counters else None,
        }
    )
