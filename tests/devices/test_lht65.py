"""Decoder boundaries and behavior the reference codecs do not cover."""

import pytest

from dragino_lorawan import LHT65, DecodedPayload


@pytest.mark.parametrize(
    ("payload", "key", "expected"),
    [
        ("cbeaff9c026d01ff387fff", "external_temperature", -2),
        ("cbf60b0d0376817fff7fff", "external_temperature", None),
        ("cbf60b0d03760500647fff", "illuminance", 100),
        ("cbf60b0d0376060bb87fff", "external_voltage", 3),
        ("cbf60b0d0376080000000a", "external_count", 10),
    ],
)
def test_lht65_extensions(payload: str, key: str, expected: float | None) -> None:
    """Decode external probes and disconnected sensors."""
    assert LHT65.decode(2, bytes.fromhex(payload)).values[key] == expected


@pytest.mark.parametrize(
    "payload",
    [
        "cbea0105026d4101aa7fff",  # Datalog reply.
        "cbf60b0d03760f01020304",  # External probe identifier.
    ],
)
def test_lht65_non_measurements(payload: str) -> None:
    """Ignore frames that do not carry a current reading."""
    assert LHT65.decode(2, bytes.fromhex(payload)) == DecodedPayload()


@pytest.mark.parametrize("payload", ["01", "cbf60b0d037601", "cbf60b0d0fff010add7fff"])
def test_lht65_invalid_payload(payload: str) -> None:
    """Reject incomplete frames and invalid humidity."""
    with pytest.raises(ValueError):
        LHT65.decode(2, bytes.fromhex(payload))
