"""Decoder boundaries and behavior the reference codecs do not cover."""

import pytest

from dragino_lorawan import LHT65N, DecodedPayload


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        # Without a probe, the four Ext value bytes may be omitted.
        ("cbf60b0d037600", {"temperature": 28.29, "battery_voltage": 3.062}),
        (
            "cbf60b0d0376017fff7fff",
            {"external_temperature": None, "external_sensor_disconnected": True},
        ),
        (
            "cbf60b0d03760b7fff7fff",
            {"external_temperature": None, "external_humidity": None},
        ),
        (
            "cbf60b0d0376040100ffff",
            {"external_input": True, "external_interrupt": False},
        ),
    ],
)
def test_lht65n_readings(payload: str, expected: dict[str, object]) -> None:
    """Decode short frames, absent probes, and interrupt frames without a counter."""
    values = LHT65N.decode(2, bytes.fromhex(payload)).values
    assert values.items() >= expected.items()
    assert "external_count" not in values


@pytest.mark.parametrize(
    ("port", "payload"),
    [
        (2, "cbf60b0d037601"),  # Probe frames carry the Ext value.
        (2, "cbf60b0d0376010add7fff00000000"),  # Only interrupt frames have 15 bytes.
        (2, "cbf60b0d0fff010add7fff"),
        (5, "1a014001ff0c4e"),  # LHT65N-PIR status report.
        (5, "0b014001ff0c"),
    ],
)
def test_lht65n_invalid_payload(port: int, payload: str) -> None:
    """Reject mismatched lengths, invalid humidity, and other models' status."""
    with pytest.raises(ValueError):
        LHT65N.decode(port, bytes.fromhex(payload))


@pytest.mark.parametrize(
    ("port", "payload"),
    [(2, "cbf60b0d03760f01020304"), (3, "0cec0101e8"), (99, "")],
)
def test_lht65n_non_measurements(port: int, payload: str) -> None:
    """Ignore probe identifiers, temperature-list replies, and unknown ports."""
    assert LHT65N.decode(port, bytes.fromhex(payload)) == DecodedPayload()
