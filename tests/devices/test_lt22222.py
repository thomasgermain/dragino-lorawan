"""Decoder boundaries and behavior the reference codecs do not cover."""

import pytest

from dragino_lorawan import LT22222, DecodedPayload


# The first payload is the example in Dragino's LT-22222-L manual:
# https://docs.dragino.com/docs/LoRaWAN-End-Node/io-controllers-sensor-nodes/lt-22222-l/#34226-query-firmware-version-frequency-band-subband-and-tdc-time
@pytest.mark.parametrize(
    ("payload", "firmware"),
    [
        ("01ff0160000258", "1.6.0"),
        ("0208f2ab0004b0", "2.10.11"),
        ("0fff0161000258", "1.6.1"),
    ],
)
def test_lt22222_firmware(payload: str, firmware: str) -> None:
    """Decode the vendor example and boundary status reports."""
    result = LT22222.decode(5, bytes.fromhex(payload))
    assert result == DecodedPayload(metadata={"firmware_version": firmware})


@pytest.mark.parametrize(
    "payload", ["01ff02200002", "01ff0220000258ff", "00ff0220000258", "10ff0220000258"]
)
def test_lt22222_invalid_status(payload: str) -> None:
    """Reject truncated, oversized, and unknown-band status reports."""
    with pytest.raises(ValueError):
        LT22222.decode(5, bytes.fromhex(payload))


@pytest.mark.parametrize("mode", [0, 6, 0x3F])
def test_lt22222_trigger_reports(mode: int) -> None:
    """Trigger reports contain flags, not input measurements or output states."""
    assert LT22222.decode(2, bytes(10) + bytes([0x40 | mode])) == DecodedPayload()


def test_lt22222_inactive_mode_fields() -> None:
    """Fields unused by the reported mode are explicitly cleared."""
    values = LT22222.decode(2, bytes.fromhex("0000000a0000000bc00042")).values
    assert values["mode"] == 2
    assert values["relay_1"] is values["relay_2"] is True
    assert values["digital_count_1"] == 10
    assert values["digital_count_2"] == 11
    for name in ("voltage_1", "current_1", "digital_input_1", "voltage_count"):
        assert name in values
        assert values[name] is None
