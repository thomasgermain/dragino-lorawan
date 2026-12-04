"""Merge Dragino uplinks while preserving partial and out-of-order readings."""

from datetime import datetime
import logging
import re
from typing import ClassVar, override

from lorawan_connection import (
    Device,
    DeviceDescriptor,
    DeviceEvent,
    EventType,
    UplinkEvent,
)

from .payload import DecodedPayload, Value

VENDOR_ID = 676

_LOGGER = logging.getLogger(__name__)


class DraginoDevice(Device):
    """Latest decoded values and metadata, plus the link quality of each uplink."""

    model_name: ClassVar[str]
    _ports: ClassVar[tuple[int, ...]]

    def __init__(self, descriptor: DeviceDescriptor) -> None:
        super().__init__(descriptor)
        self.values: dict[str, Value] = {}
        self.metadata: dict[str, Value] = {}
        self.rssi: float | None = None
        self.snr: float | None = None
        self._value_times: dict[str, datetime] = {}
        self._metadata_times: dict[str, datetime] = {}
        self._signal_updated: datetime | None = None

    @classmethod
    def decode(cls, f_port: int, data: bytes) -> DecodedPayload:
        """Decode one complete payload; malformed frames raise ValueError."""
        raise NotImplementedError

    def value(self, name: str) -> Value:
        """Read a decoded value, or None before it arrives or when not reported."""
        return self.values.get(name)

    def _bool(self, name: str) -> bool | None:
        value = self.values.get(name)
        return value if isinstance(value, bool) else None

    def _int(self, name: str) -> int | None:
        value = self.values.get(name)
        return value if isinstance(value, int) and not isinstance(value, bool) else None

    def _float(self, name: str) -> float | None:
        value = self.values.get(name)
        return (
            float(value)
            if isinstance(value, (int, float)) and not isinstance(value, bool)
            else None
        )

    def _str(self, name: str, *, metadata: bool = False) -> str | None:
        value = (self.metadata if metadata else self.values).get(name)
        return value if isinstance(value, str) else None

    def _firmware_version_tuple(self) -> tuple[int, int, int] | None:
        """Parse a reported semantic firmware version, if available."""
        firmware = self._str("firmware_version", metadata=True)
        if firmware is None:
            return None
        match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", firmware)
        if match is None:
            return None
        return int(match[1]), int(match[2]), int(match[3])

    def _supports_firmware(self, minimum: tuple[int, int, int]) -> bool | None:
        """Compare reported firmware to a minimum; unknown firmware stays unknown."""
        version = self._firmware_version_tuple()
        return version >= minimum if version is not None else None

    def _require_firmware(self, minimum: tuple[int, int, int]) -> None:
        """Raise unless a reported firmware version meets the given minimum."""
        supported = self._supports_firmware(minimum)
        if supported is None:
            raise RuntimeError("Command requires a recognized firmware version")
        if not supported:
            raise RuntimeError(
                "Command requires firmware "
                f"{'.'.join(str(part) for part in minimum)} or newer"
            )

    @override
    def handle_event(self, event: DeviceEvent) -> None:
        if self.closed or event.type != EventType.UPLINK:
            return
        self._update_signal(event)
        if event.f_port not in self._ports:
            return
        try:
            payload = self.decode(event.f_port, event.data)
        except ValueError as err:
            _LOGGER.debug(
                "Ignoring %s uplink on port %s: %s", self.model_name, event.f_port, err
            )
            return
        if self._apply_payload(payload, event.received_at):
            self.notify()

    def _apply_payload(self, payload: DecodedPayload, received_at: datetime) -> bool:
        """Merge decoded fields before notifying observers."""
        changed = self._merge(
            self.values, self._value_times, payload.values, received_at
        )
        if self._merge(
            self.metadata, self._metadata_times, payload.metadata, received_at
        ):
            changed = True
        return changed

    @staticmethod
    def _merge(
        target: dict[str, Value],
        times: dict[str, datetime],
        values: dict[str, Value],
        received_at: datetime,
    ) -> bool:
        """Apply each value unless a newer uplink already reported it."""
        changed = False
        for name, value in values.items():
            if name in times and received_at < times[name]:
                continue
            target[name] = value
            times[name] = received_at
            changed = True
        return changed

    def _update_signal(self, event: UplinkEvent) -> None:
        """Keep the strongest gateway reception of the latest uplink."""
        if (
            self._signal_updated is not None
            and event.received_at < self._signal_updated
        ):
            return
        measured = [
            reception for reception in event.receptions if reception.rssi is not None
        ]
        if not measured:
            return
        best = max(measured, key=lambda reception: reception.rssi or 0)
        self.rssi = best.rssi
        self.snr = best.snr
        self._signal_updated = event.received_at
        # Notifications are coalesced while the device handles an event.
        self.notify()
