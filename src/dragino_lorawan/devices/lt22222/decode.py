"""Decode LT22222 uplinks."""

from ...payload import DecodedPayload, Value, signed, unsigned, version

CHANNELS = (1, 2)


def decode_lt22222(f_port: int, data: bytes) -> DecodedPayload:
    """Decode an I/O report or a device-status report.

    Each I/O report sets every input field; fields unused by the reported work
    mode are None. Trigger-mode reports contain alarm flags rather than
    measurements and are returned empty.
    """
    if f_port == 5:
        if len(data) != 7 or not 1 <= data[0] <= 0x0F:
            raise ValueError("Invalid LT-22222-L status report")
        return DecodedPayload(metadata={"firmware_version": version(data[2], data[3])})
    if f_port != 2:
        return DecodedPayload()
    if len(data) != 11:
        raise ValueError("Invalid LT-22222-L frame length")
    mode = data[10] & 0x3F
    if not 1 <= mode <= 5:
        return DecodedPayload()
    status = data[8]
    values: dict[str, Value] = {
        "mode": mode,
        "relay_1": bool(status & 0x80),
        "relay_2": bool(status & 0x40),
        "digital_output_1": bool(status & 0x01),
        "digital_output_2": bool(status & 0x02),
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
