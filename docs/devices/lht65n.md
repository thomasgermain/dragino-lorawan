# LHT65N protocol and integration contract

This reference covers the LHT65N/S application protocol. The
[device manual][manual], [official codec][codec], and [generic commands][generic]
are the sources; examples below are protocol vectors, not hardware captures.

## Live data and reported configuration

`None` means unknown, absent, or inapplicable, not zero or false. Live probe
mode is the raw `external_sensor_type` selector; changing it clears readings
from the previous probe mode. Partial reports in the same mode retain fields
they did not supply. Configuration, diagnostics, probe IDs and live reports
have independent field freshness. An older live mode cannot replace a newer
one; equal receive times are applied in arrival order. `value_received_at(name)`
and `metadata_received_at(name)` give the last accepted network receive time.

`supports_external_modes`, `supports_alarm_configuration`, and
`supports_additional_probe_ids` are firmware hints; they are `None` when the
firmware is unknown. A live reading is not suppressed because its firmware
version is unknown or older than a documented minimum.

| Feature | Minimum firmware; selector | Uplink | Evidence and limitations |
| --- | --- | --- | --- |
| `temperature`, `humidity` | Not specified; live modes | FPort 2, bytes 2-5 | Internal Celsius / 100 and percent / 10. Humidity outside 0-100% is rejected. |
| `battery_voltage`, `reported_battery_status` | Not specified; except 9/10 for voltage | FPort 2, bytes 0-1 | Voltage in volts and raw status 0-3. Voltage is also reported by FPort 5; neither is a battery percentage. |
| `external_sensor_type`, `external_status_flags` | Not specified; live modes | FPort 2, byte 6 | Low nibble is the raw selector; bits 4-5 are retained as a mask. Bits 6-7 mark history or replay and prevent live updates. Unknown selectors retain common readings without inventing probe data. |
| `external_temperature`, `external_sensor_disconnected` | 1: not specified; 2: 1.3.0; 11: 1.4.1 | FPort 2, bytes 7-8 | DS18B20, TMP117 and SHT31 temperature in Celsius / 100. `7FFF` clears the reading and reports disconnected. |
| `external_humidity` | 1.4.1; 11 | FPort 2, bytes 9-10 | SHT31 percent / 10. Disconnection clears both probe readings; otherwise humidity above 100% is rejected. |
| `external_input`, `external_interrupt`, `external_count` | 1.3.0; 4 | FPort 2, 11 or 15 bytes | Electrical input level and interrupt reason are separate flags, each 0/1. The accepted 15-byte variant adds a 24-bit count at bytes 9-11; an 11-byte update does not invent or reset a count. |
| `illuminance`, `external_voltage` | Not specified; 5/6 | FPort 2, bytes 7-8 | Illuminance in lux; ADC in volts. The ADC's practical range is hardware-dependent. |
| `external_count` | 8: 1.3.0; 7: not specified | FPort 2, bytes 7-10 | Selector 7 carries 16 bits, selector 8 carries 32 bits. Values are reported counts; no synthetic accumulation is performed. |
| External temperature, battery status, time and time flags | 9: not specified; 10: 1.3.2 | FPort 2, 11 bytes | Temperature occupies bytes 0-1, status is in byte 4, and `device_time_seconds` is the uint32 Unix time at bytes 7-10. No voltage is reported in this layout. `time_sync_ok` and `time_sync_requested` are bits 5 and 4. Zero time means unset; nonzero or a sync flag does not prove clock accuracy. |
| Probe identifiers | 0x10/0x20: 1.5.6; 0x15: not specified | FPort 2, 11 bytes | Codec layouts expose `sht31_sensor_id`, `tmp117_sensor_id`, and `ds18b20_sensor_id` as hex metadata, respectively. They do not prove current connectivity. Legacy `0F` ID frames remain ignored. |
| Model, firmware, band, sub-band, voltage | 1.4.0 | FPort 5, exactly 7 bytes | `sensor_model` must be `0B`, `firmware_version` is metadata, `frequency_band` is raw, and `sub_band` is `None` for `FF`. Unknown bands are preserved. |
| Threshold or fluctuation alarm configuration | Modern alarm mode: 1.3.1; see ambiguity below | FPort 8, 6 or 3 bytes | `alarm_mode` 1 reports `alarm_sample_interval_seconds` and `alarm_low_temperature`/`alarm_high_temperature` in Celsius / 100. Mode 2 reports the interval and `alarm_fluctuation_degrees`. Opposite-mode fields are cleared. |
| Alarm occurrence | Not specified | No identified live field | A measured threshold violation does not prove an alarm occurrence or that an alarm is enabled. |
| Interval, confirmation, probe-ID and time-sync settings | Not specified | No documented configuration-report fields | Write-only; a status or alarm configuration report does not confirm these settings. |
| Historical or replayed measurements | Not specified | FPort 2 history bits or FPort 3 | Unsupported; these frames never update live measurements. Multi-sample FPort 3 temperature lists are also unsupported. |

