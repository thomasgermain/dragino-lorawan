# LHT65 protocol and integration contract

This reference covers the original LHT65, not the LHT65N/S or its other
variants. It uses the [LHT65 manual][manual], [older manual][old-manual],
[firmware notes][changelog], [vendor decoder][vendor-codec], and
[pinned TTS codec][tts-codec]. Examples are protocol vectors, not hardware
captures.

## Live data and reported configuration

Live sensor data arrives on FPort 2. A normal frame is 11 bytes; mode 0 also
accepts the seven-byte layout without an external value, as described in
manual section 2.4. Unknown external selectors retain their raw number and
the common readings, but their external values are not interpreted. Probe ID
and poll/history replies do not update live readings.

`external_sensor_mode` is the low four bits of the external selector in the
last accepted live frame. It is not a requested configuration. A newer live
frame clears external fields incompatible with its selector; equal timestamps
are accepted in arrival order, and older frames cannot overwrite newer values.
Properties are `None` when unknown or inapplicable. Historical records do not
become current values. Values omitted by a report, such as battery voltage in
timestamp mode, retain their last reported value.

| Feature | Minimum firmware; mode | Uplink and properties | Evidence / limitations |
| --- | --- | --- | --- |
| Built-in temperature and humidity | Not specified; all live modes | FPort 2 bytes 2-5: `temperature` in degrees Celsius, `humidity` in percent | Manual section 2.4; humidity outside 0-100% is rejected. |
| Battery | Not specified; all live modes | `reported_battery_status` 0-3; `battery_voltage` in volts except mode 9 | Section 2.4.2; status is not a percentage. Mode 9 carries status in the humidity word rather than voltage. |
| External connection | Not specified; modes other than 9 | Bit 7: `external_sensor_disconnected` | Requires the documented probe/cable wiring; this is not an alarm. |
| No external sensor | Not specified; 0 | Seven or 11 bytes | No external measurement. |
| DS18B20 | Not specified; 1 | Bytes 7-8: `external_temperature` in degrees Celsius | `7FFF` or a disconnected cable gives `None` for the temperature. |
| Interrupt input | Hardware serial constraint in manual section 2.4.8; 4 | Bytes 7 and 8: `external_input`, `external_interrupt` | Electrical level and event trigger are independent; nonzero is true, as in the vendor codec. |
| Illumination, ADC | Not specified; 5, 6 | Bytes 7-8: `illuminance` in lux, or `external_voltage` in volts | Manual sections 2.4.9-2.4.10. |
| Interrupt count | Mode 8 since 1.8.0; 7, 8 | Bytes 7-8 or 7-10: `external_count` | Raw unsigned 16- or 32-bit count; no synthesized total. |
| Timestamp and external temperature | 1.8.0; 9 | Bytes 0-1 temperature; bytes 7-10 `device_time_seconds`; selector bits 5/4 `time_sync_succeeded` / `time_sync_requested` | The mode-9 layout reuses the battery field and bit 7 is undefined. `7FFF` marks an unavailable probe. Zero time is unset; nonzero time does not establish clock accuracy. The flags report device bits, not guaranteed clock accuracy. |
| Firmware, radio diagnostics, configuration | Not established for original LHT65 | No typed readback | The reviewed material does not establish an original-LHT65 status model ID and complete report layout. LHT65N status formats must not be assumed. |
| Probe ID and datalog records | PID in 1.8.0; datalog in 1.8.0 | Selector 15 or bit 6 poll response | Not exposed; ignored rather than merged into live state. |

In timestamp mode `external_sensor_disconnected` is `True` for the `7FFF`
sentinel and otherwise `None`; bit 7 is undefined in that layout. This
corrects the prior interpretation of bit 7 as a cable state in mode 9.
Valid mode 8/9 live data is decoded even if firmware is unknown.

The original LHT65 does not report its firmware version. The capability
properties therefore rely on per-instance evidence from valid live frames:

| Property | `True` when | Otherwise |
| --- | --- | --- |
| `supports_external_modes` | Any live frame reported mode 4-9, so firmware is at least 1.7 | `None` |
| `supports_extended_external_modes` | Any live frame reported mode 8 or 9, so firmware is at least 1.8.0 | `None` |

The evidence persists for the model instance when the device later reports a
different mode. It is not persisted across instances and is never `False`.
Selectors 2, 3 and other unknown values prove nothing. A later firmware
downgrade cannot be detected.

## Application commands

Integers exclude booleans. Validation happens before sending. Queueing a
command does not mutate reported values or prove that the device applied it.

| API | Minimum firmware; mode | Wire bytes, range and units | Readback / caveat |
| --- | --- | --- | --- |
| `async_set_reporting_interval(seconds)` | Documented in old and 1.8 manuals; all | `01` + uint24 big-endian seconds, 1..16777215; e.g. `01 00 00 3C` for 60 s | Write-only. The manual recommends intervals over five minutes. `AT+TDC` uses milliseconds. Zero is rejected because its semantics are not established. |
| `async_set_external_sensor_mode(1)` | All; any | `A2 01` | `external_sensor_mode` confirms the mode. |
| `async_set_external_sensor_mode(4, edge)` | 1.7; requires `supports_external_modes` | `A2 04 <edge>`; 1 both edges, 2 falling, 3 rising; e.g. `A2 04 01` | Mode is confirmed by live data; edge is write-only. Hardware with SN above LHT65307029 is required. |
| `async_set_external_sensor_mode(5)` | 1.7; requires `supports_external_modes` | `A2 05` | Illumination mode. |
| `async_set_external_sensor_mode(6, milliseconds)` | 1.7; requires `supports_external_modes` | `A2 06` + uint16 big-endian, 0..65535 ms; e.g. `A2 06 03 E8` | ADC probe power duration before sampling is write-only. |
| `async_set_external_sensor_mode(8, edge)` | 1.8.0; requires `supports_extended_external_modes` | `A2 08 01 <edge>`; 0 falling, 1 rising | Mode is confirmed by live data; edge is write-only. |
| `async_set_external_sensor_mode(9)` | 1.8.0; requires `supports_extended_external_modes` | `A2 09` | DS18B20 with Unix timestamp. |
| `async_set_count(count)` | Reported mode 7 | `A2 07 02` + uint16 big-endian, 0..65535; e.g. `A2 07 02 00 3C` for 60 | Equivalent to `AT+SETCNT`; the next mode-7 live report shows the count. |

