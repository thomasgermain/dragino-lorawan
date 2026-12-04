# LDS02 protocol and integration contract

This reference covers the LDS02 door sensor. It
uses the [LDS02 manual][manual], the [legacy codec][legacy-codec], and the
[1.8.2 codec][edc-codec]. The [generic command reference][generic] requires a
compatible LoRaWAN stack and does not by itself establish LDS02 support.
Examples are synthetic protocol vectors, not hardware captures.

## Live data and reported configuration

All reported fields are in `values`; the reviewed LDS02 sources do not specify
a firmware or configuration uplink. `None` means unknown or inapplicable,
not zero or false. `value_received_at(name)` returns the network receive time
of each accepted value, not the measurement time. Fields merge independently;
older reports cannot replace newer fields, and equal timestamps are accepted
in arrival order. EDC reports do not set the contact mode or door state, and
cannot suppress a fresh contact report merely by arriving later.

| Feature | Minimum firmware; mode | Uplink and properties | Evidence and limitations |
| --- | --- | --- | --- |
| Door and battery | Not stated; door | FPort 10, exactly 10 bytes; `work_mode="door"`, `active`, `battery_voltage` in volts | Manual 4.3.1: byte 2 is `01`; byte 0 bit 7 is open, low 14 bits of bytes 0-1 are millivolts. |
| Door count and duration | Not stated; door | Bytes 3-5 `event_count` and 6-8 `last_duration` (minutes), unsigned big-endian | Manual 4.3.1. Device-reported counts can reset or roll over; no cumulative count is invented. |
| Alarm occurrence | Not stated; door or combined | Byte 9 bit 0, `alarm` | Manual 4.6 says it indicates a timeout occurrence, although its 4.3.1 table says it is only used by LWL02. Preserved for compatibility; it is not alarm enablement. |
| Combined contact and leak | Not stated; combined | FPort 10, exactly 10 bytes; byte 2 `03`, `work_mode="combined"`, `active` is door bit 7 and `water_leak` is bit 6 | Legacy codec. The LDS02 manual describes only mode `01`. In combined mode count and duration are unknown; a later door report clears `water_leak`. |
| EDC selector and count | 1.8.2; EDC | FPort 7, exactly 5 bytes; `edc_count_mode` is `open` or `close` from byte 0 bit 7, `edc_count` is bytes 2-4 unsigned big-endian; battery uses low 14 bits | Manual 4.3.2 and 4.7, 1.8.2 codec. Selector indicates which count is reported, not current door state. It is not authoritative confirmation of EDC disablement. |
| Configuration and diagnostic reports | Not established | Unsupported | No documented LDS02 report for settings, firmware, model, band or sub-band. |
| Trigger reason, device clock and history | Not established | Unsupported | No documented LDS02 reason bits, clock, history uplink or replay marker. A replay indistinguishable from an FPort 10 report cannot be detected. |

`supports_edc` compares a reported `firmware_version` to 1.8.2 and is
`None` without a recognized version. No reviewed LDS02 uplink reports that
version, so this library normally leaves the capability unknown. A valid EDC
report is still decoded when firmware is unknown. Other FPort 10 mode values
and wrong lengths on FPorts 7 or 10 raise `ValueError` in direct decoding; live
handling ignores the malformed frame. Unsupported ports return an empty
payload. Reserved bits are not interpreted.

`battery_percentage` is the inherited voltage-based estimate clamped to
2.1-3.1 V, not a reported state of charge. An EDC report updates battery and its
own count only; it does not clear the last contact readings or imply the
current EDC configuration. The selector and count refer to the same most
recent accepted EDC report.

## Application commands

Commands require integers rather than booleans. Door-specific commands require
an observed `work_mode="door"` because the manual does not establish their
applicability to combined mode. No firmware minimum is stated for these
commands. They use the transport below and never mutate reported values.

