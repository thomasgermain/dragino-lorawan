"""Decode LSE01 uplinks."""

from ...payload import DecodedPayload, Value, signed, unsigned

_SOIL_FIELDS = ("soil_moisture", "soil_temperature", "soil_conductivity")


def decode_lse01(f_port: int, data: bytes) -> DecodedPayload:
    """Decode a soil moisture, temperature, and conductivity reading.

    MOD=0 reports calibrated soil readings. MOD=1 reports raw sensor values,
    so each mode clears the fields supplied only by the other mode.
    """
    if f_port != 2:
        return DecodedPayload()
    if len(data) != 11:
        raise ValueError("Invalid LSE01 frame length")
    mode = (data[10] >> 7) & 0x01
    interrupt_flags = data[10] & 0x0F
    values: dict[str, Value] = {
        "battery_voltage": (unsigned(data[:2]) & 0x3FFF) / 1000,
        "external_temperature": signed(data[2:4], 10),
        "interrupt": bool(interrupt_flags),
        "interrupt_flags": interrupt_flags,
        "sensor_flag": bool((data[10] >> 4) & 0x01),
        "work_mode": "raw" if mode else "calibrated",
    }
    if mode:
        values.update(
            dict.fromkeys(_SOIL_FIELDS),
            soil_dielectric_constant=unsigned(data[4:6]) / 10,
            raw_soil_moisture=unsigned(data[6:8]),
            raw_soil_conductivity=unsigned(data[8:10]),
        )
    else:
        values.update(
            soil_moisture=unsigned(data[4:6]) / 100,
            soil_temperature=signed(data[6:8], 100),
            soil_conductivity=unsigned(data[8:10]),
            soil_dielectric_constant=None,
            raw_soil_moisture=None,
            raw_soil_conductivity=None,
        )
    return DecodedPayload(values)
