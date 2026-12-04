"""Decoder boundaries and behavior the reference codecs do not cover."""

import pytest

from dragino_lorawan import LDS02, LWL02


@pytest.mark.parametrize(
    ("model", "payload"),
    [
        (LDS02, "0bd0020000000000000000"),  # Leak mode on a door sensor.
        (LWL02, "0bd0010000000000000000"),  # Door mode on a leak sensor.
        (LDS02, "0bd001000000000000"),  # Door mode requires the alarm byte.
        (LWL02, "0bd0"),
    ],
)
def test_contact_invalid_payload(model: type[LDS02 | LWL02], payload: str) -> None:
    """Reject other models' modes and truncated frames."""
    with pytest.raises(ValueError):
        model.decode(10, bytes.fromhex(payload))
