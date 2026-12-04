"""Compare the Python decoders with the pinned Dragino JavaScript codecs."""

from collections.abc import Callable
import json
from pathlib import Path
from typing import Any

import pytest

from dragino_lorawan import (
    CPL03LB,
    LDDS75,
    LDS02,
    LHT52,
    LHT65,
    LHT65N,
    LSE01,
    LT22222L,
    LWL02,
    DraginoDevice,
)

FIXTURES = json.loads(
    (Path(__file__).parent / "fixtures/reference.json").read_text(encoding="utf-8")
)
MODELS: dict[str, type[DraginoDevice]] = {
    "LHT65": LHT65,
    "LHT65N": LHT65N,
    "LDS02": LDS02,
    "LWL02": LWL02,
    "LT22222L": LT22222L,
    "CPL03LB": CPL03LB,
    "LDDS75": LDDS75,
    "LDDS75_V1": LDDS75,
    "LHT52": LHT52,
    "LSE01": LSE01,
    "LSE01_114": LSE01,
    "LSE01_121": LSE01,
}


def same(value: Any) -> Any:
    return value


def equals(expected: str) -> Callable[[Any], bool]:
    return lambda value: value == expected


def distance(value: int | str) -> int | None:
    """The codecs report missing and invalid readings as text."""
    return value if isinstance(value, int) else None


_LSE01: dict[str, tuple[str, Callable[[Any], Any]]] = {
    "Bat": ("battery_voltage", same),
    "TempC_DS18B20": ("external_temperature", float),
    "water_SOIL": ("soil_moisture", float),
    "temp_SOIL": ("soil_temperature", float),
    "conduct_SOIL": ("soil_conductivity", same),
}


