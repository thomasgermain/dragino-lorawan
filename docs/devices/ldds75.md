# LDDS75 protocol and integration contract

This reference covers the LDDS75 distance sensor. The [LDDS75
manual][manual] and [older manual][old-manual] are cross-checked against the
official [legacy][legacy-codec] and [v1.1.4][codec] codecs and [generic
commands][generic]. Examples are protocol vectors, not hardware captures.

## Live data and reported configuration

`None` means unknown, absent, or invalid, not zero or false. Reports are
merged per field by network receive time; equal times are applied in arrival
order. `value_received_at(name)` returns the last accepted receive time or
`None`. The shorter reports do not clear fields they do not supply.

| Feature | Minimum firmware | Uplink | Evidence and limitations |
| --- | --- | --- | --- |
| Battery and distance | Not specified | FPort 2, 4, 5 or 8 bytes | Battery is bytes 0-1 masked with `3FFF`, in millivolts; `battery_voltage` is volts. `distance` is unsigned big-endian millimetres. Values 0..20 are `None` for compatibility; 0 indicates no sensor, and v1.1.4 uses 20 for an invalid echo. Values above 20 are retained even outside the specified 280..7500 mm measurement range. |
| Interrupt occurrence | Not specified | FPort 2, byte 4 of 5- and 8-byte reports | `interrupt` means this packet was triggered by an interrupt, not that interrupt mode is enabled or a current electrical state. `interrupt_at` is the receive time when the latest reported occurrence was true. |
| Optional DS18B20 temperature | 1.1.4 | FPort 2, bytes 5-6 of 8-byte reports | `temperature` is signed big-endian tenths of a degree Celsius. Manual section 2.3.4 requires hardware newer than v1.3. No reliable disconnected-probe sentinel is specified. |
| Ultrasonic sensor detection | 1.1.4 | FPort 2, byte 7 of 8-byte reports | `sensor_detected` is the reported flag, independent of the distance and interrupt fields. |
| Configuration and diagnostic reports | Not established for this model | Other ports ignored | No interval, interrupt mode, firmware, band, or diagnostic battery readback is decoded. The generic `26 01` description is not a complete LDDS75-specific status contract. |
| History and clock | Not established | Other ports ignored | No history records, polling, clock, or synchronization are exposed. A replay must not be fed to the live FPort 2 decoder as a current measurement. |

Manual section 2.3 describes a four-byte legacy battery/distance layout,
while the published older codec expects five bytes including the interrupt
field. Both are accepted, as is the eight-byte v1.1.4 layout. Four bytes
cannot be distinguished from a truncated five-byte frame; any other length is
rejected. Interrupt and sensor flag bytes must be 0 or 1. Invalid direct
decoding raises `ValueError`; the live device discards the entire malformed
frame. Unsupported ports return an empty payload.

`supports_extended_payload` is a firmware-threshold hint (`bool | None`) based
on version 1.1.4. This library does not establish a firmware status layout, so
the capability remains unknown unless firmware metadata is supplied by another
trusted source. It does not establish physical DS18B20 hardware support and
never suppresses valid live reports.

## Application commands

No decoded report confirms the interval. Integer arguments must not be
booleans. The manual does not state a minimum firmware version for TDC.

| API | Minimum firmware; mode | Wire bytes, range and units | Readback / caveat |
| --- | --- | --- | --- |
| `async_set_reporting_interval(seconds)` | Not specified; all | `01` + uint24 big-endian seconds, 1..16777215; `01 00 00 3C` sets 60 seconds | Write-only. Zero is conservatively rejected; the maximum is a wire-width limit, not a verified operating limit. AT+TDC uses milliseconds. |

Queueing, transmission, or acknowledgment does not update reported
properties or prove that a command was applied.

## Documented but not exposed

* Interrupt mode (`06` + uint24, values 0 disabled, 1 both edges, 2 falling,
  3 rising; manual section 3.3) cannot be safely confirmed. The occurrence
  flag does not report configured mode, so no mode setter or timed release
  of a pending change is exposed.
* Confirmed uplinks (`05`) use different layouts across generic stack
  versions. The older LDDS75 manual's `05 00 00 01` example conflicts with
  the newer generic three-argument interpretation, and no LDDS75 firmware to
  stack mapping is established. No confirmation-mode setter is exposed.
* The generic `26 01` firmware/status request requires stack 006, but its
  five-byte description does not establish an unambiguous LDDS75 firmware
  encoding or stack mapping. Configuration, status and time synchronization
  controls are therefore not exposed.
* Debug (`F1`), hardware-specific power IC selection (`FF`), reboot, radio and
  region changes, credentials, factory reset, BLE/UART, firmware flashing,
  and arbitrary raw commands are outside ordinary application controls.

## Transport

The older LDDS75 manual's downlink table lists any FPort for TDC; the library uses
FPort 2 and submits without waiting for an ACK. Transport errors and
cancellation propagate. Queue submission is not confirmation of delivery or
application. Reporting-interval changes affect the live installation.

## Sources

* [LDDS75 manual][manual], sections 2.3, 3.2, 3.3 and 5.4-5.5.
* [Older LDDS75 manual, document version 1.3][old-manual], downlink control
  table and confirmed-uplink examples.
* Official [legacy][legacy-codec] and [v1.1.4][codec] TTN codecs, pinned to
  `2b95a61c0f9ca78226302f70cfecd8d127c18eff`.
* [Dragino generic AT and downlink reference][generic], sections 4.1, 4.4,
  4.6 and 6.1.

[manual]: https://docs.dragino.com/docs/LoRaWAN-End-Node/distance-level-detection/ldds75/
[old-manual]: https://choovio.com/wp-content/uploads/2021/05/LoRaWAN_LDDS75_User-Manual_v1.3.pdf
[legacy-codec]: https://github.com/dragino/dragino-end-node-decoder/blob/2b95a61c0f9ca78226302f70cfecd8d127c18eff/LDDS75/LDDS75_TTN_v1.0.3.txt
[codec]: https://github.com/dragino/dragino-end-node-decoder/blob/2b95a61c0f9ca78226302f70cfecd8d127c18eff/LDDS75/LDDS75_TTN_v1.1.4.txt
[generic]: https://docs.dragino.com/docs/LoRaWAN-General-Configuration/at-commands-downlink/
