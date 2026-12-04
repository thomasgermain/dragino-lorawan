"""Decode LHT65N uplinks."""

from ...payload import DecodedPayload, Value, signed, unsigned, version

LHT65N_MODEL = 0x0B


_LHT65N_LENGTHS = {0: (7, 11), 4: (11, 15)}


def decode_lht65n(f_port: int, data: bytes) -> DecodedPayload:
    """Decode a port-2 reading or a port-5 device-status report.

    Unlike the LHT65, bit 7 of the Ext byte marks a retransmitted (unacknowledged)
    reading rather than a disconnected probe; like poll replies, it is history.
    """
    if f_port == 5:
        if len(data) != 7 or data[0] != LHT65N_MODEL:
            raise ValueError("Invalid LHT65N status report")
        return DecodedPayload(
            {"battery_voltage": unsigned(data[5:7]) / 1000},
            {"firmware_version": version(data[1], data[2])},
        )
    if f_port != 2:
        return DecodedPayload()
    if len(data) < 7:
        raise ValueError("Truncated LHT65N data")
    if data[6] & 0xC0:
        return DecodedPayload()  # Datalog or retransmission, not a current reading.
    extension = data[6] & 0x0F
    # Without a probe the Ext value is omitted; interrupt mode appends a counter.
    if len(data) not in _LHT65N_LENGTHS.get(extension, (11,)):
        raise ValueError("Invalid LHT65N frame length")
    if extension == 15:
        return DecodedPayload()  # External probe identifier frame.
    humidity = (unsigned(data[4:6]) & 0xFFF) / 10
    if not 0 <= humidity <= 100:
        raise ValueError("Humidity outside sensor range")
    values: dict[str, Value] = {
        "temperature": signed(data[2:4], 100),
        "humidity": humidity,
    }
    if extension == 9:
        raw = unsigned(data[:2])
        values["external_temperature"] = (
            None if raw == 0x7FFF else signed(data[:2], 100)
        )
        values["external_sensor_disconnected"] = raw == 0x7FFF
        values["reported_battery_status"] = data[4] >> 6
    else:
        values["battery_voltage"] = (unsigned(data[:2]) & 0x3FFF) / 1000
        values["reported_battery_status"] = data[0] >> 6
    if extension in (1, 2, 11):
        raw = unsigned(data[7:9])
        values["external_sensor_disconnected"] = raw == 0x7FFF
        values["external_temperature"] = (
            None if raw == 0x7FFF else signed(data[7:9], 100)
        )
        if extension == 11:
            values["external_humidity"] = (
                None if raw == 0x7FFF else (unsigned(data[9:11]) & 0xFFF) / 10
            )
    elif extension == 4:
        values["external_input"] = bool(data[7])
        values["external_interrupt"] = bool(data[8])
        if len(data) == 15:
            values["external_count"] = unsigned(data[9:12])
    elif extension == 5:
        values["illuminance"] = unsigned(data[7:9])
    elif extension == 6:
        values["external_voltage"] = unsigned(data[7:9]) / 1000
    elif extension in (7, 8):
        values["external_count"] = unsigned(data[7 : 9 if extension == 7 else 11])
    return DecodedPayload(values)
