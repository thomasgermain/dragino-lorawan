"""Decoder boundaries and behavior the reference codecs do not cover."""

import pytest

from dragino_lorawan import LHT52


@pytest.mark.parametrize(
    ("port", "payload"),
    [
        (2, "08cd0fff7fff0161cd4edd"),  # Humidity above 100 %.
        (2, "08cdff9c7fff0161cd4edd"),  # Negative humidity.
        (5, "0b0100010b0b3a"),  # LHT65N status report.
        (5, "090100010b0b"),
    ],
)
def test_lht52_invalid_payload(port: int, payload: str) -> None:
    """Reject invalid humidity, other models' status, and truncated status."""
    with pytest.raises(ValueError):
        LHT52.decode(port, bytes.fromhex(payload))


def test_lht52_probe_flag() -> None:
    """Report whether the external probe is connected."""
    connected = LHT52.decode(2, bytes.fromhex("08cd022008fc0161cd4edd")).values
    missing = LHT52.decode(2, bytes.fromhex("08cd02207fff0161cd4edd")).values
    assert connected["external_sensor_disconnected"] is False
    assert missing["external_sensor_disconnected"] is True
    assert missing["external_temperature"] is None