# Reference key -> (our key, converter). Every reference key must be mapped
# or explicitly ignored, so codec updates cannot silently add fields.
MAPPINGS: dict[str, dict[str, tuple[str, Callable[[Any], Any]]]] = {
    "LHT65": {
        "TempC_SHT": ("temperature", same),
        "Hum_SHT": ("humidity", same),
        "BatV": ("battery_voltage", same),
        "Bat_status": ("reported_battery_status", same),
        "TempC_DS": ("external_temperature", same),
        "No_connect": ("external_sensor_disconnected", lambda _: True),
        "Exti_pin_level": ("external_input", equals("High")),
        "Exti_status": ("external_interrupt", equals("True")),
        "ILL_lx": ("illuminance", same),
        "ADC_V": ("external_voltage", same),
        "Exit_count": ("external_count", same),
    },
    "LHT65N": {
        "TempC_SHT": ("temperature", same),
        "Hum_SHT": ("humidity", same),
        "BatV": ("battery_voltage", same),
        "BAT": ("battery_voltage", same),
        "Bat_status": ("reported_battery_status", same),
        "TempC_DS": ("external_temperature", same),
        "TempC_TMP117": ("external_temperature", same),
        "Ext_TempC_SHT": ("external_temperature", same),
        "Ext_Hum_SHT": ("external_humidity", same),
        "Exti_pin_level": ("external_input", equals("High")),
        "Exti_status": ("external_interrupt", equals("True")),
        "ILL_lx": ("illuminance", same),
        "ADC_V": ("external_voltage", same),
        "Exit_count": ("external_count", same),
        "FIRMWARE_VERSION": ("firmware_version", same),
    },
    "LDS02": {
        "BAT_V": ("battery_voltage", same),
        "DOOR_OPEN_STATUS": ("active", bool),
        "DOOR_OPEN_TIMES": ("event_count", same),
        "LAST_DOOR_OPEN_DURATION": ("last_duration", same),
        "ALARM": ("alarm", bool),
    },
    "LWL02": {
        "BAT_V": ("battery_voltage", same),
        "WATER_LEAK_STATUS": ("active", bool),
        "WATER_LEAK_TIMES": ("event_count", same),
        "LAST_WATER_LEAK_DURATION": ("last_duration", same),
        "ALARM": ("alarm", bool),
    },
    "LT22222L": {
        "RO1_status": ("relay_1", equals("ON")),
        "RO2_status": ("relay_2", equals("ON")),
        # The codec reports a set output bit as a low level.
        "DO1_status": ("digital_output_1", equals("L")),
        "DO2_status": ("digital_output_2", equals("L")),
        "DI1_status": ("digital_input_1", equals("H")),
        "DI2_status": ("digital_input_2", equals("H")),
        "AVI1_V": ("voltage_1", same),
        "AVI2_V": ("voltage_2", same),
        "ACI1_mA": ("current_1", same),
        "ACI2_mA": ("current_2", same),
        "Count1_times": ("digital_count_1", same),
        "Count2_times": ("digital_count_2", same),
        "Acount_times": ("voltage_count", same),
        "FIRMWARE_VERSION": ("firmware_version", same),
    },
    "CPL03LB": {
        "WORKMOD": ("work_mode", str.lower),
        "CMOD": ("counts_are_cumulative", equals("SUM")),
        "ALARM": ("alarm", equals("TRUE")),
        "PIN_STATUS": ("contact_open", equals("OPEN")),
        "TTRIG_MOD": ("trigger1_mode", same),
        "TOTAL_PULSE": ("pulse_count", same),
        "LAST_DURATION": ("last_duration", same),
        "CALCULATE_FLAG": ("calculate_flag", same),
        "PA8_TOTAL_PULSE": ("pa8_count", same),
        "PA4_TOTAL_PULSE": ("pa4_count", same),
        "PB15_TOTAL_PULSE": ("pb15_count", same),
        "EXTI_PA8_Status": ("pa8_open", equals("OPEN")),
        "EXTI_PA8_Trigger": ("pa8_triggered", equals("TRUE")),
        "EXTI_PA4_Status": ("pa4_open", equals("OPEN")),
        "EXTI_PA4_Trigger": ("pa4_triggered", equals("TRUE")),
        "EXTI_PB15_Status": ("pb15_open", equals("OPEN")),
        "EXTI_PB15_Trigger": ("pb15_triggered", equals("TRUE")),
        "FIRMWARE_VERSION": ("firmware_version", same),
        "BAT": ("battery_voltage", same),
    },
    "LDDS75": {
        "Bat": ("battery_voltage", same),
        "Distance": ("distance", distance),
        "Interrupt_flag": ("interrupt", bool),
        "TempC_DS18B20": ("temperature", float),
        "Sensor_flag": ("sensor_detected", bool),
    },
    "LDDS75_V1": {
        "Bat": ("battery_voltage", same),
        "Distance": ("distance", distance),
        "Interrupt_status": ("interrupt", bool),
    },
    "LHT52": {
        "TempC_SHT": ("temperature", same),
        "Hum_SHT": ("humidity", same),
        "TempC_DS": ("external_temperature", lambda v: None if v == 327.67 else v),
        "Bat_mV": ("battery_voltage", lambda v: v / 1000),
        "Firmware_Version": ("firmware_version", ".".join),
    },
    "LSE01": _LSE01,
    "LSE01_114": {**_LSE01, "Interrupt_flag": ("interrupt", bool)},
    "LSE01_121": {
        **_LSE01,
        "BatV": ("battery_voltage", same),
        "temp_DS18B20": ("external_temperature", float),
        "i_flag": ("interrupt", bool),
    },
}
IGNORED = {
    "LHT52": {
        "Node_type",
        "Ext",
        "Systimestamp",
        # Non-measurement frames decode to an empty payload.
        "Status",
        "DATALOG",
        "DS18B20_ID",
        "Sensor_Model",
        "Freq_Band",
        "Sub_Band",
    },
    "LDDS75": set(),
    "LDDS75_V1": {"Node_type"},
    "LSE01": set(),
    "LSE01_114": {"Sensor_flag", "Hardware_flag"},
    # MOD=1 raw readings are not calibrated values and are cleared.
    "LSE01_121": {
        "s_flag",
        "Mod",
        "Soil_dielectric_constant",
        "Raw_water_SOIL",
        "Raw_conduct_SOIL",
    },
    "LHT65": {"Ext_sensor", "Work_mode", "Systimestamp"},
    "LHT65N": {
        "Ext_sensor",
        "Work_mode",
        "Systimestamp",
        "Exit_duration",
        # History frames decode to an empty payload.
        "DATALOG",
        "retransmission_message",
        "SENSOR_MODEL",
        "FREQUENCY_BAND",
        "SUB_BAND",
    },
    "LDS02": {"Node_type", "MOD", "WATER_LEAK_STATUS"},
    "LWL02": {"Node_type", "MOD", "DOOR_OPEN_STATUS"},
    "LT22222L": {
        "Hardware_mode",
        "Work_mode",
        "First_status",
        "DO3_status",
        "DI3_status",
        "FREQUENCY_BAND",
        "SUB_BAND",
        "TDC_sec",
    },
    "CPL03LB": {
        "Node_type",
        "TDC",
        "TIME",
        "PA8_ROC",
        "PA4_ROC",
        "PB15_ROC",
        "SENSOR_MODEL",
        "FREQUENCY_BAND",
        "SUB_BAND",
    },
}


@pytest.mark.parametrize(
    "case",
    FIXTURES,
    ids=[f"{case['family']}-{case['f_port']}-{case['name']}" for case in FIXTURES],
)
def test_matches_reference_codec(case: dict[str, Any]) -> None:
    """Decoded values agree with the vendor codec for every mapped field."""
    model = MODELS[case["family"]]
    data = bytes.fromhex(case["payload"])
    expected = case["expected"]

    if expected and "errors" in expected:
        with pytest.raises(ValueError):
            model.decode(case["f_port"], data)
        return

    decoded = model.decode(case["f_port"], data)
    actual = {**decoded.values, **decoded.metadata}
    if expected is None:
        assert actual == {}
        return

    reference = expected["data"]
    unknown = reference.keys() - MAPPINGS[case["family"]].keys()
    assert unknown <= IGNORED[case["family"]]
    for key, value in reference.items():
        if key not in MAPPINGS[case["family"]]:
            continue
        name, convert = MAPPINGS[case["family"]][key]
        assert actual[name] == pytest.approx(convert(value)), key
