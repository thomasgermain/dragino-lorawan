"""Decoder boundaries and behavior the reference codecs do not cover."""

import pytest

from dragino_lorawan import LDS02, LWL02


@pytest.mark.parametrize(
    ("model", "payload", "expected"),
    [
        (
            LDS02,
            "8bd00100000500000700",
            {"active": True, "event_count": 5, "last_duration": 7, "alarm": False},
        ),
        (
            LWL02,
            "4bd002000003000004",
            {"active": True, "event_count": 3, "last_duration": 4, "alarm": None},
        ),
        (
            LWL02,
            "8bd00300000000000001",
            {"active": False, "event_count": None, "last_duration": None},
        ),
    ],
)
def test_contact_modes(
    model: type[LDS02 | LWL02], payload: str, expected: dict[str, object]
) -> None:
    """Decode each model's own status bit; combined mode has no counters."""
    values = model.decode(10, bytes.fromhex(payload)).values
    assert values.items() >= expected.items()
    assert values["battery_voltage"] == 3.024
