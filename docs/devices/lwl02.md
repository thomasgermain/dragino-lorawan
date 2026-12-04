# LWL02 protocol and integration contract

This reference covers the LWL02, not the similarly named LWL03 or LWL04. It
uses the [LWL02 manual][manual] and [vendor codec][codec], with the scope of
the [generic command reference][generic] noted below. Examples are synthetic
protocol vectors, not hardware captures.

## Live data and reported configuration

FPort 10 supplies the following fields. No minimum firmware is stated for
these layouts. The device's reported firmware is not available in the
documented LWL02 uplink, so no firmware capability property or firmware gate
is inferred.

All documented LWL02 readings are stored in `values`; these frames do not
populate `metadata`. The typed properties are:

| Property | Type | Meaning |
| --- | --- | --- |
| `work_mode` | `str \| None` | `leak` or `combined`, from the last accepted live frame |
| `active` | `bool \| None` | Water-leak state, independent of the alarm and door bits |
| `door_open` | `bool \| None` | Door-contact state in combined mode |
| `alarm` | `bool \| None` | Reported timeout-alarm occurrence, not its configuration |
| `event_count` | `int \| None` | Device-reported leak-event count in leak mode |
| `last_duration` | `int \| None` | Last leak duration in minutes in leak mode |
| `battery_voltage` | `float \| None` | Reported battery voltage in volts |
| `battery_percentage` | `int \| None` | Inherited voltage-based estimate, not a reported measurement |

| Feature | Layout and meaning | Evidence |
| --- | --- | --- |
| Battery voltage | Bytes 0-1, big-endian, low 14 bits in millivolts; exposed as `battery_voltage` in volts | Manual 4.3.1 |
| Leak state | Bit `0x40` of byte 0; `active` is true on water detection | Manual 4.3.2 and codec |
| Leak mode | Byte 2 = `02`; `work_mode` is `leak`; 10-byte frames and existing 9-byte legacy frames are accepted | Manual 4.3; legacy length is an existing library contract |
| Count and last duration | In leak mode, bytes 3-5 are `event_count`; bytes 6-8 are `last_duration` in minutes; both are unsigned big-endian | Manual 4.3.4-4.3.5 |
| Timeout-alarm occurrence | Bit 0 of byte 9 is `alarm` for 10-byte reports; it is not alarm enablement | Manual 4.3.6 |
| Combined mode | Byte 2 = `03`, exactly 10 bytes; `work_mode` is `combined`, `door_open` is byte 0 bit `0x80`, and `active` uses bit `0x40` independently | Codec; the manual describes only mode `02` |
| Configuration and status reports | Unsupported; no layout or request is established for LWL02 | Reviewed manual and codec |
| Firmware, band and sub-band diagnostics | Unsupported; no diagnostic uplink is established | Manual 1.6 and 7.4 describe firmware and band behavior, not a diagnostic payload |
| History and device time | Unsupported; no history layout, polling command, or device timestamp is established | Reviewed manual and codec |
| Trigger/reason and calculation flags | Unsupported; no such fields are established in the reviewed live format | Reviewed manual and codec |

Other mode values and unsupported lengths on FPort 10 raise `ValueError` in
direct decoding; the live device ignores malformed reports. Unsupported ports
return an empty payload and do not update readings. Reserved bits are not
interpreted. Counts are device-reported and may reset or roll over; the
library does not construct cumulative counts or leak durations. `None` means
unknown or inapplicable. On a mode change, combined-only `door_open` and
leak-only count/duration are cleared as appropriate. Equal receive times are
accepted in arrival order; older values do not replace newer ones.
`value_received_at(name)` returns the network receive time of each accepted
value, or `None` if it has not been reported. Freshness is tracked per field;
it is not proof of when the device measured a value. `False` and zero are
actual readings, not substitutes for `None`.

The legacy nine-byte decoder result retains `alarm=None` for compatibility.
When merging that frame into live state, the absent alarm is not treated as an
alarm update and does not erase the last observed alarm. For example,
`0b d0 02 00 00 05 00 00 07` reports five events and seven minutes without
reporting an alarm. `cb d0 03 00 00 00 00 00 00 01` reports both contact and
leak active and an alarm occurrence. Bytes 3-8 of a combined report are not
interpreted as counters.

For direct decoding without a network connection:

```python
from dragino_lorawan import LWL02

report = LWL02.decode(10, bytes.fromhex("cbd00300000000000001"))
assert report.values["work_mode"] == "combined"
assert report.values["active"] is True
assert report.values["door_open"] is True
assert report.values["alarm"] is True
```

The inherited `battery_percentage` clamps voltage to 2.1-3.1 V and linearly
estimates 0-100%; it is not measured state of charge. No device clock or
trigger/reason bits are documented in the reviewed live format.

