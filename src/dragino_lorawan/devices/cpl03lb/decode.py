"""Decode CPL03LB uplinks."""

from ...payload import DecodedPayload, Value, unsigned, version

_SINGLE_FIELDS = ("contact_open", "alarm", "pulse_count", "last_duration")


_COUNTER_FIELDS = ("pa8_count", "pa4_count", "pb15_count")


_CONTACT_FIELDS = ("pa8_open", "pa4_open", "pb15_open")


_LENGTHS = {2: (11,), 5: (7,), 6: (10, 11)}


def decode_cpl03lb(f_port: int, data: bytes) -> DecodedPayload:
    """Decode live reports; history and configuration are not measurements.

    Each input-mode frame sets every input field, clearing the readings of the
    inactive modes.
    """
    if f_port not in (2, 5, 6, 7):
        return DecodedPayload()
    if (f_port == 7 and not data) or (
        f_port != 7 and len(data) not in _LENGTHS[f_port]
    ):
        raise ValueError("Invalid payload length")
    if f_port == 5:
        if data[0] != 0x20:
            raise ValueError("Unexpected sensor model")
        if not 1 <= data[3] <= 14:
            raise ValueError("Unknown frequency band")
        return DecodedPayload(
            {"battery_voltage": unsigned(data[5:7]) / 1000},
            {"firmware_version": version(data[1], data[2])},
        )
    if f_port == 7:
        # Status bits mean CLOSED; interrupt bits do not indicate the level.
        return DecodedPayload(
            {
                **dict.fromkeys((*_SINGLE_FIELDS, *_COUNTER_FIELDS)),
                "work_mode": "interrupt",
                "counts_are_cumulative": None,
                "pa8_open": not data[0] & 0x01,
                "pa4_open": not data[0] & 0x04,
                "pb15_open": not data[0] & 0x10,
            }
        )
    if bool(data[0] & 0x08) != (f_port == 6):
        raise ValueError("Unexpected work mode")
    values: dict[str, Value] = {
        "work_mode": "cpl01" if f_port == 2 else "cpl03",
        "counts_are_cumulative": not data[0] & 0x20,
    }
    if f_port == 2:
        values.update(dict.fromkeys((*_COUNTER_FIELDS, *_CONTACT_FIELDS)))
        values.update(
            contact_open=bool(data[0] & 0x01),
            alarm=bool(data[0] & 0x02),
            pulse_count=unsigned(data[1:4]),
            last_duration=unsigned(data[4:7]),
        )
    else:
        values.update(dict.fromkeys((*_SINGLE_FIELDS, *_CONTACT_FIELDS)))
        values.update(
            pa8_count=unsigned(data[1:4]),
            pa4_count=unsigned(data[4:7]),
            pb15_count=unsigned(data[7:10]),
        )
    return DecodedPayload(values)
