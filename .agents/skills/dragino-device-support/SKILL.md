---
name: dragino-device-support
description: Add a new Dragino LoRaWAN model to dragino-lorawan, or complete an existing one, with evidence-based decoding, diagnostics, configuration readback, capability properties, validated downlinks, one device test file, a protocol reference, and its README row. Uses CPL03-LB as the implementation reference. Every device is a standalone package, so parallel agents can open compatible, separately mergeable PRs.
---

# Add or complete one Dragino device

Implement one device end-to-end in one of two modes:

- **New device**: the model has no package under `src/dragino_lorawan/devices/`.
  Create the package, register discovery, and implement every safely evidenced
  feature.
- **Existing device**: the package exists. Complete its measurements,
  diagnostics, configuration readback, capabilities and commands without
  breaking its current API.

Use CPL03-LB as an implementation reference, not as protocol evidence for
another model. Handle one device per invocation. Start other agents only when
the user asks for delegation.

The library is application-independent. Do not mention, target or depend on
any particular consumer application in code, tests or documentation.

## 0. Identify the device and mode

1. Resolve the exact product name, hardware suffix (`-LB`, `-LS`, `-L`, `-N`,
   …) and firmware generation. Similar names do not prove a shared protocol.
2. Derive names from the documented model name:
   - package: lower-case alphanumerics, for example `CPL03-LB` → `cpl03lb`,
     `LT22222-L` → `lt22222l`;
   - class: upper-case alphanumerics, for example `CPL03LB`, `LT22222L`;
   - guide: lower case with hyphens kept, for example
     `docs/devices/cpl03-lb.md`, `docs/devices/lt22222-l.md`.
3. If a package already exists, use **existing-device** mode. Correct a
   package, class or guide name only when it does not match the documented
   model name; do not add compatibility aliases.
4. Every distinct model gets its own standalone package and class, even when
   a related model looks similar (for example LHT65 and LHT65N). Add an
   identity to an existing class only when the vendor documents it as the same
   device with the same firmware and protocol.
5. If the model, suffix or mode is ambiguous, ask before editing.

## 1. Standalone devices

Devices must stay independent of each other:

- Every model class subclasses `DraginoDevice` directly. Never inherit from
  another device model or from a shared device-family base.
- Never import another device's package, decoder, model, constants or helpers.
  Duplicating a small device-specific routine is preferred over coupling.
- Device tests and the device guide never reference other device models,
  former inheritance, or comparisons with siblings.
- Only truly generic, device-agnostic behavior belongs in `device.py` or
  `payload.py`, and changes there are a separate prerequisite PR.

Legacy shared bases still on `main` (for example `devices/contact.py`, used by
LDS02 and LWL02) must not be extended. When completing a device that still uses
one, make the device standalone: inherit `DraginoDevice` directly and move the
required behavior into its own `model.py`, keeping its public API. Delete the
legacy base file only when, after updating from current `main`, no other device
uses it; otherwise leave it untouched.

## 2. Ownership

Each invocation owns only:

| Path | Purpose |
| --- | --- |
| `src/dragino_lorawan/devices/<pkg>/__init__.py` | Package export |
| `src/dragino_lorawan/devices/<pkg>/decode.py` | Pure decoding |
| `src/dragino_lorawan/devices/<pkg>/model.py` | Model, properties, commands, local safety state |
| `tests/devices/test_<pkg>.py` | All device-specific tests in one file |
| `docs/devices/<guide>.md` | Protocol reference |
| `README.md` | This device's row in the model table |

New-device mode also owns, in `src/dragino_lorawan/__init__.py`, exactly one
import, one `__all__` entry and one `DraginoDevices.DEVICES` entry.

Treat everything else as read-only, especially:

