"""Decoder boundaries and behavior the reference codecs do not cover."""

import pytest

from dragino_lorawan import LDDS75, DecodedPayload


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        ("0cf20015000000", None),  # Neither length.
        ("0cf2001500", 21),
        ("0cf2001501", 21),
        ("0cf2ffff00", 65535),
    ],
)
def test_ldds75_distance(payload: str, expected: int | None) -> None:
    """Report every distance above the invalid-reading marker."""
    if expected is None:
        with pytest.raises(ValueError):
            LDDS75.decode(2, bytes.fromhex(payload))
        return
    values = LDDS75.decode(2, bytes.fromhex(payload)).values
    assert values["distance"] == expected
    assert "temperature" not in values
    assert "sensor_detected" not in values


@pytest.mark.parametrize("port", [1, 3, 5])
def test_ldds75_other_ports(port: int) -> None:
    """Ignore configuration replies and unknown ports."""
    assert LDDS75.decode(port, bytes(8)) == DecodedPayload()
