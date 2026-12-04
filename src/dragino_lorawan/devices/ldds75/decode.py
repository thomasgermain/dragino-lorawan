"""Decode LDDS75 uplinks."""

from ...payload import DecodedPayload, Value, signed, unsigned


def decode_ldds75(f_port: int, data: bytes) -> DecodedPayload:
    """Decode a 4-, 5-, or 8-byte distance reading."""
    if f_port != 2:
        return DecodedPayload()
    if len(data) not in (4, 5, 8):
        raise ValueError("Invalid LDDS75 frame length")
    if len(data) >= 5 and data[4] not in (0, 1):
        raise ValueError("Invalid LDDS75 interrupt flag")
    if len(data) == 8 and data[7] not in (0, 1):
        raise ValueError("Invalid LDDS75 sensor flag")
    distance = unsigned(data[2:4])
    values: dict[str, Value] = {
        "battery_voltage": (unsigned(data[:2]) & 0x3FFF) / 1000,
        # 0 reports a missing sensor and 20 an invalid (out-of-range) reading.
        "distance": distance if distance > 20 else None,
    }
    if len(data) >= 5:
        values["interrupt"] = bool(data[4])
    if len(data) == 8:
        values["temperature"] = signed(data[5:7], 10)
        values["sensor_detected"] = bool(data[7])
    return DecodedPayload(values)