FPort 2 accepts 7 or 11 bytes for selector 0, 11 or 15 for selector 4, and
11 for other selectors. Other lengths of live frames and malformed known
status/configuration reports raise `ValueError` during direct decoding and are
ignored by live handling. Unsupported ports and unsupported FPort 8 alarm
layouts return an empty payload. The manual describes an all-zero history
response without a history flag; it is indistinguishable from an all-zero live
selector-0 frame, so the existing live interpretation remains.

The v1.5.6 codec uses complete byte values `10`, `20`, and `15` for ID
frames, while the manual also describes bits 4 and 5 as time flags. These
overlap potential selector-0/5 flag combinations; the codec's ID
interpretation takes precedence for those exact bytes. The manual's selector
table also writes some decimal selectors with a `0x` prefix; the codec's
`0B` and `0A` wire values are used here.

The manual gives `A5 FF` response examples for alarm modes 1 and 2, but no
complete response layouts for modes 0 and 3. Those responses are ignored; a
previously reported alarm configuration remains the last known report, not
proof that the current configuration is unchanged. The modern alarm section
says 1.3.1 while a later heading says 1.3.0, so queries are conservatively
gated at 1.3.1.

## Application commands

All commands use FPort 2, are queued without waiting for an ACK, and leave
reported values untouched. Integers reject booleans. **Reported** means a
subsequent report contains the field, **observable** means a later live frame
shows it, and **write-only** means no documented readback.

| API | Minimum firmware; mode | Wire bytes, range and units | Readback / caveat |
| --- | --- | --- | --- |
| `async_request_device_status()` | Existing API; all | `26 01` | FPort 5 reports diagnostics on 1.4.0+. |
| `async_request_alarm_configuration()` | 1.3.1; all | `A5 FF` | FPort 8 reports modes 1/2 as above; other layouts unsupported. |
| `async_set_reporting_interval(seconds)` | Not specified; all | `01` + uint24 big-endian seconds, 1..16777215; `01 00 01 2C` is 300 seconds | Write-only. Zero is rejected; maximum is the wire-width limit. AT+TDC uses milliseconds. |
| `async_set_confirmed_uplinks(enabled, max_retries, increment_frame_counter)` | DR-LWS-007 from 1.0; all | `05` + enable 0/1 + retries 0..7 + frame-counter flag 0/1; `05 01 07 00` | Write-only; all three options are explicit. This concerns future sensor uplinks, not a downlink ACK. |
| `async_set_time_sync(enabled)` | Not specified; all | `28 00` or `28 01` | Write-only. The generic reference says it takes effect after reset or `26 01`; neither is sent automatically. |
| `async_set_external_sensor_mode(mode, parameter=None)` | 1.3.0 for 2/4/8; otherwise not specified | `A2 01`, `A2 02`, or `A2 09` without parameter; `A2 04` + edge 1..3; `A2 06` + uint16 power duration ms; `A2 08 01` + edge 0/1 | Observable in a later live selector. Mode 4 edge: 1 both, 2 falling, 3 rising. Mode 8: 0 falling, 1 rising. Power duration is 0..65535 ms. |
| `async_set_count(count)` | 1.3.0; observed selector 8 | `A2 08 02` + uint32 big-endian count, 0..4294967295 | Observable in a later count. `A2 08 02 00 00 00 3C` sets 60. |
| `async_set_probe_id_reporting(enabled)` | Not specified; observed 1/9 | `A8 00` or `A8 01` | Write-only; future ID frames can report the ID, not the setting. |
| `async_set_sht31_id_reporting(enabled)` | 1.5.6; observed 11 | `A9 01 00` or `A9 01 01` | Write-only; future ID frames can report the ID. |
| `async_set_tmp117_id_reporting(enabled)` | 1.5.6; observed 2/10 | `A9 02 00` or `A9 02 01` | Write-only; future ID frames can report the ID. |

