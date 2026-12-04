"""Decoder boundaries and behavior the reference codecs do not cover."""

import pytest

from dragino_lorawan import CPL03LB, DecodedPayload


@pytest.mark.parametrize(
    ("port", "payload", "expected"),
    [
        (
            2,
            "37ffffff010203ffffffff",
            {
                "work_mode": "cpl01",
                "counts_are_cumulative": False,
                "contact_open": True,
                "alarm": True,
                "pulse_count": 16777215,
                "last_duration": 66051,
            },
        ),
        (
            2,
            "0000000200003c00000000",
            {"contact_open": False, "alarm": False, "last_duration": 60},
        ),
        (
            6,
            "3f800000ffffff01020305",
            {
                "work_mode": "cpl03",
                "counts_are_cumulative": False,
                "pa8_count": 8388608,
                "pa4_count": 16777215,
                "pb15_count": 66051,
            },
        ),
        (
            6,
            "08000005000006ffffff",
            {
                "counts_are_cumulative": True,
                "pa8_count": 5,
                "pa4_count": 6,
                "pb15_count": 16777215,
            },
        ),
        (7, "19", {"pa8_open": False, "pa4_open": True, "pb15_open": False}),
        (
            7,
            "26ffffffffffffffffffff",
            {"pa8_open": True, "pa4_open": False, "pb15_open": True},
        ),
        (5, "20011101ff0b45", {"firmware_version": "1.1.1", "battery_voltage": 2.885}),
        (5, "20011102030e10", {"firmware_version": "1.1.1", "battery_voltage": 3.6}),
    ],
)
def test_cpl03lb_codec_examples(
    port: int, payload: str, expected: dict[str, object]
) -> None:
    """Match the ChirpStack catalog's unsigned values, units, and contact bits."""
    result = CPL03LB.decode(port, bytes.fromhex(payload))
    assert {**result.values, **result.metadata}.items() >= expected.items()


@pytest.mark.parametrize(
    ("port", "payload"),
    [
        (port, data[:length])
        for port, data in (
            (2, bytes(11)),
            (5, bytes.fromhex("20011101ff0b45")),
            (6, bytes.fromhex("08000005000006000007")),
            (7, b"\x00"),
        )
        for length in range(len(data))
    ]
    + [
        (2, bytes(12)),
        (5, bytes.fromhex("20011101ff0b4500")),
        (6, b"\x08" + bytes(11)),
        (2, b"\x08" + bytes(10)),
        (6, bytes(10)),
        (5, bytes.fromhex("21011101ff0b45")),
        (5, bytes.fromhex("20011100ff0b45")),
        (5, bytes.fromhex("2001110fff0b45")),
    ],
)
def test_cpl03lb_invalid_payload(port: int, payload: bytes) -> None:
    """Reject truncated, oversized, mismatched-mode, and wrong-model packets."""
    with pytest.raises(ValueError):
        CPL03LB.decode(port, payload)


@pytest.mark.parametrize("port", [3, 4, 8, 99])
def test_cpl03lb_non_measurements(port: int) -> None:
    """Do not turn history, configuration, or unknown layouts into live readings."""
    assert CPL03LB.decode(port, bytes(11)) == DecodedPayload()
