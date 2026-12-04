"""Decode CPL03LB uplinks."""

from ...payload import DecodedPayload, Value, unsigned, version

_SINGLE_FIELDS = ("contact_open", "alarm", "pulse_count", "last_duration")
_COUNTER_FIELDS = ("pa8_count", "pa4_count", "pb15_count")
_CONTACT_FIELDS = ("pa8_open", "pa4_open", "pb15_open")
_INTERRUPT_FIELDS = ("pa8_triggered", "pa4_triggered", "pb15_triggered")
_LIVE_MODE_FIELDS = (
    *_SINGLE_FIELDS,
    *_COUNTER_FIELDS,
    *_CONTACT_FIELDS,
    *_INTERRUPT_FIELDS,
    "roc_flags",
    "roc_byte",
    "interrupt_reserved_hex",
    "tdc_interval",
    "trigger1_mode",
    "calculate_flag",
    "pa8_to_pa4_count",
    "pa4_to_pa8_count",
    "device_time_seconds",
)
_LENGTHS = {2: (11,), 4: (11,), 5: (7,), 6: (10, 11), 8: (11,)}


def decode_cpl03lb(f_port: int, data: bytes) -> DecodedPayload:
    """Decode live readings, configuration, and device-status reports.

    Each input-mode frame sets every input field, clearing the readings of the
    inactive modes. History frames are not decoded as live readings.
    """
    if f_port not in (2, 4, 5, 6, 7, 8):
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
            {
                "sensor_model": data[0],
                "frequency_band": data[3],
                "sub_band": data[4] if data[4] != 0xFF else None,
                "battery_voltage": unsigned(data[5:7]) / 1000,
            },
            {"firmware_version": version(data[1], data[2])},
        )
    if f_port == 4:
        if data[3] not in (0, 1) or data[4] not in (0, 1):
            raise ValueError("Invalid configuration flag")
        return DecodedPayload(
            {
                "reporting_interval_seconds": unsigned(data[:3]),
                "event_reporting_disabled": bool(data[3]),
                "timeout_alarm_monitored_open": bool(data[4]),
                "timeout_alarm_seconds": unsigned(data[5:7]),
                "pa8_trigger_selector": data[7],
                "pa4_trigger_selector": data[8],
                "pb15_trigger_selector": data[9],
                "timeout_alarm_repeat_interval_minutes": data[10],
            }
        )
    if f_port == 7:
        return DecodedPayload(
            {
                **dict.fromkeys(_LIVE_MODE_FIELDS),
                "work_mode": "interrupt",
                "counts_are_cumulative": None,
                "pa8_triggered": bool(data[0] & 0x02),
                "pa4_triggered": bool(data[0] & 0x08),
                "pb15_triggered": bool(data[0] & 0x20),
                "pa8_open": not data[0] & 0x01,
                "pa4_open": not data[0] & 0x04,
                "pb15_open": not data[0] & 0x10,
                "interrupt_reserved_hex": data[1:].hex() if len(data) > 1 else None,
            }
        )
    if f_port != 8 and bool(data[0] & 0x08) != (f_port == 6):
        raise ValueError("Unexpected work mode")
    values: dict[str, Value] = {
        "work_mode": {2: "cpl01", 6: "cpl03", 8: "people"}[f_port],
        "counts_are_cumulative": not data[0] & 0x20,
        **dict.fromkeys(_LIVE_MODE_FIELDS),
    }
    if f_port == 2:
        values.update(
            contact_open=bool(data[0] & 0x01),
            alarm=bool(data[0] & 0x02),
            pulse_count=unsigned(data[1:4]),
            last_duration=unsigned(data[4:7]),
            tdc_interval=bool(data[0] & 0x10),
            trigger1_mode=(data[0] >> 2) & 0x01,
            device_time_seconds=unsigned(data[7:11]),
        )
    elif f_port == 6:
        values.update(
            pa8_count=unsigned(data[1:4]),
            pa4_count=unsigned(data[4:7]),
            pb15_count=unsigned(data[7:10]),
            tdc_interval=bool(data[0] & 0x10),
            calculate_flag=data[0] & 0x07,
            # The vendor manual contradicts itself on ROC bit polarity, so
            # preserve the documented three-bit field without assigning meaning.
            roc_flags=(data[10] & 0x07) if len(data) == 11 else None,
            roc_byte=data[10] if len(data) == 11 else None,
        )
    else:
        values.update(
            pa8_to_pa4_count=unsigned(data[1:4]),
            pa4_to_pa8_count=unsigned(data[4:7]),
            tdc_interval=bool(data[0] & 0x10),
            calculate_flag=data[0] & 0x07,
            device_time_seconds=unsigned(data[7:11]),
        )
    return DecodedPayload(values)
