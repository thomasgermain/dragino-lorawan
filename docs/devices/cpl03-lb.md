# CPL03-LB protocol and integration contract

This reference covers the CPL03-LB application protocol, not firmware updates or
all Dragino devices. The source is the [CPL03-LB/LS manual][manual], with
cross-checks against the [v1.1.1 vendor codec][codec] and [generic commands][generic].
Examples are protocol vectors unless explicitly identified as device captures.

## Live data and reported configuration

`work_mode` is established by a valid live frame, not by a request or status
report. The established values remain `cpl01` (MOD1), `cpl03` (MOD2), and
`interrupt` (MOD3); `people` denotes MOD4. Data from a newer frame clears
incompatible readings. `None` means unknown, absent, or inapplicable; it does
not mean false or zero. Equal receive times are accepted in arrival order.
Configuration and diagnostic fields have independent receive times, so a newer
status report does not suppress an older but otherwise fresh live measurement.
`value_received_at(name)` and `metadata_received_at(name)` return the last
accepted receive time, or `None`. These times are network receive times, not
proof that a particular command was applied.

`supports_interrupt_mode`, `supports_report_on_change`, and
`supports_people_counting` expose firmware-threshold hints as `bool | None`;
they are `None` when firmware is unknown. They are not proof that the hardware
supports a particular wiring or command. A live mode is still reported when
firmware is unknown or contradicts the documented minimum.

| Feature | Minimum firmware | Mode | Uplink | Evidence and limitations |
| --- | --- | --- | --- | --- |
| Contact, alarm occurrence, total count, duration and device time | Not specified | MOD1 | FPort 2, 11 bytes | Reported; alarm occurrence is distinct from the configured timeout. |
| Three counts, cumulative/partial, calculation and periodic flags | Not specified | MOD2 | FPort 6, 10 bytes; 11 with ROC | Reported; values are not converted into cumulative totals. |
| ROC flags | 1.1.1 | MOD2 | FPort 6 byte 10 | Raw bits; the manual contradicts itself about polarity. |
| Contact levels and individual triggering inputs | 1.1.0 | MOD3 | FPort 7, documented 11 bytes | All nonempty lengths remain accepted for compatibility. Bits 0/2/4 are levels and 1/3/5 are trigger flags; trailing bytes are exposed as uninterpreted hex. No native duration or documented history. |
| Directional counts, count mode, periodic/calculation flags and time | 1.1.3 | MOD4 | FPort 8, 11 bytes | Manual only: the published official codec does not implement FPort 8. Live frames are decoded even when firmware is unknown. Counts do not reliably establish occupancy; sequential single-channel PIR sensing has limitations. |
| Configuration | Not specified | All | FPort 4, exactly 11 bytes | `26 02` requests a report. Longer and shorter layouts are rejected rather than silently sliced. |
| Model, firmware, band, applicable sub-band, battery voltage | Not specified | All | FPort 5, exactly 7 bytes | `26 01` requests a report. Voltage is not a battery percentage. |
| Historical records | Not specified | MOD1/MOD2 | FPort 3, 11 bytes per record | Unsupported by this library; history frames do not update live readings. MOD4 history format is not verified. |

FPort 4 reports only TDC seconds, Disalarm, Keep status, Keep time seconds, raw
PA8/PA4/PB15 trigger selectors, and repeat-alarm interval minutes. Its selector
descriptions conflict with newer mode-specific trigger commands, so selectors
are deliberately not interpreted. The report does **not** contain work mode,
trigger delay, ROC thresholds, 5V duration, LBT, random offset, or people-count
delay. These must not be presented as confirmed by a configuration response.
`timeout_alarm_enabled` is derived only from a reported nonzero timeout; it is
not an alarm occurrence or a statement that the current mode supports alarms.

The typed property names are `contact_open`, `alarm`, `pulse_count`,
`last_duration` (seconds); `pa8_count`, `pa4_count`, `pb15_count`;
`pa8_open`, `pa4_open`, `pb15_open`, and their corresponding `_triggered`
properties; and `pa8_to_pa4_count`, `pa4_to_pa8_count`. Common live metadata is
`counts_are_cumulative`, `tdc_interval`, `calculate_flag`, `trigger1_mode`,
`roc_flags`, `roc_byte`, and `device_time_seconds`. The latter is a raw Unix
timestamp: zero means an unset clock, and a nonzero value is not proof of clock
accuracy. MOD1 and MOD4 supply it.

