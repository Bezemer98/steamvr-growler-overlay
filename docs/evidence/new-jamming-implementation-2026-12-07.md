# New jamming source validation · 7 December 2026

## Scope and revision

- Development machine verified as `SERVERT` (Server PC).
- Base: `1c57fedde347896c1157a633890bfa423ccc098c` on `main`.
- Work branch: `new-jamming` (Git does not allow spaces in branch names).
- This record describes local source changes, not a loaded DCS revision.
- Intended mission adapter: 1.19; jamming model TRACK_POD v2;
  jamming controls/transport capability v1; DCS session protocol v1.
- Owner confirmed Q3 minimum barrage in this chat. The older plan's Q2
  proposal is superseded. Q4 is the barrage quality plateau; deception requires
  Q4 plus observed analysis and gains a Q5 quality bonus.

Pre-existing untracked files were inspected and preserved. They include the
design briefs, historical plan/progress, radar probe/tools/evidence and other
preview assets. They are not included in the new runtime change set.

## Automated checks

Environment: existing `.venv-server`, Python 3.13.1, Lupa 2.8 Lua 5.1,
PySide6 6.12.1. Tests use the matching server site-packages before the existing
`.test-deps` and `.vr-test-deps` directories.

The pre-gameplay baseline passed **369 tests**. Focused new hook/relay checks
exercise capability pairing, current-pod selection, band/type restrictions,
mode/role combinations, malformed values, authenticated current-slot routing,
replay/stale-context handling and expiry. Mission tests exercise estimator
quality/freshness, observation-based analysis, power division, deception power
independence, band/aspect/LOS/range gates, thermal and inventory cleanup, owned
dark-radar holds, strict missile attribution and channel saturation.

**Automated PASS:** final discovery suite, **417 tests**, zero failures, errors
or skips (25.286 seconds). `git diff --check` passes. The supplied gameplay
reference remains unchanged. The earlier interim failures were resolved before
this run, including Lua 5.1 upvalue limits and isolated adapter fixture updates.

Reproduce from the repository root:

```powershell
$env:PYTHONPATH="$PWD\tests;$PWD\.vr-test-deps;$PWD\.test-deps"
.\.venv-server\Scripts\python.exe -c "import sys; sys.path.insert(0,r'.venv-server/Lib/site-packages'); import unittest; result=unittest.TextTestRunner().run(unittest.defaultTestLoader.discover('tests')); raise SystemExit(not result.wasSuccessful())"
```

## Visual evidence

See [generated Qt previews](../../screenshots/new-jamming/README.md) and the
[preview inspection record](new-jamming-preview-2026-12-07.md). These are generated
from the native Lua widget tree. They do not prove DCS font rendering, input,
terrain, headset readability or VR performance.

## Live checks and distribution

**NOT TESTED:** live DCS desktop, headset, SA-10 engagement calibration,
two-player LAN/external sessions, IADS coexistence and live missile effects.
No DCS version/profile/mission is recorded because no live run occurred.
No source was pushed, installed or deployed; no mission archive or running
service was changed. The [live checklist and rollback](../NEW-JAMMING.md#validation-and-deployment)
defines the next coordinated test step.
