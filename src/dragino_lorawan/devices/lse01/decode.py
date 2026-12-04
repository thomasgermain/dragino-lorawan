"""Decode LSE01 uplinks."""

from ...payload import DecodedPayload, Value, signed, unsigned

_SOIL_FIELDS = ("soil_moisture", "soil_temperature", "soil_conductivity")


def decode_lse01(f_port: int, data: bytes) -> DecodedPayload:
    """Decode a soil moisture, temperature, and conductivity reading.

    In MOD=1 (byte 10, bit 7) the soil fields carry raw sensor values instead of
    calibrated readings, so they are cleared.
    """
    if f_port != 2:
        return DecodedPayload()
    if len(data) != 11:
        raise ValueError("Invalid LSE01 frame length")
    values: dict[str, Value] = {
        "battery_voltage": (unsigned(data[:2]) & 0x3FFF) / 1000,
        "external_temperature": signed(data[2:4], 10),
        "interrupt": bool(data[10] & 0x0F),
    }
    if data[10] & 0x80:
        values.update(dict.fromkeys(_SOIL_FIELDS))
    else:
        values.update(
            soil_moisture=unsigned(data[4:6]) / 100,
            soil_temperature=signed(data[6:8], 100),
            soil_conductivity=unsigned(data[8:10]),
        )
    return DecodedPayload(values)