| API | Mode | Bytes, bounds and units | Readback |
| --- | --- | --- | --- |
| `async_set_reporting_interval(seconds)` | All | `01` + uint24 big-endian seconds, 1..16777215; `01 00 00 3c` sets 60 seconds | Write-only; zero is conservatively rejected. |
| `async_reset_count()` | Observed door | `a6 01`; resets count and duration | Observable in a later door report, not confirmed by submission. |
| `async_set_event_reporting(enabled)` | Observed door | `a7 00` enables and `a7 01` disables open/close event uplinks; `enabled` must be bool | Write-only; this is separate from timeout-alarm occurrence. Disabling events is also a documented EDC prerequisite. |
| `async_set_open_timeout_alarm(seconds)` | Observed door | `a9 01` + uint16 big-endian seconds, 1..65535; zero uses documented disable vector `a9 00 00 00` | Write-only. A later alarm bit is an occurrence, not configuration readback. |
| EDC mode, selector and threshold | Unsupported | Manual 4.7: firmware 1.8.2+, `02` + selector 0/1 + uint24 threshold | FPort 7 reports a selector and count, not the threshold or an authoritative disabled state. |
| Set initial count | Unsupported | Manual 4.8: firmware 1.8.2+, `aa` + uint24 in normal mode, or `aa` + selector + uint24 in EDC mode | The correct length depends on an unconfirmed EDC setting. |
| Combined-mode changes, configuration/status requests, time sync | Unsupported | No LDS02-specific safe command and report established | No configuration or diagnostic readback. |

## Documented but not exposed

* **EDC and count writes:** the firmware minimum cannot be verified from an
  LDS02 uplink, and an EDC report cannot confirm an EDC disable or threshold.
  There is no safe mode-transition confirmation or way to choose the `aa`
  command length reliably. No pending-mode guard or EDC setter is exposed.
* **Timeout details:** the manual explicitly demonstrates monitoring the open
  state and disabling the alarm; it does not establish closed-state monitoring
  semantics or the meaning of every possible reserved selector. The timeout
  width permits 1..65535 seconds, but the manual does not specify a narrower
  device range.
* **History and time:** no LDS02 history records, polling, clock or
  synchronization command are established. History is not merged into live
  state when distinguishable by port.
* **Radio and maintenance:** confirmed uplink selection, ADR/data rate,
  frequency band, credentials, reboot, factory reset, firmware flashing and
  serial access are not ordinary application controls. No arbitrary raw
  command API is provided.

## Transport

Commands enqueue on downlink FPort 1 without waiting for an ACK. The LDS02
manual gives payloads but does not state a mandatory downlink port; FPort 1 is
the application-port convention used here, not a verified requirement for all
firmware. Queue submission, TX and ACK do not confirm application. Errors and
cancellation propagate. Sending a command does not change `values`.

The inherited `rssi` and `snr` describe the strongest gateway reception on the
latest applicable uplink with RSSI, not device-reported measurements. Signal
updates are independent of decoding, so ignored or malformed frames can update
them. Device instances are independent; listeners observe accepted changes and
a closed instance ignores further events.

## Sources

* [LDS02 manual][manual], sections 1.6, 4.3.1-4.3.2, 4.4 and 4.6-4.8.
* [Legacy LDS02 codec][legacy-codec] and [firmware 1.8.2 codec][edc-codec],
  pinned to vendor repository revision `10bf1cd8254edc0450b4fd96525312f4479b4819`.
* [Generic command reference][generic], applicable only to a compatible stack.

[manual]: https://docs.dragino.com/docs/LoRaWAN-End-Node/door-water-leak-contact-sensors/lds02/
[legacy-codec]: https://raw.githubusercontent.com/dragino/dragino-end-node-decoder/10bf1cd8254edc0450b4fd96525312f4479b4819/LDS02/lds01_02_Decoder_Chirpstack_V4_v1.5.txt
[edc-codec]: https://raw.githubusercontent.com/dragino/dragino-end-node-decoder/10bf1cd8254edc0450b4fd96525312f4479b4819/LDS02/LDS02_Decoder_1.8.2.txt
[generic]: https://docs.dragino.com/docs/LoRaWAN-General-Configuration/at-commands-downlink/