- `device.py`, `payload.py` and `__main__.py`;
- other device packages, and legacy shared bases except the removal described
  in [Standalone devices](#1-standalone-devices);
- shared tests (`test_devices.py`, `test_reference.py`, `test_cli.py`,
  `conftest.py`) and `tests/fixtures/`;
- `scripts/`, `pyproject.toml`, `uv.lock`, CI, release files and this skill.

If correctness needs a shared change, stop that part and describe a small
prerequisite PR. Continue from `main` after it merges. Never copy a generic
helper into several device packages.

## 3. Parallel work and independent PRs

1. Inspect status, branch, revision, CI and existing support. Never overwrite
   unrelated changes or apply someone else's stash.
2. Start every agent from the same agreed `main` revision, in its own physical
   worktree and branch. Suggested branch: `<pkg>-improvements` for existing
   devices and `feat/add-<pkg>` for new ones. Respect an assigned branch; never
   switch a shared worktree.
3. Assign each device to exactly one agent. Because devices are standalone,
   device PRs have no semantic dependency on each other.
4. Each PR must pass on `main` plus its own changes, without another device PR.
5. README rows and new-device registration entries touch shared files. Keep
   each edit to its own row or entry in the established order, so conflicts are
   textual only. Merge such PRs one at a time; before each merge, update the
   branch from current `main`, keep every device's entries, and rerun
   validation. Never resolve a conflict by dropping another device.

## 4. Reference implementation

Read the current versions of:

- [CPL03 model and commands](../../../src/dragino_lorawan/devices/cpl03lb/model.py)
- [CPL03 decoder](../../../src/dragino_lorawan/devices/cpl03lb/decode.py)
- [CPL03 package export](../../../src/dragino_lorawan/devices/cpl03lb/__init__.py)
- [CPL03 tests](../../../tests/devices/test_cpl03lb.py)
- [LSE01 protocol reference](../../../docs/devices/lse01.md) as the guide template
- [Shared device base](../../../src/dragino_lorawan/device.py)
- [Payload types](../../../src/dragino_lorawan/payload.py)
- [Package registration](../../../src/dragino_lorawan/__init__.py)
- [README model table](../../../README.md)
- [Test workflow](../../../.github/workflows/test.yml)

Use the shared firmware helpers (`_firmware_version_tuple`,
`_supports_firmware`, `_require_firmware`) and the `_apply_payload` hook.
Read their current contracts instead of assuming them.

In existing-device mode, preserve current API, value names, units, mode
strings, command ports and transport behavior unless a verified protocol defect
requires a change. Explain any necessary incompatibility.

## 5. Research and inventory

Read the official manual, official codecs, firmware change logs and linked
generic command pages. Use public vendor material only; never upload
repository code or credentials.

Record source URLs, manual sections and pinned codec revisions. Distinguish
manual evidence, codec evidence and captured frames. Synthetic vectors are
valid tests, not hardware captures.

Inventory every application feature:

- live measurements, alarms, trigger/reason bits and calculation flags;
- modes, external probes, units, sentinels, counters and timestamps;
- status diagnostics and the full documented configuration report;
- intervals, events, alarms, thresholds, inputs/outputs, modes, counts/resets,
  power output and time synchronization;
- firmware-gated controls and opcodes whose length or meaning changed;
- history/datalog, radio, identity, security and maintenance features.

For each feature record minimum firmware, applicable modes, uplink port and
layout, command bytes/length/endianness/units/range, readback and evidence.
Mark it implemented or explicitly unsupported with a concrete reason, and
classify settings as reported, observable from live data, or write-only.

Resolve conflicting documentation before enabling a command. Keep raw bits or
selectors when the meaning is ambiguous. Do not guess opcodes from AT command
names, infer a setter from a decoder, or reuse another model's encoding.

If `main` has no shared history API, do not add one. Ignore historical frames
for live state and document history as unsupported.

Do not expose keys, region changes, factory reset, OTA flashing, BLE/UART, or
a raw-command escape hatch as application configuration.

### Discovery identity (new devices)

Set `identifiers` from authoritative device catalogs:

- ChirpStack: `(VENDOR_ID, "<device-profile-template-uuid>")` from the
  ChirpStack device repository for Dragino.
- The Things Stack: `("dragino", "<model-id>")` from the LoRaWAN Device
  Repository.

Omit a backend when no catalog entry exists, and reflect this in the README
discovery column. Confirm no existing class claims the same identity.

## 6. Decoder and model contract

Write focused failing tests first, implement a coherent feature group, then run
its tests and relevant regressions.

New package skeleton, following existing devices:

```python
# devices/<pkg>/__init__.py
"""The <MODEL> device."""

from .model import <Class>

__all__ = ["<Class>"]
```

```python
# devices/<pkg>/model.py
"""<MODEL> device model."""

from typing import override

from ...device import VENDOR_ID, DraginoDevice
from ...payload import DecodedPayload
from .decode import decode_<pkg>


class <Class>(DraginoDevice):
    """One-line description of the hardware."""

    identifiers = {
        "chirpstack": (VENDOR_ID, "<uuid>"),
        "tts": ("dragino", "<model-id>"),
    }
    model_name = "<MODEL>"
    _ports = (2,)

    @classmethod
    @override
    def decode(cls, f_port: int, data: bytes) -> DecodedPayload:
        return decode_<pkg>(f_port, data)
```

Rules:

- `decode.py` is pure: import payload types/helpers, never model, transport or
  another device. Properties and commands live together in `model.py`.
- Validate port, length, model ID, mode bits, flags and units. Malformed
  direct decoding raises `ValueError`; the live base drops the whole frame.
  Unsupported ports return the established empty payload.
- Keep accepted legacy layouts. Document exact supported lengths instead of
  blindly slicing or rejecting existing callers.
- Return only fields the report supplies. Missing is not zero or false. Clear
  incompatible readings explicitly on an accepted live mode change.
- Keep electrical state, trigger flags, alarm occurrence, alarm enablement and
  configured polarity separate. Report the device's electrical meaning; label
  inversion is left to callers.
- Keep real partial counts, rollover and resets. Do not invent cumulative
  totals, occupancy, durations or battery percentages.
- Keep invalid device time explicit; nonzero time does not prove accuracy.
- Expose typed properties with units in names or docstrings and `None` for
  unknown. Use the `values`/`metadata` split and existing accessors.
- Expose capabilities as flat `supports_<feature>: bool | None` properties,
  not a capabilities object. Unknown firmware is `None`, not `False`.
- Define each firmware minimum once when a property and a command share it.
- Do not hide valid live readings because firmware is unknown or old; gate
  configuration writes instead.
- Keep per-field freshness. Status or configuration reports must not suppress
  fresh live values or change the live mode.
- Preserve equal-timestamp arrival order, device isolation, listeners and
  close/unsubscribe behavior.
- Do not add application-specific dependencies, persisted requested values,
  presentation policy or backend-specific queues.

## 7. Commands and mode-transition safety

Use `async_send_downlink` and the model's transport/error contract. Verify the
FPort and ACK policy per device; do not copy CPL03's FPort 2 or
`wait_for_ack=False` without evidence. Keep existing behavior when evidence
does not justify a change.

Validate before sending:

- reject `bool` where an integer is expected; boolean arguments require `bool`;
- integer type, inclusive range, width, endianness and units;
- observed mode, channel/input applicability and firmware where required;
- command collisions, reserved selectors and lengths.

Queue submission, TX and ACK never update reported properties or prove the
device applied a setting. Propagate transport errors and cancellation. Do not
add indefinite ACK waits, implicit retries, hidden restoration, mode switches
or resets. Report readback only for fields the device actually sends.

For mode-changing commands, apply the CPL03 safety rule:

1. Track the requested mode separately from the reported mode, per instance.
2. Block mode-dependent commands and further mode changes as soon as
   submission starts.
3. Do not release the block while submission is in flight.
4. Release only on an accepted, fresh live frame reporting the requested mode
   after submission finishes.
5. Old-mode, stale, malformed, diagnostic, configuration, historical and
   unrelated frames do not release it.
6. Clear the block before observers are notified of the new mode.
7. Definite local rejection may release it; uncertain failure, timeout or
   cancellation keeps it. Check the real transport contract.
8. Keep this as small local safety state, not a general pending-command manager.

If the device cannot report the mode, do not fabricate confirmation or release
on a timer. Leave the mode setter unsupported until a confirmation design is
agreed.

## 8. Tests and validation

Put all device-specific tests in `tests/devices/test_<pkg>.py`. Do not import
or assert on other device models there. Leave shared reference tests and
fixtures unchanged.

Cover:

- documented layouts, zero/max values, truncated/oversized frames, sentinels,
  unknown modes/firmware, reserved flags and independent trigger/state bits;
- supported mode transitions and incompatible-field clearing;
- diagnostic/configuration freshness, stale reports, timestamp ties, history
  isolation and independent devices;
- exact outgoing bytes, type/range validation, wrong mode/channel/firmware and
  no fabricated state after enqueue, TX or ACK;
- the mode guard: during and after submission, old/stale/non-live reports,
  matching confirmation, overlapping requests, local rejection, uncertain
  failure, cancellation and device isolation;
- after detaching from a legacy shared base: the unchanged public API;
- new devices: discovery through `DraginoDevices` for each claimed backend
  identity, using the existing mock connection pattern, and package-root import.

Run the smallest selection first:

```powershell
uv run pytest tests\devices\test_<pkg>.py -q
```

Before submitting a pull request, verify the implementation with the actual
device. Record the model, firmware version, tested behavior, and observed
results in the handoff. Synthetic vectors and automated tests do not replace
this check. If the device is unavailable, do not submit the PR until the
hardware verification is completed. Obtain the device owner's authorization
before sending downlinks or changing device configuration, and restore any
settings changed during testing.

Then run the CI checks, after reading the workflow:

```powershell
uv run pytest --cov=dragino_lorawan --cov-report=term-missing
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv build
```

Smoke-test the CLI from the exact wheel just built:
`uvx --from <absolute-wheel-path> dragino-lorawan --help`. Check that the wheel
contains the device package and the sdist contains its guide. Remove only
artifacts this task created. Report which Python versions ran locally and which
remain for CI. Install nothing unless a command fails for a missing dependency.

Before handoff, compare changed files with the ownership table. There must be
no formatter churn, fixture regeneration, dependency changes, other-device
edits or cross-device imports. Adding official-codec reference fixtures is a
separate shared PR.

## 9. Documentation and handoff

Write `docs/devices/<guide>.md` following the existing guides (LSE01 is the
template):

1. `# <MODEL> protocol reference`
2. a short scope introduction: covers this model's application protocol, not
   firmware updates or other devices; examples are protocol vectors unless
   identified as device captures;
3. `## Live data and reported configuration`: mode establishment, `None`
   semantics, mode clearing, arrival order, a feature table (feature, minimum
   firmware, mode, uplink, evidence and limitations), typed properties with
   units, capability properties and firmware gates;
4. `## Application commands`: a table (API, minimum firmware and mode, wire
   bytes/range/units with exact vectors, readback or caveat classified as
   reported, observable or write-only), plus setter and mode-guard behavior;
5. `## Unsupported commands`: documented features not exposed and why;
6. `## Transport`: port, ACK policy, error/cancellation behavior and safe-use
   warnings;
7. `## Sources`: manual, pinned codec revisions and generic command pages,
   followed by the reference-link definitions.

Exclude checkout baselines, test totals, session history, hardware anecdotes,
blanket "not tested" text, other device models and consumer applications. Do
not imply hardware verification from synthetic vectors.

Add or update this device's README table row in the existing format: model,
readings, commands ending with `see [<MODEL> protocol](docs/devices/<guide>.md)`,
and automatic discovery backends (`ChirpStack`, `TTS`).

Do not reset counts, change wiring/modes/power, flash firmware, expose
credentials, publish packages or create releases without explicit
authorization. Commit, push and open a PR only when authorized. Use
Conventional Commits and the required co-author trailer.

Return a concise handoff:

1. Device, mode (new/existing), branch and base revision, changed files,
   implemented API and unsupported features.
2. Actual automated and real-device validation commands/results, including
   hardware model and firmware; do not invent totals or captures.
3. Confirmation that the PR depends only on `main`; flag README/registration
   rebases, legacy-base removal, or blocked shared prerequisites.
4. A short PR description and a one-line conventional commit subject.

Example assignments:

> Use dragino-device-support to add the LDS03A as a new device. Work only in
> your assigned isolated branch/worktree from main and return a separately
> mergeable PR handoff.

> Use dragino-device-support to complete LWL02. Make it standalone, work only
> in your assigned isolated branch/worktree from main, and return a separately
> mergeable PR handoff.
