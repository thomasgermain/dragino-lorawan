# Reference fixtures

`reference.json` contains the output of the vendor JavaScript codecs for the
payloads listed in `scripts/generate_reference.py`. `tests/test_reference.py`
checks that the Python decoders agree with them for every mapped field.

## Sources

| Family | Codec | Repository and commit |
| --- | --- | --- |
| LHT65 | `vendor/dragino/lht65.js` | [TheThingsNetwork/lorawan-devices@1839d95](https://github.com/TheThingsNetwork/lorawan-devices/blob/1839d95018b804d3aa6112786b9a1b31a60efeb2/vendor/dragino/lht65.js) |
| LHT65N | `vendors/dragino/codecs/lht65n.js` | [chirpstack/chirpstack-device-profiles@8e6f1d4](https://github.com/chirpstack/chirpstack-device-profiles/blob/8e6f1d4677de31ec0dd61d751c7d2a7ced620708/vendors/dragino/codecs/lht65n.js) |
| LHT52 | `vendor/dragino/lht52.js` | [TheThingsNetwork/lorawan-devices@1839d95](https://github.com/TheThingsNetwork/lorawan-devices/blob/1839d95018b804d3aa6112786b9a1b31a60efeb2/vendor/dragino/lht52.js) |
| LSE01 | `vendor/dragino/lse01.js` | [TheThingsNetwork/lorawan-devices@1839d95](https://github.com/TheThingsNetwork/lorawan-devices/blob/1839d95018b804d3aa6112786b9a1b31a60efeb2/vendor/dragino/lse01.js) |
| LSE01_114 | `vendor/dragino/lse01-114.js` | [TheThingsNetwork/lorawan-devices@1839d95](https://github.com/TheThingsNetwork/lorawan-devices/blob/1839d95018b804d3aa6112786b9a1b31a60efeb2/vendor/dragino/lse01-114.js) |
| LSE01_121 | `vendor/dragino/lse01-121.js` | [TheThingsNetwork/lorawan-devices@1839d95](https://github.com/TheThingsNetwork/lorawan-devices/blob/1839d95018b804d3aa6112786b9a1b31a60efeb2/vendor/dragino/lse01-121.js) |
| LDS02 | `vendors/dragino/codecs/lds02.js` | [chirpstack/chirpstack-device-profiles@8e6f1d4](https://github.com/chirpstack/chirpstack-device-profiles/blob/8e6f1d4677de31ec0dd61d751c7d2a7ced620708/vendors/dragino/codecs/lds02.js) |
| LWL02 | `vendors/dragino/codecs/lwl02.js` | [chirpstack/chirpstack-device-profiles@8e6f1d4](https://github.com/chirpstack/chirpstack-device-profiles/blob/8e6f1d4677de31ec0dd61d751c7d2a7ced620708/vendors/dragino/codecs/lwl02.js) |
| LT22222L | `vendors/dragino/codecs/lt-22222-l.js` | [chirpstack/chirpstack-device-profiles@8e6f1d4](https://github.com/chirpstack/chirpstack-device-profiles/blob/8e6f1d4677de31ec0dd61d751c7d2a7ced620708/vendors/dragino/codecs/lt-22222-l.js) |
| CPL03LB | `vendors/dragino/codecs/cpl03-lb.js` | [chirpstack/chirpstack-device-profiles@8e6f1d4](https://github.com/chirpstack/chirpstack-device-profiles/blob/8e6f1d4677de31ec0dd61d751c7d2a7ced620708/vendors/dragino/codecs/cpl03-lb.js) |
| LDDS75 | `vendors/dragino/codecs/ldds75.js` | [chirpstack/chirpstack-device-profiles@8e6f1d4](https://github.com/chirpstack/chirpstack-device-profiles/blob/8e6f1d4677de31ec0dd61d751c7d2a7ced620708/vendors/dragino/codecs/ldds75.js) |
| LDDS75_V1 | `vendor/dragino/ldds75.js` (5-byte frames before v1.1.4) | [TheThingsNetwork/lorawan-devices@1839d95](https://github.com/TheThingsNetwork/lorawan-devices/blob/1839d95018b804d3aa6112786b9a1b31a60efeb2/vendor/dragino/ldds75.js) |

The TTN copy of the CPL03-LB codec is not used because it is stored with
literal `\n` escapes and does not parse.

## Regenerating

Requires Node.js. Check out both repositories at the commits above, then run:

```sh
python scripts/generate_reference.py path/to/chirpstack-device-profiles path/to/lorawan-devices
```

## Intentional deviations

- Datalog, configuration, probe-ID and trigger-mode frames generally are not
  measurements. CPL03-LB configuration is decoded separately; history frames
  are not decoded as live readings.
- Frames rejected by the reference codecs raise `ValueError`.
- LHT65 humidity outside 0–100 % is rejected rather than reported.
- A disconnected LHT65 or LHT65N probe (`0x7FFF`) is reported as `None`
  instead of `327.67`, so the cases avoid it.
- LHT65N poll (datalog) and retransmitted frames carry an old reading and decode
  to an empty payload. 7-byte frames without a probe, and 11-byte interrupt
  frames without a counter, are decoded here but left undefined by the
  reference codec, so they are covered by unit tests instead.
- LDDS75 distances of 20 mm or less (no sensor or invalid reading) are `None`.
  The v1.1.4+ codec reads 8-byte frames only and the older codec 5-byte frames
  only; the Python decoder accepts both.
- A disconnected LHT52 probe (`0x7FFF`) is reported as `None` instead of `327.67`.
- LHT52 status reports from other models (wrong sensor model byte) and
  humidity outside 0–100 % are rejected; the reference codec decodes them.
- LSE01 negative soil temperatures use two's complement; the reference codecs
  subtract `0xFFFF` and are one count high, so the cases avoid them. MOD=1
  raw soil values are cleared rather than reported.
- Reference-only fields such as frequency-band labels and some uplink
  intervals are listed in `IGNORED` in `tests/test_reference.py`.
