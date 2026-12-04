"""Regenerate reference fixtures from the pinned Dragino JavaScript codecs."""

import argparse
import json
from pathlib import Path
import subprocess

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument(
    "chirpstack", type=Path, help="chirpstack/chirpstack-device-profiles checkout"
)
parser.add_argument(
    "lorawan_devices", type=Path, help="TheThingsNetwork/lorawan-devices checkout"
)
args = parser.parse_args()
sources = {
    "LHT65": args.lorawan_devices / "vendor/dragino/lht65.js",
    "LHT65N": args.chirpstack / "vendors/dragino/codecs/lht65n.js",
    "LDS02": args.chirpstack / "vendors/dragino/codecs/lds02.js",
    "LWL02": args.chirpstack / "vendors/dragino/codecs/lwl02.js",
    "LT22222L": args.chirpstack / "vendors/dragino/codecs/lt-22222-l.js",
    "CPL03LB": args.chirpstack / "vendors/dragino/codecs/cpl03-lb.js",
    "LDDS75": args.chirpstack / "vendors/dragino/codecs/ldds75.js",
    "LDDS75_V1": args.lorawan_devices / "vendor/dragino/ldds75.js",
    "LHT52": args.lorawan_devices / "vendor/dragino/lht52.js",
    "LSE01": args.lorawan_devices / "vendor/dragino/lse01.js",
    "LSE01_114": args.lorawan_devices / "vendor/dragino/lse01-114.js",
    "LSE01_121": args.lorawan_devices / "vendor/dragino/lse01-121.js",
}
cases = []


def add(family: str, f_port: int, payload: str, name: str) -> None:
    cases.append(
        {
            "family": family,
            "f_port": f_port,
            "payload": payload,
            "name": name,
            "source": str(sources[family].resolve()),
        }
    )


for payload, name in (
    ("cbf60b0d0376010add7fff", "ttn-example"),
    ("cbeaff9c026d01ff387fff", "negative-probe"),
    ("cbf6fc1803760000000000", "negative-no-probe"),
    ("0bf60b0d0376040100ffff", "interrupt"),
    ("cbf60b0d03760500647fff", "illuminance"),
    ("cbf60b0d0376060bb87fff", "adc"),
    ("cbf60b0d0376070102ffff", "count-16"),
    ("cbf60b0d03760801020304", "count-32"),
    ("ff9c0b0d43760900000000", "probe-and-timestamp"),
    ("cbea0105026d4101aa7fff", "datalog"),
):
    add("LHT65", 2, payload, name)
for f_port, payload, name in (
    (2, "cbf60b0d0376010add7fff", "ds18b20"),
    (2, "cbeaff9c026d01ff387fff", "negative-probe"),
    (2, "cbf60b0d0376007fff7fff", "no-probe"),
    (2, "cbf60b0d037602fe0c7fff", "tmp117"),
    (2, "cbf60b0d037604010000001200003c", "interrupt-count"),
    (2, "cbf60b0d03760500647fff", "illuminance"),
    (2, "cbf60b0d0376060bb87fff", "adc"),
    (2, "cbf60b0d03760801020304", "count-32"),
    (2, "ff9c0b0d43760900000000", "probe-and-timestamp"),
    (2, "cbf60b0d03760b09c4023a", "sht31"),
    (2, "cbf60b0d0376410add7fff", "datalog"),
    (2, "cbf60b0d0376810add7fff", "retransmission"),
    (5, "0b014001ff0c4e", "status"),
):
    add("LHT65N", f_port, payload, name)
for payload, name in (
    ("0cf20aef0000e501", "probe"),
    ("4cf20aef01ff9c01", "negative-probe-interrupt"),
    ("0cf2000000000000", "no-sensor"),
    ("0cf2001400000001", "invalid-reading"),
    ("0cf21d4c00000001", "max-range"),
):
    add("LDDS75", 2, payload, name)
for payload, name in (
    ("0b450fa000", "reading"),
    ("0b4501f401", "interrupt"),
):
    add("LDDS75_V1", 2, payload, name)
for f_port, payload, name in (
    (2, "08cd02207fff0161cd4edd", "ttn-example"),
    (2, "fe0c03e80a28016a000000", "negative-probe"),
    (2, "0000000008fc0161cd4edd", "zero"),
    (2, "08cd0220", "reset"),
    (3, "08cd02207fff0161cd4edd", "datalog"),
    (4, "28ff641e0f000048", "probe-id"),
    (5, "090100010b0b3a", "status"),
    (5, "09011201000e10", "status-1.1.2"),
):
    add("LHT52", f_port, payload, name)
_LSE01_CASES = (
    ("0d1300d508f707a1004e10", "reading"),
    ("0d13ff9c08f707a1004e11", "negative-probe-interrupt"),
    ("0d13000000000000000010", "zero"),
    ("0d1300d5270f1f40ffff10", "max"),
)
for family in ("LSE01", "LSE01_114", "LSE01_121"):
    for payload, name in _LSE01_CASES:
        add(family, 2, payload, name)
add("LSE01_121", 2, "0d1300d5011803e800c890", "mod-1")
for payload, name in (
    ("8bd00100000500000701", "open-alarm"),
    ("0bd00100ffff00001e00", "closed"),
    ("cbd00300000000000001", "combined"),
):
    add("LDS02", 10, payload, name)
for payload, name in (
    ("4bd00200000300000400", "leak"),
    ("0bd002ffffff00001e00", "dry"),
    ("4bd00300000000000000", "combined"),
):
    add("LWL02", 10, payload, name)
for f_port, payload, name in (
    (2, "05dcff060fa04e208a0041", "mode-1"),
    (2, "05dcff060fa04e20750001", "mode-1-lt33222"),
    (2, "0000000a0000000bc00042", "mode-2"),
    (2, "ffffffff00000001000042", "mode-2-max"),
    (2, "000000070fa0ff9c010043", "mode-3"),
    (2, "00000009000000204a0044", "mode-4"),
    (2, "05dc07d00fa0002a020045", "mode-5"),
    (5, "01ff0160000258", "status-manual"),
    (5, "0208f2ab0004b0", "status-two-digit"),
    (5, "0fff0161000258", "status-as923-4"),
):
    add("LT22222L", f_port, payload, name)
for f_port, payload, name in (
    (2, "37ffffff010203ffffffff", "single-max"),
    (2, "0000000200003c00000000", "single"),
    (6, "3f800000ffffff01020305", "counters-roc"),
    (6, "08000005000006ffffff", "counters"),
    (7, "19", "interrupt"),
    (7, "26ffffffffffffffffffff", "interrupt-padded"),
    (5, "20011101ff0b45", "status"),
    (5, "20011102030e10", "status-sub-band"),
    (2, "00000002000000000000", "error-short"),
    (2, "0800000200003c00000000", "error-mode"),
    (6, "000000050000060000ff", "error-mode"),
    (5, "21011101ff0b45", "error-model"),
    (5, "20011100ff0b45", "error-band"),
    (7, "", "error-empty"),
):
    add("CPL03LB", f_port, payload, name)

proc = subprocess.run(
    ["node", str(Path(__file__).with_name("reference.cjs"))],
    input="\n".join(json.dumps(case) for case in cases),
    text=True,
    capture_output=True,
    check=True,
)
out = [json.loads(line) for line in proc.stdout.splitlines()]
(Path(__file__).resolve().parents[1] / "tests/fixtures/reference.json").write_text(
    json.dumps(out, indent=2) + "\n", newline="\n"
)
print("Generated", len(out), "cases")
for case in out:
    if "error" in case:
        print("ERROR", case["family"], case["name"], case["error"])
