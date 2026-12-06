# Solo TDOA test feedback — 6 December 2026

Server PC SERVERT, branch codex/emitters-tracks, baseline c25e8b6. Adapter 1.18,
test helper revision 2; session protocol v1 and ESM capability 4 unchanged.

The user clarified that F10 ENABLED/DISABLED and BUSY/FREE changes were missing
from EW. Those flags previously stayed in mission-only test configuration;
normal slot/track reports did not expose them. F10 slot reservations alone are
not proof that timing samples are usable.

New VR PC logs show GUI ready at 17:34:40 local, the final session reconnect at
17:35:03 and no further reported disconnect until exit at 17:41:36. No repeat
WidgetSetEnabled GUI/LuaHooks failure appears in that capture. Initial loading
heartbeat gaps remain separate from this test-status omission. Raw client logs
and private configuration were not added to Git.

## Changes and checks

The explicitly opted-in mission now sends testReceiver state only to its
authenticated owner-slot response: requested enabled/busy state, actual receiver
availability and slot usage, pending/applied state and bounded last action/result.
All ESM views show a compact SIM footer; TDOA shows a detailed SIM PARTNER header.
Normal missions have no testReceiver field. A failed reverse request also has a
panel-visible reason. No artificial timing/fix is created by the feedback.

The helper records actual F10 actions. The updater refreshes recognized embedded
helpers alongside the adapter while retaining their configuration prefix.
The repository mission is refreshed from the exact user-named Saved Games
Marianas Growler Solo TDOA T222222est.miz. Only the two Lua archive members
change; routes, trigger/resource tables, slots and all six radars are preserved.
The farther battery can start outside useful cooperative crossing geometry.

Automated PASS: 409 tests, 408 passed, one SDL2 dependency skip. Coverage includes
real F10 callback -> mission service -> EW status propagation for all four
toggles, pending/applied state, ordinary-mission isolation, reverse failure,
native footer/header feedback and updater configuration/member preservation.
ZIP CRC and embedded source equality pass. git diff --check passes.

Generated Qt previews inspected: [BUSY](../../screenshots/solo-tdoa-feedback/49-sim-partner-busy.png),
[DISABLED](../../screenshots/solo-tdoa-feedback/50-sim-partner-disabled.png),
[FREE](../../screenshots/solo-tdoa-feedback/51-sim-partner-free.png). Layout
bounds/overlap checks pass. These are native-widget fixture renders, not new
live DCS/headset tests.

## Deployment / live follow-up

Use the repository server updater with explicit DCS.release_server profile and
the exact named mission. It creates a timestamped mission backup and hook/source
backups. Restore that mission backup and matching integration backups to roll
back. Do not start/restart DCS as part of this update. Loaded adapter 1.18 and
live TDOA result validation require the user to reload the mission afterwards.

VR PC must pull this branch and rerun autoinstall.bat with DCS closed to obtain
the new display. Watch SIM ON/OFF/BUSY, slot use and APPLYING/APPLIED. Allow two
seconds plus a status poll for flag application, and eight seconds when checking
expiration of previous timing evidence. BUSY does not turn off AoA sharing or
erase prior track quality. Actual VR display and geometry-dependent timing in
the modified mission remain pending live confirmation.
