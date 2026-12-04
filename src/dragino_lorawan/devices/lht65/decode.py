"""Decode LHT65 uplinks."""

from ...payload import DecodedPayload, Value, signed, unsigned


def decode_lht65(f_port: int, data: bytes) -> DecodedPayload:
    """Decode a port-2 reading; datalog and probe ID frames have no readings."""
    if f_port != 2:
        return DecodedPayload()
    if len(data) < 7:
        raise ValueError("Truncated LHT65 data")
    if data[6] & 0x40:
        return DecodedPayload()  # Datalog response, not a current reading.
    extension = data[6] & 0x0F
    if len(data) != 11 and not (extension == 0 and len(data) == 7):
        raise ValueError("Invalid LHT65 frame length")
    if extension == 15:
        return DecodedPayload()  # External probe identifier frame.
    humidity = (unsigned(data[4:6]) & 0xFFF) / 10
    if not 0 <= humidity <= 100:
        raise ValueError("Humidity outside sensor range")
    disconnected = bool(data[6] & 0x80)
    values: dict[str, Value] = {
        "temperature": signed(data[2:4], 100),
        "humidity": humidity,
        "external_sensor_mode": extension,
        "external_sensor_disconnected": disconnected if extension != 9 else None,
        "external_temperature": None,
        "external_input": None,
        "external_interrupt": None,
        "illuminance": None,
        "external_voltage": None,
        "external_count": None,
        "device_time_seconds": None,
        "time_sync_succeeded": None,
        "time_sync_requested": None,
    }
    if extension == 9:
        raw = unsigned(data[:2])
        values["external_temperature"] = (
            None if raw == 0x7FFF else signed(data[:2], 100)
        )
        if raw == 0x7FFF:
            values["external_sensor_disconnected"] = True
        values["reported_battery_status"] = data[4] >> 6
        values["device_time_seconds"] = unsigned(data[7:11])
        values["time_sync_succeeded"] = bool(data[6] & 0x20)
        values["time_sync_requested"] = bool(data[6] & 0x10)
    else:
        values["battery_voltage"] = (unsigned(data[:2]) & 0x3FFF) / 1000
        values["reported_battery_status"] = data[0] >> 6
    if extension == 1:
        raw = unsigned(data[7:9])
        values["external_temperature"] = (
            None if disconnected or raw == 0x7FFF else signed(data[7:9], 100)
        )
    elif extension == 4:
        values["external_input"] = bool(data[7])
        values["external_interrupt"] = bool(data[8])
    elif extension == 5:
        values["illuminance"] = unsigned(data[7:9])
    elif extension == 6:
        values["external_voltage"] = unsigned(data[7:9]) / 1000
    elif extension in (7, 8):
        values["external_count"] = unsigned(data[7 : 9 if extension == 7 else 11])
    return DecodedPayload(values)