Configuration properties are `reporting_interval_seconds`,
`event_reporting_disabled`, `timeout_alarm_monitored_open`,
`timeout_alarm_seconds`, `timeout_alarm_enabled`,
`timeout_alarm_repeat_interval_minutes`, and `pa8_trigger_selector`,
`pa4_trigger_selector`, `pb15_trigger_selector`. Diagnostics are
`sensor_model`, `firmware_version`, `frequency_band`, `sub_band` (`None` for
the codec's `0xFF` sentinel), and `battery_voltage` in volts.

## Application commands

The table classifies readback as **reported** (FPort 4 or 5),
**observable** (a later live frame), or **write-only** (no documented
configuration readback). Firmware minima not stated by the manual are marked
`—`. Every command below is enqueued through `lorawan-connection` on FPort 2.
Integers must not be booleans.

| API | Minimum firmware; mode | Wire bytes, range and units | Readback / caveat |
| --- | --- | --- | --- |
| `async_request_device_status()` | —; all | `26 01` | FPort 5 reports diagnostics. |
| `async_request_configuration()` | —; all | `26 02` | FPort 4 reports only the fields listed above. |
| `async_set_work_mode(mode)` | —; all | `0A 01` or `0A 02` | Observable from a later live frame; no MOD3/MOD4 write until their encodings are verified. |
| `async_set_reporting_interval(seconds)` | —; all | `01` + uint24 seconds, 1..16777215 | Reported by FPort 4; zero is conservatively rejected. AT+TDC uses milliseconds. |
| `async_set_power_output_duration(milliseconds)` | —; all | `07` + uint16 ms, 0..65535 | Write-only; affects external 5V power. |
| `async_set_timeout_alarm(monitored_open, seconds)` | —; MOD1 | `A9` + state byte + uint16 seconds, 0..65535 | Reported in FPort 4; zero disables the timeout. State is electrical, not a UI polarity preference. |
| `async_set_timeout_alarm_repeat_interval(minutes)` | —; MOD1 | `0C` + uint8 minutes | Reported; zero disables repetition, not the underlying timeout. |
| `async_set_event_reporting(enabled)` | —; MOD1 | `A7 00` enabled, `A7 01` disabled | FPort 4 reports the inverse, `event_reporting_disabled`. |
| `async_set_mod2_trigger(channel, rising, delay_milliseconds)` | 1.1.3; MOD2 | `A4` + channel 1..3 + edge 0/1 + uint16 ms | Selector reported; delay write-only. `0` is falling, `1` rising; delay qualifies the input, not a send cooldown. |
| `async_set_count_mode(cumulative)` | —; MOD1/MOD2 | `0B 00` cumulative, `0B 01` partial | Observable in live data; partial counts and duration reset behavior must not be reconstructed as cumulative. |
| `async_set_calculate_flag(flag)` | —; MOD2 | `A5` + 0..7 | Observable in live data; the library does not invent a calculation meaning. |
| `async_set_count(channel, count)` | —; MOD1 channel 1, MOD2 channels 1..3 | `A6` + channel + uint24 count | Observable in live data. The manual's explanatory examples disagree; the explicit byte vectors were used. |
| `async_clear_counts()` | —; MOD1/MOD2 | `A6 01` (two bytes) | Observable in live data; affects all counters. This is distinct from the five-byte `A6 01` count setter. |
| `async_set_report_on_change(enabled, pa8_threshold, pa4_threshold, pb15_threshold)` | 1.1.1; MOD2 | `A8` + enable + three uint16 thresholds | Write-only thresholds; the manual uses zero in examples without clearly specifying its semantics. Raw ROC bits are reported in 11-byte live frames. |
| `async_set_random_time_offset(seconds)` | 1.1.4; all | `0F` + uint8 seconds | Write-only. The manual applies it to periodic TDC and additionally MOD1 interrupt events; it is not an interrupt lockout. |
| `async_set_time_sync(enabled)` | —; all | `28 00` or `28 01` | Write-only; no timeout or confirmation of a synchronized device clock is implied. |

Setters gate mode-dependent commands on the *observed* live mode, not a
requested mode. Firmware-gated commands require a recognized reported version.
After a work-mode command starts submission, mode-dependent commands and further
mode changes are blocked until a fresh live report received after submission
finishes reports the requested mode. Old-mode reports, configuration, status,
and history cannot release this block. Reported properties are never changed by
the request. Cancellation or an uncertain submission failure keeps the block;
local rejection because the device is closed or has no sender does not.
Queueing, transmission, or ACK cannot confirm a setting; a later FPort 4
response confirms only its reported fields. Counter resets and rollovers are
device measurements, not errors to be silently adjusted.

### Documented but not exposed

* MOD1/MOD3 trigger setters: the modern mode sections and legacy table disagree
  about command lengths and selectors, so their safe firmware dispatch is not
  established. MOD2 uses the newer five-byte form above.
* MOD4 trigger, count-mode and counter-write applicability is not sufficiently
  established for control; the directional *measurements* remain supported.
* People-count delay (`0D` + uint16 ms, MOD4, 1.1.3+) and LBT (`0D` + uint8,
  1.1.4+) reuse an opcode. The manual does not establish dispatch by length;
  neither command is exposed. LBT must never be sent to 1.1.3.
* The manual gives `28 01 08` and `28 01 F4` time-zone examples but does not
  establish the accepted range. It gives timestamp example `30 60 13 7A FD 00`
  without explaining the final byte. PNACKMD and SYNCTDC are described as AT
  settings, but the reviewed generic command reference does not establish
  their CPL03 downlink encodings. Datalog control is likewise not exposed
  without a verified command. Time synchronization is not disabled by default.
* The vendor documents radio configuration, credentials, region/band,
  factory reset, BLE/UART, and OTA operations outside this application
  surface. Those potentially disruptive or security-sensitive operations are
  intentionally not provided as generic arbitrary commands.

## Transport

The existing CPL03 status request uses downlink FPort 2; retaining that port
avoids silently changing its public behavior. The user has observed FPort 1
working, but the vendor material reviewed does not resolve a single mandatory
command port. Commands enqueue without waiting for an ACK and never mutate
reported properties; completion means queue submission, not delivery, ACK, or
configuration confirmation. Transport exceptions and cancellation propagate.

Mode changes, count writes/resets, output power, radio settings, and alarm
changes can affect a live installation.
App/session keys, region changes, factory reset, OTA flashing, Bluetooth/UART
operations, and a raw arbitrary-command API are outside this library's ordinary
application controls.

[manual]: https://docs.dragino.com/docs/LoRaWAN-End-Node/door-water-leak-contact-sensors/cpl03-lb/
[codec]: https://raw.githubusercontent.com/dragino/dragino-end-node-decoder/10bf1cd8254edc0450b4fd96525312f4479b4819/CPL03-LB/CPL03-LB_ChirpstackV4_v1.1.1_decoder.txt
[generic]: https://docs.dragino.com/docs/LoRaWAN-General-Configuration/at-commands-downlink/
