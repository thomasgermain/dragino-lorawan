"""Decode LHT52 uplinks."""

from ...payload import DecodedPayload, signed, unsigned, version

LHT52_MODEL = 0x09


def decode_lht52(f_port: int, data: bytes) -> DecodedPayload:
    """Decode a port-2 reading or a port-5 device-status report.

    Readings carry no battery voltage; it arrives only in status reports, which
    the device sends after joining and every 12 hours. Datalog (port 3) and probe
    ID (port 4) frames are not live readings.
    """
    if f_port == 5:
        if len(data) != 7 or data[0] != LHT52_MODEL:
            raise ValueError("Invalid LHT52 status report")
        return DecodedPayload(
            {"battery_voltage": unsigned(data[5:7]) / 1000},
            {"firmware_version": version(data[1], data[2])},
        )
    if f_port != 2 or len(data) != 11:
        return DecodedPayload()  # Poll replies and reset notices are shorter.
    humidity = signed(data[2:4], 10)
    if not 0 <= humidity <= 100:
        raise ValueError("Humidity outside sensor range")
    disconnected = unsigned(data[4:6]) == 0x7FFF
    return DecodedPayload(
        {
            "temperature": signed(data[:2], 100),
            "humidity": humidity,
            "external_temperature": None if disconnected else signed(data[4:6], 100),
            "external_sensor_disconnected": disconnected,
        }
    )