## Application commands

All commands use the transport described below. Integer arguments must be
integers, not booleans. Invalid argument types raise `TypeError`, out-of-range
intervals raise `ValueError`, and event-reporting requests without observed
leak mode raise `RuntimeError` before submission.

| API | Mode and firmware | Bytes and bounds | Readback |
| --- | --- | --- | --- |
| `async_set_reporting_interval(seconds)` | All; no minimum stated | `01` + uint24 big-endian seconds, 1..16777215; for example `01 00 00 3c` sets 60 seconds | Write-only; the current interval is not in the live payload |
| `async_reset_count()` | All; no minimum stated | `a6 01`; clears count and last duration | Observable in a subsequent leak-mode report, not confirmed by queue submission |
| `async_set_event_reporting(enabled)` | Observed `leak` mode; no minimum stated | `a7 00` enables event uplinks; `a7 01` disables them. `enabled` must be a bool | Write-only; periodic frames continue and the setting is not reported |
| Timeout-alarm configuration | Unsupported; LWL02-specific behavior is ambiguous | Manual 4.6 shows `a9` + state byte + uint16 timeout seconds | Alarm occurrence is observable; setting and timing are not reported |
| Mode changes | Unsupported; no safe command established | No verified LWL02 command | Mode is observable from a live frame |
| Configuration and status requests | Unsupported; no request established | No verified LWL02 command | No configuration or diagnostic report established |
| History polling and time synchronization | Unsupported; no LWL02 command established | No verified LWL02 command | No history or device-clock readback established |
| Radio and maintenance | Not exposed as ordinary application controls | Manual 4.4 documents confirmed mode, ADR/data rate and reset | No configuration readback established |

The mode restriction on event reporting is conservative: the manual describes
LWL02 mode `02`, but does not establish command applicability to codec mode
`03`. Event reporting is separate from the timeout-alarm occurrence bit and
does not imply that timeout alarms are enabled or disabled. A later count
report can show the result of a reset, but does not confirm an interval or
event-reporting setting. Applications must not treat a queued command, TX, or
ACK as readback.

## Documented but not exposed

* **Timeout configuration:** the manual gives `a9` examples but says the LWL02
  timeout is fixed at ten minutes while also describing a 30-second example.
  Until the LWL02-specific enable/disable and timing behavior is resolved, no
  timeout-alarm setter is exposed.
* **Configuration and diagnostics:** the reviewed LWL02 manual and codec do
  not establish a configuration report, status report, firmware-version
  uplink, or corresponding request commands. Settings cannot be presented as
  reported or confirmed.
* **Mode changes:** the codec recognizes combined mode, but the reviewed LWL02
  sources do not establish a safe mode-change command or its applicability.
  There is no mode setter or pending-mode guard.
* **History and time:** no LWL02 history-record format, polling command, device
  timestamp, or time-synchronization command is established. Unsupported
  ports are ignored. A replay indistinguishable from an FPort 10 live frame
  cannot be identified as historical by this protocol.
* **Radio and maintenance:** confirmed uplink selection, ADR/data rate,
  frequency band, credentials, device reset, firmware updates, and serial
  access are outside the ordinary application surface. The manual's
  pre-/post-v1.6 sub-band distinction is not a firmware detector or a reason
  to expose radio changes.

## Transport

The existing LWL02 commands use downlink FPort 1 and do not wait for an ACK.
Submission, transmission, and acknowledgement do not prove that the device
applied a setting. Transport errors and cancellation propagate; reported
properties are not changed by sending a command.

The inherited `rssi` and `snr` describe the strongest gateway reception on the
latest applicable uplink with RSSI, not device-reported measurements. Signal
updates are independent of payload decoding, so even an ignored port or
malformed frame can update them. Device instances maintain independent state;
listeners observe accepted changes, and a closed instance ignores further
events.

## Sources

* [LWL02 manual][manual], sections 1.6, 4.3, 4.4, 4.6 and 7.3-7.4.
* [Vendor v1.5 codec][codec], pinned to revision
  `0bcfda37f19c03f3d45095d7749b6b0ffcbab34b`.
* [Generic command reference][generic], applicable only to devices on a
  compatible LoRaWAN stack; it does not establish additional LWL02 commands.

[manual]: https://docs.dragino.com/docs/LoRaWAN-End-Node/door-water-leak-contact-sensors/lwl02/
[codec]: https://raw.githubusercontent.com/dragino/dragino-end-node-decoder/0bcfda37f19c03f3d45095d7749b6b0ffcbab34b/LWL02/lds01_02_payload_ChirpstackV4_v1.5.txt
[generic]: https://docs.dragino.com/docs/LoRaWAN-General-Configuration/at-commands-downlink/
