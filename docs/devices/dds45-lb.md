# DDS45-LB protocol reference

This reference covers the DDS45-LB application protocol, not firmware updates or
all Dragino devices. Examples are protocol vectors unless explicitly identified
as device captures.

## Live data and reported configuration

The DDS45-LB has a single work mode; no mode is established or cleared.
`None` means unknown, absent, or invalid; it does not mean false or zero.
Reports are merged per field by network receive time, and equal receive times
are accepted in arrival order. `value_received_at(name)` and
`metadata_received_at(name)` return the last accepted receive time or `None`.

| Feature | Minimum firmware | Mode | Uplink | Evidence and limitations |
| --- | --- | --- | --- | --- |
| Battery voltage | Not specified | All | FPort 2 bytes 0-1; FPort 5 bytes 5-6 | Reported in volts from millivolts. The live value is masked with `3FFF` as in the official codecs; the status value is not. It is not a battery percentage. |
| Distance | Not specified | All | FPort 2 bytes 2-3 | Unsigned big-endian millimetres. The manual uses 0 for a missing sensor and for targets closer than 30 mm, so 0 is `None`. Values outside the specified 30..4500 mm range are retained. |
| Interrupt occurrence | Not specified | All | FPort 2 byte 4 | `0x00` normal and `0x01` interrupt uplink. It reports that this packet was triggered by the interrupt pin, not that interrupt mode is enabled or the pin's electrical state. |
| DS18B20 probe temperature | Not specified | All | FPort 2 bytes 5-6 | Signed big-endian tenths of a degree Celsius. No disconnected-probe sentinel is specified, so the reported value is kept as is. |
| Ultrasonic sensor detection | Not specified | All | FPort 2 byte 7 | `0x01` detected and `0x00` not detected, independent of the distance field. |
| Device status | Not specified | All | FPort 5, 7 bytes | Sensor model `0x28`, firmware version, raw frequency band 1..14 and sub-band. The generic reference describes a 5-byte reply; the manual's 7-byte layout is used and is confirmed by a device capture. |
| History | Not established | All | FPort 3 ignored | The datalog record layout is not documented for this model. Replies never update live readings. |

FPort 2 frames must be exactly 8 bytes and FPort 5 frames exactly 7 bytes.
Interrupt and sensor flag bytes must be 0 or 1. Status reports for another
sensor model or an unknown band are rejected. Invalid direct decoding raises
`ValueError`; the live device discards the entire malformed frame. Unsupported
ports return an empty payload.

The typed live properties are `distance` (millimetres), `battery_voltage`
(volts), `temperature` (degrees Celsius), `interrupt`, and `sensor_detected`.
`interrupt_at` is the receive time of the latest accepted report for which
`interrupt` is true. Status reports supply `firmware_version` metadata and the
raw `sensor_model`, `frequency_band`, and `sub_band` (`FF` is `None`).

No firmware change log is published for this model, and the manual states no
firmware minimum for any feature. The model therefore exposes no capability
properties and gates no command on firmware.

## Application commands

The table classifies readback as **reported**, **observable** (a later live
frame), or **write-only** (no documented configuration readback). Firmware
minima not stated by the manual are marked `—`. Every command below is enqueued
through `lorawan-connection` on FPort 2. Integers must not be booleans.

| API | Minimum firmware; mode | Wire bytes, range and units | Readback / caveat |
| --- | --- | --- | --- |
| `async_request_device_status()` | —; all | `26 01` | Reported by the FPort 5 status uplink. |
| `async_set_reporting_interval(seconds)` | —; all | `01` + uint24 big-endian seconds, 1..16777215 | Write-only. Example 1200 seconds: `010004b0`. Zero is conservatively rejected; the maximum is a wire-width limit. AT+TDC uses milliseconds. |
| `async_set_interrupt_mode(mode)` | —; all | `06 00 00` + mode: 0 disabled, 1 both edges, 2 falling edge, 3 rising edge | Write-only. Interrupt uplinks are observable, the configured mode is not. |
| `async_set_time_sync(enabled)` | —; all | `28 01` enabled, `28 00` disabled | Write-only. The generic reference applies it after a reset or a `26 01` request. |

Setters do not change reported properties when queued or transmitted.
Queueing, transmission, or ACK cannot confirm a setting.

## Unsupported commands

Confirmed-uplink settings are not exposed: the generic reference documents a
1-byte and a 3-byte `05` layout for different firmware generations, and the
layout used by this model is not established. Datalog polling (`31`), PNACKMD
(`34`) and time setting (`30`, whose trailing byte is not documented) are not
exposed because history is not decoded. The time-synchronization interval has
no documented downlink. Radio settings, debug mode, reset, firmware
maintenance, and raw commands are not exposed.

## Transport

The manual does not state a downlink FPort. Commands use FPort 2; a status
request on FPort 2 is confirmed by a device capture. Commands do not wait for
application ACKs: the device is Class A and receives a queued command only
after its next uplink, 20 minutes apart by default. Transport exceptions and
cancellation propagate.

Interval, interrupt and time-synchronization changes affect a live
installation. They should not be sent casually or used as a reset or recovery
mechanism.

## Sources

* [DDS45-LB manual][manual], sections 1.2, 2.3, 2.4, 2.6, 3.3 and 6.5
* [Official ChirpStack v4 decoder][codec], pinned to
  `c7ef0db4b470fcf856f8695118a09489861613d0`
* [TTN device repository codec][ttn-codec], pinned to
  `e0262214c074a533b47ef15e37af039f3a726f97`
* [Dragino generic downlink command reference][generic], sections 4.1, 4.4,
  4.6, 6.1 and 7.26

[manual]: https://wiki.dragino.com/docs/LoRaWAN-End-Node/distance-level-detection/dds45-lb/
[codec]: https://github.com/dragino/dragino-end-node-decoder/blob/c7ef0db4b470fcf856f8695118a09489861613d0/DDS45-LB/DDS45-LB_ChirpstackV4_Decoder.txt
[ttn-codec]: https://github.com/TheThingsNetwork/lorawan-devices/blob/e0262214c074a533b47ef15e37af039f3a726f97/vendor/dragino/dds45-lb.js
[generic]: https://docs.dragino.com/docs/LoRaWAN-General-Configuration/at-commands-downlink/
