"""Decode LHT52 uplinks."""

from ...payload import DecodedPayload, signed, unsigned, version

LHT52_MODEL = 0x09


def decode_lht52(f_port: int, data: bytes) -> DecodedPayload:
    """Decode a reading, DS18B20 identifier, or device-status report.

    Readings carry no battery voltage; it arrives only in status reports, which
    the device sends after joining and every 12 hours. Datalog (port 3) is not
    decoded as live data.
    """
    if f_port == 4:
        if len(data) != 8:
            raise ValueError("Invalid LHT52 external sensor ID report")
        return DecodedPayload(metadata={"external_sensor_id": data.hex()})
    if f_port == 5:
        if len(data) != 7 or data[0] != LHT52_MODEL:
            raise ValueError("Invalid LHT52 status report")
        return DecodedPayload(
            {
                "sensor_model": data[0],
                "frequency_band": data[3],
                "sub_band": data[4],
                "battery_voltage": unsigned(data[5:7]) / 1000,
            },
            {"firmware_version": version(data[1], data[2])},
        )
    if f_port != 2 or len(data) != 11:
        return DecodedPayload()  # Legacy poll/reset replies lack a distinct tag.
    humidity = signed(data[2:4], 10)
    if not 0 <= humidity <= 100:
        raise ValueError("Humidity outside sensor range")
    sensor_type = data[6]
    sensor_raw = unsigned(data[4:6])
    disconnected = sensor_raw == 0x7FFF if sensor_type == 1 else None
    return DecodedPayload(
        {
            "temperature": signed(data[:2], 100),
            "humidity": humidity,
            "external_temperature": (
                signed(data[4:6], 100) if disconnected is False else None
            ),
            "external_sensor_disconnected": disconnected,
            "external_sensor_type": sensor_type,
            "external_sensor_raw": sensor_raw,
            "device_time_seconds": unsigned(data[7:11]),
        }
    )
