"""Decode DDS45-LB uplinks."""

from ...payload import DecodedPayload, signed, unsigned, version

_SENSOR_MODEL = 0x28
_LENGTHS = {2: 8, 5: 7}


def decode_dds45lb(f_port: int, data: bytes) -> DecodedPayload:
    """Decode live distance readings and device-status reports.

    Datalog replies on FPort 3 are history, not live readings, and are ignored.
    """
    if f_port not in _LENGTHS:
        return DecodedPayload()
    if len(data) != _LENGTHS[f_port]:
        raise ValueError("Invalid payload length")
    if f_port == 5:
        if data[0] != _SENSOR_MODEL:
            raise ValueError("Unexpected sensor model")
        if not 1 <= data[3] <= 14:
            raise ValueError("Unknown frequency band")
        return DecodedPayload(
            {
                "sensor_model": data[0],
                "frequency_band": data[3],
                "sub_band": data[4] if data[4] != 0xFF else None,
                "battery_voltage": unsigned(data[5:7]) / 1000,
            },
            {"firmware_version": version(data[1], data[2])},
        )
    if data[4] not in (0, 1):
        raise ValueError("Invalid interrupt flag")
    if data[7] not in (0, 1):
        raise ValueError("Invalid sensor flag")
    distance = unsigned(data[2:4])
    return DecodedPayload(
        {
            "battery_voltage": (unsigned(data[:2]) & 0x3FFF) / 1000,
            # 0 reports no sensor, or a target closer than 30 mm.
            "distance": distance or None,
            "interrupt": bool(data[4]),
            "temperature": signed(data[5:7], 10),
            "sensor_detected": bool(data[7]),
        }
    )
