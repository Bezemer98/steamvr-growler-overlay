# ESM dropdowns and manual TDOA · 6 December 2026

Branch `Tracks`, based on `675793016f01b04033d5b8b3f1aec77fa36b5b36`, with
local adapter **1.13** changes. No commit, push, install, mission update or
server restart was performed. Existing unrelated and untracked work remains.

## Behaviour

- WIDE builds at most ten tracks at 0.75x; BALANCED five at 1x; FOCUS two at
  2x. Focus uses manually chosen slots. Other emitters retain bearing warnings.
  Threat/sector priority ranks admission without increasing the rate or cap.
- TDOA has two slots per aircraft, including accepted partner jobs. Requester
  chooses a target; a live same-flight partner auto-accepts when space is free.
  Full partners retain existing assignments. Waiting jobs can join after a slot
  is released. Mutual requests for the same emitter use one slot each.
- Selection, capacity, identity, lifetime, sharing and geometry are checked on
  the server. No unselected third emitter gets timing measurements. Clearing
  a selection removes its active TDOA indication. Removing timing evidence
  does not refresh the age of an old fit. Local Q5 retains wall-time gating.
- SETUP / STATUS and bounded native-button dropdown surfaces follow Designer.jpg.
  Watchlist edits are staged and applied atomically. Eight choices per page
  expose up to 32 tracks while preserving bounded STATUS payloads.
- STATUS shows estimated coordinates, 95% uncertainty dimensions and a small
  ellipse using its actual axis ratio/heading. Its separate 42-line pool leaves
  the HSD renderer's default pools unchanged. Scaling redraws the plot.
- Jammer calculations, power, heat, missile behaviour, manual jammer picks and
  SEND TO JET remain unchanged. Matching F10 slot controls use the same state.

## Automated PASS

The Git-selected suite plus `test_esm_settings` ran **360 tests**: 359 passed,
one SDL2 virtual-controller dependency check skipped. This excludes the existing
untracked radar-probe work. After the final fit-age and resize adjustments,
the 28 tracker tests, 11 settings tests and 60 native-panel tests passed again.
`git diff --check` passes.

Tests cover exact mode rates/caps, explicit focus selection, geometry, manual
TDOA, partner slot consumption, full-partner behaviour, capacity release,
mutual requests, replacement/disconnect/sharing cleanup, malformed IDs,
pagination, watchlist cancellation, retention, transport validation and stale
or incompatible UI states. Tests use Lua 5.1 and actual mission/UI source.

## Generated-preview inspection PASS

[Ten ESM previews](../../screenshots/esm-dropdowns/ESM-README.md) include SETUP,
STATUS, FOCUS, the track dropdown, watchlist modal, minimum/large scale, held
silent tracks, incompatible servers and offline state. All ten were visually
inspected. Bounds/overlap checks pass, with intentional popup layers handled
separately. Existing panel views were also regenerated in this new directory,
preserving earlier evidence. The status mini-ellipse uses native pixel widgets.

```powershell
.\.venv-server\Scripts\python.exe docs\render_native_ui.py --output-dir screenshots\esm-dropdowns
```

These are Qt layout previews against synthetic DCS fixtures, not live DCS or
headset captures. They do not prove live popup hit-testing or performance.

## Live checks NOT TESTED

Update the server hook, embedded test mission and client relay/panel together
after committing and distributing the intended revision through GitHub.
Settings and transport capability v2 are required; session protocol remains v1.
Confirm loaded adapter 1.13 in server logs after mission reload.

Pending coordinated tests include native popup selection/cancel/paging, mouse
blocking, resizing and VR readability, two-client TDOA slot consumption/full
capacity/release, contributor loss, slot/reconnect and mission restart. Use the
repository installers and their backups for deployment and rollback. No live
installation or loaded-version claim is made by this source-only validation.