`A2 05` and `A2 09` follow the documented parameterless `A2 01` form for
`AT+EXT=5` and `AT+EXT=9`. Parameters are validated before firmware evidence,
pending state, or transport.

### Pending-mode safety

A mode request becomes pending when submission starts and blocks both
`async_set_count` and another mode request. The guard is released only by a
valid, accepted live frame received after submission finished, reporting the
requested mode as the newest merged `external_sensor_mode`. Stale frames,
old-mode frames, malformed frames, probe-ID frames and history replies do not
release it. It is cleared before observers are notified. Requesting the
current mode, for example to change the edge, is released by the next fresh
report of that mode; this does not prove that the parameter was applied.

A definite local rejection, because the model is closed or has no downlink
sender, releases the guard. Other queue errors, timeouts and cancellation keep
it, because the command may still have reached the network queue. There is no
timer-based release, retry or persistence. A new model instance starts without
a pending request.

## Documented but not exposed

| Feature | Minimum firmware; evidence | Reason |
| --- | --- | --- |
| Mode 0 and mode 7 selection | Section 3.2 lists `AT+EXT=7,<edge>` but no downlink example; mode 0 has none | The mode-7 edge downlink form is ambiguous because mode 8 uses `A2 08 01 <edge>` while `A2 07 02` sets the count. Opcode layouts are not guessed. |
| Mode 8 count write | `AT+SETCNT` in section 2.4.12 | No documented four-byte count downlink; `A2` is documented as 2 to 5 bytes. |
| Alarm mode, temperature limits and sampling | Since 1.5.0; firmware notes list `A5`, `A6`, `A7` | The reviewed sources do not establish complete downlink layouts and limits, and firmware cannot be verified. Alarm occurrence and enablement are not fabricated. |
| Probe-ID upload, `A8 00` / `A8 01` | 1.8.0; section 3.3 | Probe-ID frames are not decoded. |
| Status/configuration requests and firmware capabilities | Generic `26` commands depend on stack and device | Original-LHT65 model ID, report format and reliable version readback are not established. |
| Clock setting, `28` sync mode, `29` sync interval | Datalog since 1.8.0; sections 3.7-3.9 | Timestamp writes are not observable as configuration and the original report does not establish complete clock semantics. |
| History polling and storage management | Since 1.8.0; sections 2.6 and 3.7 | No shared history-event API; polling, decoding and destructive storage clearing are not exposed. |
| Confirmed uplinks, retry and online detection | Firmware notes: changed in 1.9.0 | Command lengths changed with firmware, which cannot be reliably established here. |
| Other radio/identity/security/maintenance | Manual and generic commands | Region, credentials, resets, OTA, BLE/UART, sleep, rejoin and raw commands are intentionally outside ordinary application controls. Opcode `07` also differs across firmware generations. |

## Transport

Commands are queued on FPort 2 as unconfirmed downlinks without waiting for an
ACK. The original manual's earlier command table permits any downlink
application port. Enqueue success is not delivery or configuration
confirmation. Transport errors and cancellation propagate, and there are no
retries or implicit mode changes.

## Sources

- [LHT65 manual, document 1.8.0][manual], sections 2.4, 2.6-2.7 and 3;
  [manual 1.8.5][latest-manual], sections 2.4.8-2.4.13 and 3.1-3.9.
- [LHT65 manual, document 1.1][old-manual], sections 2.4-2.5, including the
  two-byte `A201` command.
- [LHT65 firmware changelog][changelog], versions 1.5 through 1.9.1.
- [Dragino LHT65 decoder v1.8.1][vendor-codec].
- [TTS LHT65 codec at revision 1839d95018b804d3aa6112786b9a1b31a60efeb2][tts-codec].
- [Generic downlink commands][generic].

[manual]: https://www.manualslib.com/manual/2108686/Dragino-Lht65.html
[latest-manual]: https://www.dragino.com/downloads/downloads/LHT65/UserManual/LHT65_Temperature_Humidity_Sensor_UserManual_v1.8.5.pdf
[old-manual]: https://www.manualslib.com/manual/2211365/Dragino-Lht65.html
[changelog]: https://www.dragino.com/downloads/downloads/LHT65/Firmware/ChangeLog.txt
[vendor-codec]: https://www.dragino.com/downloads/downloads/LHT65/payload_decode/payload_decoder_v1.8.1.txt
[tts-codec]: https://github.com/TheThingsNetwork/lorawan-devices/blob/1839d95018b804d3aa6112786b9a1b31a60efeb2/vendor/dragino/lht65.js
[generic]: https://docs.dragino.com/docs/LoRaWAN-General-Configuration/at-commands-downlink/