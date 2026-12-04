"""LT22222 device model."""

from datetime import datetime
from typing import override

from ...device import VENDOR_ID, DraginoDevice
from ...payload import DecodedPayload
from .decode import CHANNELS, decode_lt22222


class LT22222(DraginoDevice):
    """Two-relay, two-output I/O controller with analog and digital inputs."""

    identifiers = {
        "chirpstack": (VENDOR_ID, "cb0a7bef-eaa0-4c61-a0b6-ce33e6ecbc4f"),
        "tts": ("dragino", "lt22222-l"),
    }
    model_name = "LT-22222-L"
    _ports = (2, 5)

    @classmethod
    @override
    def decode(cls, f_port: int, data: bytes) -> DecodedPayload:
        return decode_lt22222(f_port, data)

    @property
    def mode(self) -> int | None:
        """Reported work mode, from 1 to 5."""
        return self._int("mode")

    @property
    def relays(self) -> dict[int, bool | None]:
        """Relay states by channel."""
        return {channel: self._bool(f"relay_{channel}") for channel in CHANNELS}

    @property
    def digital_outputs(self) -> dict[int, bool | None]:
        """Active-low digital output states by channel."""
        return {
            channel: self._bool(f"digital_output_{channel}") for channel in CHANNELS
        }

    @property
    def digital_inputs(self) -> dict[int, bool | None]:
        """Digital input levels by channel, reported in mode 1."""
        return {channel: self._bool(f"digital_input_{channel}") for channel in CHANNELS}

    @property
    def voltages(self) -> dict[int, float | None]:
        """Analog input voltages in volts by channel."""
        return {channel: self._float(f"voltage_{channel}") for channel in CHANNELS}

    @property
    def currents(self) -> dict[int, float | None]:
        """Analog input currents in milliamperes by channel."""
        return {channel: self._float(f"current_{channel}") for channel in CHANNELS}

    @property
    def digital_counts(self) -> dict[int, int | None]:
        """Digital input pulse counts by channel."""
        return {channel: self._int(f"digital_count_{channel}") for channel in CHANNELS}

    @property
    def voltage_count(self) -> int | None:
        """Analog-voltage-triggered count, reported in mode 4."""
        return self._int("voltage_count")

    @property
    def firmware_version(self) -> str | None:
        """Firmware version from the device-status report."""
        return self._str("firmware_version", metadata=True)

    async def async_set_relay(
        self, channel: int, on: bool, *, expires_at: datetime | None = None
    ) -> None:
        """Set a relay and wait for acknowledgement."""
        if channel not in CHANNELS:
            raise ValueError("Relay channel must be 1 or 2")
        states = [0x11, 0x11]
        states[channel - 1] = int(on)
        await self.async_send_downlink(
            data=bytes((0x03, *states)),
            f_port=2,
            expires_at=expires_at,
        )

    async def async_set_digital_output(
        self, channel: int, on: bool, *, expires_at: datetime | None = None
    ) -> None:
        """Enable an active-low output and await its command acknowledgement."""
        if channel not in CHANNELS:
            raise ValueError("Digital output channel must be 1 or 2")
        # The protocol includes DO3 even though this model has no third output.
        states = [0x11, 0x11, 0x11]
        states[channel - 1] = int(on)
        await self.async_send_downlink(
            data=bytes((0x02, *states)),
            f_port=2,
            expires_at=expires_at,
        )
