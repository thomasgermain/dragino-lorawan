"""Shared contact sensor model."""

from math import floor
from typing import ClassVar

from ..device import DraginoDevice


class ContactDevice(DraginoDevice):
    """Door or leak status, counters, and battery voltage."""

    _ports = (10,)
    mode: ClassVar[int]
    """Work mode of the model's own status report."""
    status_mask: ClassVar[int]
    """Status-byte bit that reports `active`."""

    @property
    def active(self) -> bool | None:
        """Whether the door is open or a leak is detected."""
        return self._bool("active")

    @property
    def alarm(self) -> bool | None:
        """Whether the open-duration alarm is active."""
        return self._bool("alarm")

    @property
    def battery_voltage(self) -> float | None:
        """Battery voltage in volts."""
        return self._float("battery_voltage")

    @property
    def event_count(self) -> int | None:
        """Number of door openings or leak events."""
        return self._int("event_count")

    @property
    def last_duration(self) -> int | None:
        """Duration of the last event in minutes."""
        return self._int("last_duration")

    @property
    def battery_percentage(self) -> int | None:
        """Estimate charge using the device profile's voltage range."""
        if (voltage := self.battery_voltage) is None:
            return None
        voltage = min(max(voltage, 2.1), 3.1)
        return floor((voltage - 2.1) / (3.1 - 2.1) * 100 + 0.5)
