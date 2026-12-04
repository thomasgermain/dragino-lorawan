# LSE01 protocol and integration contract

This reference covers the LSE01 application protocol, not firmware updates or
all Dragino devices. Examples are protocol vectors unless explicitly identified
as device captures.

## Live data and reported configuration

`work_mode` is established by a valid live FPort 2 frame as `calibrated` (MOD0)
or `raw` (MOD1). It is not established by a request or firmware metadata.
`None` means unknown, absent, or inapplicable; it does not mean false or zero.
An accepted live mode change clears readings supplied only by the incompatible
mode. Equal receive times are accepted in arrival order.

| Feature | Minimum firmware | Mode | Uplink | Evidence and limitations |
| --- | --- | --- | --- | --- |
| Battery voltage | Not specified | 0 and 1 | FPort 2, 11 bytes | Reported in volts. The upper two bits of bytes 0-1 are masked; the value is not a battery percentage. |
| DS18B20 probe temperature | Not specified | 0 and 1 | FPort 2 bytes 2-3 | Reported in degrees Celsius at 0.1-degree resolution. The manual's reserve field is not marked as reliable across all firmware. |
| Soil moisture | Not specified | MOD0 | FPort 2 bytes 4-5 | Reported in percent at 0.01 resolution, range 0-100 percent. |
| Soil temperature | Not specified | MOD0 | FPort 2 bytes 6-7 | Signed two's-complement degrees Celsius at 0.01 resolution. |
| Soil conductivity | Not specified | MOD0 | FPort 2 bytes 8-9 | Reported in µS/cm. The public examples allow values greater than 20000. |
| Raw dielectric constant | 1.2.1 | MOD1 | FPort 2 bytes 4-5 | Reported as tenths. The official codec divides by 10. |
| Raw soil moisture | 1.2.1 | MOD1 | FPort 2 bytes 6-7 | Raw AD value; no calibrated percentage interpretation is invented. |
| Raw soil conductivity | 1.2.1 | MOD1 | FPort 2 bytes 8-9 | Raw conductivity value; no calibrated µS/cm conversion is inferred. |
| MOD and interrupt/sensor flags | 1.2.1 for mode changes | 0 and 1 | FPort 2 byte 10 | MOD is bit 7. The low nibble is retained as `interrupt_flags`; `interrupt` is its nonzero boolean. Bit 4 is retained as `sensor_flag`. |

The typed live properties are `soil_moisture` (percent),
`soil_temperature` (degrees Celsius), `soil_conductivity` (µS/cm),
`external_temperature` (degrees Celsius), `battery_voltage` (volts),
`work_mode`, `interrupt`, `interrupt_flags`, `sensor_flag`,
`soil_dielectric_constant` (tenths), `raw_soil_moisture`, and
`raw_soil_conductivity`.

MOD0 fields are cleared on an accepted MOD1 report, and the raw fields are
cleared on an accepted MOD0 report. `interrupt_at` is the receive time of the
latest accepted report for which `interrupt` is true.

`supports_raw_mode` exposes firmware-threshold support as `bool | None`; it is
`True` for recognized firmware 1.2.1 or newer, `False` for recognized older
firmware, and `None` while firmware is unknown. A live mode is still reported
when firmware is unknown or older than the documented mode-setting minimum.
No LSE01 0x26 status layout is decoded because the reviewed official live
manual and codecs do not establish a complete confirmed status report.

## Application commands

The table classifies readback as **reported**, **observable** (a later live
frame), or **write-only** (no documented configuration readback). Firmware
minima not stated by the manual are marked `—`. Every command below is enqueued
through `lorawan-connection` on FPort 2. Integers must not be booleans.

| API | Minimum firmware; mode | Wire bytes, range and units | Readback / caveat |
| --- | --- | --- | --- |
| `async_set_reporting_interval(seconds)` | —; all | `01` + uint24 seconds, 1..16777215 | Reported by no established LSE01 configuration uplink; write-only in this library. Example 30 seconds: `0100001e`. |
| `async_set_confirmed_uplinks(enabled)` | —; all | `05 0000 01` or `05 0000 00` | Write-only; no configuration readback is decoded. |
| `async_set_work_mode(mode)` | 1.2.1; all | `0A 00` calibrated, `0A 01` raw | Observable from a later matching live frame. |

Setters do not change reported properties when queued or transmitted. Firmware-
gated commands require a recognized reported firmware version. After a work-
mode command starts submission, further mode changes and mode-dependent commands
are blocked until a fresh live FPort 2 frame received after submission reports
the requested mode. Old-mode reports, stale reports, malformed frames, other
ports, and status/configuration replies cannot release this block.

A definite local `DownlinkError` may release the guard when no sender is
available. Queue uncertainty and cancellation keep the guard until a matching
live report arrives. Queueing, transmission, or ACK cannot confirm a setting.

## Documented but not exposed

* `INTMOD` is listed with opcode `06` and a 4-byte payload in the manual, but
  the reviewed source does not establish a complete safe argument layout or
  range. It is not exposed.
* Reboot, factory reset, radio and region configuration, credentials, BLE/UART,
  OTA, firmware flashing, and arbitrary raw commands are outside this library's
  ordinary application controls.
* Historical/replayed payloads are not decoded as live state. No history
  polling or datalog API is established here.

## Transport

Commands use FPort 2 and do not wait for application ACKs. Queue submission,
transmission, and ACK completion do not update reported properties or prove
that the setting was applied. Transport exceptions and cancellation propagate.
The work-mode guard remains local to the device instance and is not a general
pending-command queue or persisted requested setting.

Mode changes and reporting configuration can affect a live installation.
They should not be sent casually or used as a reset or recovery mechanism.

## Sources

* [LSE01 manual][manual]
* [Official TTN decoder v1.2.1][codec], pinned to
  `baac05ebf19dad7e541f8b00a13e5a6832f7b99b`
* [Dragino generic downlink command reference][generic]

[manual]: https://docs.dragino.com/docs/LoRaWAN-End-Node/soil-agriculture-sensors/lse01/
[codec]: https://github.com/dragino/dragino-end-node-decoder/blob/baac05ebf19dad7e541f8b00a13e5a6832f7b99b/LSE01/LSE01_TTN_v1.2.1.txt
[generic]: https://docs.dragino.com/docs/LoRaWAN-General-Configuration/at-commands-downlink/
