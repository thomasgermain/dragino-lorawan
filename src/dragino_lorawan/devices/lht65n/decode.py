"""Decode LHT65N uplinks."""

from ...payload import DecodedPayload, Value, signed, unsigned, version

LHT65N_MODEL = 0x0B


_LHT65N_LENGTHS = {0: (7, 11), 4: (11, 15)}


def decode_lht65n(f_port: int, data: bytes) -> DecodedPayload:
    """Decode live readings, documented alarm reports and device status."""
    if f_port == 5:
        if len(data) != 7 or data[0] != LHT65N_MODEL:
            raise ValueError("Invalid LHT65N status report")
        return DecodedPayload(
            {
                "sensor_model": data[0],
                "frequency_band": data[3],
                "sub_band": None if data[4] == 0xFF else data[4],
                "battery_voltage": unsigned(data[5:7]) / 1000,
            },
            {"firmware_version": version(data[1], data[2])},
        )
    if f_port == 8:
        if not data:
            raise ValueError("Invalid LHT65N alarm configuration")
        if data[0] == 1:
            if len(data) != 6:
                raise ValueError("Invalid threshold alarm configuration")
            return DecodedPayload(
                {
                    "alarm_mode": 1,
                    "alarm_sample_interval_seconds": data[1],
                    "alarm_low_temperature": signed(data[2:4], 100),
                    "alarm_high_temperature": signed(data[4:6], 100),
                    "alarm_fluctuation_degrees": None,
                }
            )
        if data[0] == 2:
            if len(data) != 3:
                raise ValueError("Invalid fluctuation alarm configuration")
            return DecodedPayload(
                {
                    "alarm_mode": 2,
                    "alarm_sample_interval_seconds": data[1],
                    "alarm_low_temperature": None,
                    "alarm_high_temperature": None,
                    "alarm_fluctuation_degrees": data[2],
                }
            )
        return DecodedPayload()
    if f_port != 2:
        return DecodedPayload()
    if len(data) < 7:
        raise ValueError("Truncated LHT65N data")
    if data[6] & 0xC0:
        return DecodedPayload()  # Datalog or retransmission, not a current reading.
    extension = data[6] & 0x0F
    if data[6] in (0x10, 0x15, 0x20):
        if len(data) != 11:
            raise ValueError("Invalid LHT65N probe identifier report")
        if data[6] == 0x10:
            return DecodedPayload(metadata={"sht31_sensor_id": data[2:6].hex()})
        if data[6] == 0x20:
            return DecodedPayload(
                metadata={"tmp117_sensor_id": (data[2:6] + data[9:11]).hex()}
            )
        return DecodedPayload(
            metadata={"ds18b20_sensor_id": (data[2:6] + data[7:11]).hex()}
        )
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
        "external_sensor_type": extension,
        "external_status_flags": data[6] & 0x30,
    }
    if extension in (9, 10):
        raw = unsigned(data[:2])
        values["external_temperature"] = (
            None if raw == 0x7FFF else signed(data[:2], 100)
        )
        values["external_sensor_disconnected"] = raw == 0x7FFF
        values["reported_battery_status"] = data[4] >> 6
        values["device_time_seconds"] = unsigned(data[7:11])
        values["time_sync_ok"] = bool(data[6] & 0x20)
        values["time_sync_requested"] = bool(data[6] & 0x10)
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
            external_humidity = (unsigned(data[9:11]) & 0xFFF) / 10
            if raw != 0x7FFF and external_humidity > 100:
                raise ValueError("External humidity outside sensor range")
            values["external_humidity"] = None if raw == 0x7FFF else external_humidity
    elif extension == 4:
        if data[7] not in (0, 1) or data[8] not in (0, 1):
            raise ValueError("Invalid interrupt flags")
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