Mode-dependent controls require an observed selector; firmware-gated commands
require recognized reported firmware. Once external-mode submission starts,
another mode change and mode-dependent commands are blocked until a valid,
fresh live report received after submission finishes reports the requested
selector. Old, stale, malformed, history, status, configuration and ID frames
cannot release the guard. Cancellation or an uncertain submission failure
keeps it; definite local rejection because the device is closed or has no
sender releases it. There is no timer-based recovery or implied application.
If the device never emits the requested live selector, the guard stays active.

## Documented but not exposed

* Alarm-mode writes (`A5`, and the older `AA` layout), threshold, fluctuation,
  sampling and LED-alarm controls are not exposed. Alarm mode cannot be
  authoritatively confirmed by a fresh live selector, and firmware descriptions
  and mode-3 threshold examples conflict. FPort 8 readback does not establish
  the required live-mode confirmation.
* External-mode writes 10 and 11 are not exposed without explicit verified
  device-specific downlink vectors. Their live readings remain supported.
  The manual also gives conflicting `A2 07` and `A2 08` count examples; only
  the explicit 32-bit selector-8 form is exposed.
* Time-sync interval (`29`) lacks an established accepted range; direct clock
  setting (`30`) includes an unexplained final byte. Neither is guessed.
  Datalog configuration, clearing (`A3`), polling (`31`) and replay are not
  exposed without a shared history API.
* Radio/region and identity configuration, keys, factory reset, OTA,
  BLE/UART, and arbitrary raw commands are outside ordinary application
  configuration.

## Transport

The existing status request uses downlink FPort 2; the manual says command
FPort is unrestricted. The library preserves FPort 2 for all commands.
Queueing, transmission or ACK does not prove that the device applied a
setting. Transport errors and cancellation propagate. Probe mode, output
power, counting, confirmation, and synchronization changes can affect a live
installation.

## Sources

* [LHT65N/S manual][manual], sections 2.4, 2.6, 2.7 and 4.1-4.19.
* [Official LHT65N v1.5.6 ChirpStack codec][codec], pinned to
  `c7ef0db4b470fcf856f8695118a09489861613d0`; ID layouts and legacy selectors
  are codec evidence.
* [Dragino generic AT and downlink reference][generic], including the
  LHT65N/S stack mapping and confirmation-mode formats.

[manual]: https://docs.dragino.com/docs/LoRaWAN-End-Node/temperature-humidity-sensors/lht65n/
[codec]: https://github.com/dragino/dragino-end-node-decoder/blob/c7ef0db4b470fcf856f8695118a09489861613d0/LHT65N/LHT65N-ChiprstackV4-1.5.6_decoder.txt
[generic]: https://docs.dragino.com/docs/LoRaWAN-General-Configuration/at-commands-downlink/
