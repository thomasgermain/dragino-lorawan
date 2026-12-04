# LHT52 protocol and integration contract

This reference covers the LHT52 temperature and humidity sensor and
its optional AS-01/DS18B20 probe.
The [LHT52 manual][manual] is the protocol source,
cross-checked against the [official TTN codec][codec] and [generic commands][generic].
Examples are protocol vectors, not claims of hardware verification.

## Live data and reported configuration

`None` means unknown, absent, or inapplicable; it does not mean zero or false.
The sensor supplies no battery voltage in its live measurements. Diagnostic
reports and measurements have independent field freshness, and equal receive
times are applied in arrival order. `value_received_at(name)` and
`metadata_received_at(name)` return the last accepted network receive time for
the named field, or `None`.

| Feature | Minimum firmware | Uplink | Evidence and limitations |
| --- | --- | --- | --- |
| Internal `temperature` and `humidity` | Not specified | FPort 2, 11 bytes, bytes 0-3 | Signed Celsius at 0.01-degree resolution and humidity percent at 0.1-percent resolution; humidity outside 0-100% is rejected. |
| AS-01 `external_temperature` and `external_sensor_disconnected` | Not specified | FPort 2, bytes 4-6 | Selector `01` identifies the probe. Temperature is signed Celsius at 0.01-degree resolution; `7FFF` means disconnected and clears the temperature. |
| `external_sensor_type` and `external_sensor_raw` | Not specified | FPort 2, bytes 4-6 | The selector and unsigned 16-bit field are retained even for unknown types. Only type `01` is interpreted; other types clear the AS-01 temperature and disconnected flag. Older versions interpreted all selectors as AS-01. |
| `device_time_seconds` | Not specified | FPort 2, bytes 7-10 | Raw unsigned Unix sampling time in seconds. Zero is an unset clock; a nonzero value does not prove that the clock is accurate. |
| `external_sensor_id` | Not specified | FPort 4, exactly 8 bytes | Last reported DS18B20 ID as 16 lowercase hex digits, stored in metadata. An old ID does not prove a probe is still connected; no undocumented ID sentinel is assumed. |
| `sensor_model`, `firmware_version`, `frequency_band`, `sub_band`, `battery_voltage` | Not specified | FPort 5, exactly 7 bytes | Model must be `09`; firmware is metadata, voltage is in volts. Band and sub-band are raw identifiers, not a battery percentage or a regional configuration API. |
| Alarm occurrence and enablement | Not specified | No identified field in the documented live or status frames | Not reported by this library; an out-of-range temperature is not proof of an alarm occurrence or enabled alarm mode. |
| Reporting interval, confirmation mode, alarm interval and thresholds | Not specified | No documented configuration-report layout | Not reported; the device-status reply does not contain these settings. |
| Datalog/history | Not specified | FPort 3, 11 bytes per record | Not exposed; historical frames never update live readings. |

The manual calls the `23 01` response a node configuration report, but its
FPort 5 layout contains only the diagnostics above. A probe ID response likewise
does not report settings. The manual's sub-band range is narrower than a
published reference vector, so the raw byte is preserved without rejecting
otherwise valid status reports.

For compatibility with the existing decoder and the vendor codec, any FPort 2
payload whose length is not 11 is treated as an unsupported reset/poll response
and returns an empty payload. The wire format does not distinguish these from a
truncated or oversized measurement by length alone. Malformed FPort 4 and 5
reports, a wrong status model, and invalid humidity raise `ValueError` on direct
decoding; live event handling ignores those reports.

## Application commands

Readback is **reported** by a later diagnostic frame or **write-only** when no
documented response exposes the setting. The manual does not state firmware
minima for these commands, so no firmware capability threshold is invented.
Integers must not be booleans. Commands do not change reported properties.

| API | Minimum firmware; mode | Wire bytes, range and units | Readback / caveat |
| --- | --- | --- | --- |
| `async_request_device_status()` | Not specified; all | `23 01` | Reported by FPort 5; it does not report configuration settings. |
| `async_request_external_sensor_id()` | Not specified; all | `23 02` | Reported by FPort 4; it does not establish current connectivity. |
| `async_set_reporting_interval(seconds)` | Not specified; all | `01` + uint24 big-endian seconds, 1..16777215; for example `01 00 01 2C` is 300 seconds | Write-only. Zero is rejected; the maximum is the wire-width limit, not a separately documented operating limit. AT+TDC uses milliseconds. |
| `async_set_confirmed_uplinks(enabled)` | Not specified; all | `05 00` disabled, `05 01` enabled | Write-only. The boolean controls future sensor uplinks, not confirmation of this downlink. |

The LHT52 manual specifies the two-byte `05` command. The generic reference
also describes a different, longer form for a newer stack, but does not map
that stack to an LHT52 firmware version. This library does not guess such a
mapping. In particular, generic `26 01` must not be used to request LHT52
status: the LHT52 manual assigns `26` to rejoin timing instead.

## Documented but not exposed

* Alarm-mode control (`A5`, or the combined `AA` mode/interval/threshold
  command) is not exposed. The documented reports do not authoritatively
  identify the active alarm mode, so a safe pending-mode guard could not be
  confirmed. The manual also says the mode change requires a reset.
* Alarm-check interval and temperature thresholds are not exposed. The
  manual's command table calls `A7 00 02` an interval setter, while its
  [example screenshot][alarm-example] uses `A6 00 02` for the interval and
  `A7 00 0F 00 32` for the temperature range. Firmware/length dispatch and
  negative-threshold encoding are not established.
* History polling and replay, time setting/synchronization, and generic
  configuration readback have no supported LHT52-specific contract here.
  The manual documents history polling and AT clock access, but neither proves
  a safe live-state or time-setting API.
* Offline detection (`32`), rejoin timing (`26`), radio and region settings,
  credentials, factory reset, BLE/UART, firmware flashing and arbitrary raw
  commands are outside ordinary application controls. Firmware after v1.1
  changes the documented offline-detection defaults; those defaults are not
  inferred as reported settings.

## Transport

Commands are enqueued on downlink FPort 1, as shown by the LHT52 manual's
examples. Those examples use confirmed downlinks; this library submits
unconfirmed downlinks without waiting indefinitely for an ACK. Queue
submission, transmission, or an ACK does not prove that a command was applied.
Transport errors and cancellation propagate.

No alarm-mode setter is exposed, so there is no pending-mode transition to
confirm or automatically recover. Interval and confirmation changes still
affect device operation and battery use.

## Sources

* [LHT52 manual][manual], sections 2.4, 2.6, 2.7, 3.1 and 6.6; see also its
  [alarm downlink example screenshot][alarm-example].
* [Official LHT52 TTN codec][codec], pinned to
  `10bf1cd8254edc0450b4fd96525312f4479b4819`.
* [Dragino generic AT and downlink reference][generic], including its
  stack-specific confirmation formats.

[manual]: https://docs.dragino.com/docs/LoRaWAN-End-Node/temperature-humidity-sensors/lht52/
[alarm-example]: https://docs.dragino.com/assets/images/image-20220621114109-17-8cc197569cca5ef08d46bfdce812eaca.png
[codec]: https://github.com/dragino/dragino-end-node-decoder/blob/10bf1cd8254edc0450b4fd96525312f4479b4819/LHT52/LHT52_TTN_v1.0.txt
[generic]: https://docs.dragino.com/docs/LoRaWAN-General-Configuration/at-commands-downlink/
