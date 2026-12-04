"""Decoder boundaries and behavior the reference codecs do not cover."""

import pytest

from dragino_lorawan import LSE01, DecodedPayload


def test_lse01_negative_soil_temperature() -> None:
    """Use two's complement; the vendor codecs subtract 0xFFFF and are one off."""
    values = LSE01.decode(2, bytes.fromhex("0d1300d508f7ff9c004e10")).values
    assert values["soil_temperature"] == -1


def test_lse01_raw_mode() -> None:
    """MOD=1 frames carry raw values, so soil readings are cleared."""
    values = LSE01.decode(2, bytes.fromhex("0d1300d5011803e800c890")).values
    assert values["soil_moisture"] is None
    assert values["soil_temperature"] is None
    assert values["soil_conductivity"] is None
    assert values["external_temperature"] == 21.3


@pytest.mark.parametrize(
    "payload", ["0d1300d508f707a1004e", "0d1300d508f707a1004e1000"]
)
def test_lse01_invalid_payload(payload: str) -> None:
    """Reject truncated and oversized frames."""
    with pytest.raises(ValueError):
        LSE01.decode(2, bytes.fromhex(payload))


@pytest.mark.parametrize("port", [3, 5])
def test_lse01_other_ports(port: int) -> None:
    """Ignore configuration replies and unknown ports."""
    assert LSE01.decode(port, bytes(11)) == DecodedPayload()
