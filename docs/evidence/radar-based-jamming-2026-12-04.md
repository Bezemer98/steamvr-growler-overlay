# Radar jamming source validation · 4 December 2026

- Machine: `SERVERT`, Server PC development checkout. Machine identity was read
  before distribution. No live DCS process, profile, mission or service was
  changed. Client machines did not participate; no LAN/external test was run.
- Branch: `codex/radar-based-jamming`, based on
  `cee061f3203c572a2b386cd599c73971306aa713`. This evidence describes the source
  changes in the commit containing this file. Resolve its revision with
  `git log -1 --format=%H -- docs/evidence/radar-based-jamming-2026-12-04.md`.
- Source adapter 1.7, radar emission model v1, session protocol v1. The installed
  hook/adapter and running DCS build were outside this source-only validation.
- Environment: existing `.venv-server`, Python 3.13.1 and Lupa 2.8 using its
  Lua 5.1 backend; existing local PySide6/VR test dependencies.

## Automated PASS

**307 tests passed, zero failures/errors/skips**, running all previously tracked
test modules plus the two new radar modules. A normal discovery run in this
working checkout also passed **314 tests**; that includes seven pre-existing,
untracked radar-probe tests. The probe, its builder, earlier plan/progress files,
older evidence and other untracked user material are not part of this update.

The focused additions exercise the complete integrated Lua script: separate
radars in one battery, independent rolls/timers/bands, one channel per radar,
manual/F10/AUTO identity, no group controller or offensive missile deletion,
ownership across pilots, TX/slot/pilot changes, range/LOS/burn-through, failure
and retry paths, destruction/replacement, initially dark radars, EWR and ship
units, exact radar MAP/waypoint/DLINK snapshots, bounded target pages and
oversized records. Worker tests cover page pacing, slot changes during page
collection and an incompatible server hook. Native UI tests cover independent
picks, authoritative selection refresh, neutral pending/failure states and
long Unicode labels.

The suite also covers the existing heat/loadout model, defensive logic,
mission/session identity and replay protection, loopback relay, HSD, waypoint
transfer, installers and mission updater. Updater tests use disposable profiles
and `.miz` archives, with live process/task discovery replaced by fixtures.
Their repeated integrated-script replacement passed after recognition was
updated for the revised gameplay prefix. `git diff --check` passed.

Reproduce on this development environment from the repository root:

```powershell
$env:PYTHONPATH = "$PWD\.vr-test-deps;$PWD\.test-deps"
.\.venv-server\Scripts\python.exe -c "import sys; sys.path.insert(0, r'.venv-server/Lib/site-packages'); import unittest; result=unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.discover('tests')); raise SystemExit(not result.wasSuccessful())"
```

On a clean checkout of this update, discovery runs the 307 committed tests.
The current checkout's extra seven probe tests remain local and untracked.

## Generated-preview inspection PASS

Generated and visually inspected the [15-view set](../../screenshots/radar-based-jamming/README.md)
and overview. Inspected same-battery radar rows, normal/expanded HSD, pending
and failed emission control, long distinguishing name suffixes, twelve dense
contacts, selected/unselected rows, normal/small widths, empty discovery and
stale/disabled controls. The renderer's bounds/overlap assertions passed.
A first inspection found a long failure label clipping its bearing; the final
`CTRL FAILED` and `JAM PENDING` labels fit. Before-change previews remain in
`screenshots/current`.

These are **Qt-rendered layout previews**, not DCS or headset captures. The
harness omits native terrain and some images display its expected background
unavailable message. It does not validate engine map rendering, VR text quality,
cursor hit-testing or performance. Dense-scene label omission is bounded by the
existing renderer pool; markers and hit boxes remain separate.

Reproduce with the project's available PySide6/Lupa environment:

```powershell
python docs/render_native_ui.py --output-dir screenshots/radar-based-jamming
```

## Live checks NOT TESTED

The user's confirmation in **Write DCS Radar Test** establishes feasibility for
unit-level emission control in a complete SA-10 battery. This build has not yet
been deployed or tested in a live integrated mission. Server gameplay,
tracking/launch effects, release/recovery, moving units, two-player isolation,
mission/reconnect/slot changes, native desktop and VR headset checks remain
pending. Follow [the acceptance procedure](../RADAR-JAMMING.md#evidence-and-live-acceptance)
on an explicitly selected test mission and record the actual participating
revisions, DCS/profile versions and LAN/external connection.
