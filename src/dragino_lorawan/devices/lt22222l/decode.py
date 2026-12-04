"""Decode LT22222-L uplinks."""

from ...payload import DecodedPayload, Value, signed, unsigned, version

CHANNELS = (1, 2)


def decode_lt22222l(f_port: int, data: bytes) -> DecodedPayload:
    """Decode an I/O report or a device-status report.

    Normal I/O reports clear fields unused by the reported work mode.
    Supplemental trigger reports do not replace the active work mode.
    """
    if f_port == 5:
        if len(data) != 7 or not 1 <= data[0] <= 0x0F:
            raise ValueError("Invalid LT22222-L status report")
        return DecodedPayload(
            {
                "frequency_band": data[0],
                "sub_band": data[1] if data[1] != 0xFF else None,
                "reporting_interval_seconds": unsigned(data[4:7]),
            },
            {"firmware_version": version(data[2], data[3])},
        )
    if f_port != 2:
        return DecodedPayload()
    if len(data) != 11:
        raise ValueError("Invalid LT22222-L frame length")
    mode = data[10] & 0x3F
    if data[10] >> 6 not in (0, 1):
        raise ValueError("Invalid LT22222-L hardware identifier")
    if mode == 6:
        if data[2] & 0xF0 or data[9] not in (0, 1):
            raise ValueError("Invalid LT22222-L trigger report")
        return DecodedPayload(
            {
                "analog_trigger_enabled_flags": data[0],
                "analog_trigger_occurrence_flags": data[1],
                "digital_trigger_enabled_flags": (data[2] & 1) | ((data[2] >> 1) & 2),
                "digital_trigger_occurrence_flags": ((data[2] >> 1) & 1)
                | ((data[2] >> 2) & 2),
                "trigger_mode_enabled": bool(data[9]),
            }
        )
    if not 1 <= mode <= 5:
        return DecodedPayload()
    status = data[8]
    values: dict[str, Value] = {
        "mode": mode,
        "relay_1": bool(status & 0x80),
        "relay_2": bool(status & 0x40),
        "digital_output_1": bool(status & 0x01),
        "digital_output_2": bool(status & 0x02),
        "first_after_join": bool(status & 0x20) if mode in (2, 3, 4, 5) else None,
        "voltage_count": unsigned(data[4:8]) if mode == 4 else None,
    }
    for channel in CHANNELS:
        values[f"digital_input_{channel}"] = (
            bool(status & (0x04 << channel)) if mode == 1 else None
        )
        values[f"voltage_{channel}"] = (
            signed(data[2 * channel - 2 : 2 * channel], 1000)
            if mode in (1, 5)
            else None
        )
    values["current_1"] = signed(data[4:6], 1000) if mode in (1, 3, 5) else None
    values["current_2"] = signed(data[6:8], 1000) if mode in (1, 3) else None
    values["digital_count_1"] = (
        unsigned(data[0:4])
        if mode in (2, 3, 4)
        else unsigned(data[6:8])
        if mode == 5
        else None
    )
    values["digital_count_2"] = unsigned(data[4:8]) if mode == 2 else None
    return DecodedPayload(values)
