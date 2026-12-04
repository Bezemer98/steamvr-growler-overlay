# Emitter names · 4 December 2026

## Requested behaviour

The user reported that integrated individual-radar jamming works and supplied
desktop DCS captures with the old `SA-10 / SA10-4` label. The request is to
display the radar designation, such as **Big Bird**, rather than the mission
editor unit name. The captures do not establish the client machine, exact
revision, connection or headset validation; those details remain unconfirmed.

Adapter **1.8** uses exact DCS radar types and the existing HARM/ALIC catalog to
produce emitter names. The SA-10 search/tracking names are **Big Bird**,
**Clam Shell** and **Flap Lid**. Other supported radars use their emitter or
equipment designation. Unknown/modded types and naval units fall back to their
DCS type display name or raw type; no internal ship antenna is inferred.

References: ED's [Su-25T emitter table, printed page 60](https://api.digitalcombatsimulator.com/upload/iblock/61b/DCS%20World%20Su-25T%20Flight%20Manual%20EN.pdf#page=64),
[Hornet RWR/ALIC appendix](https://www.digitalcombatsimulator.com/upload/iblock/8d7/2s3e89jqknz7xmti8hrhe1bjt2uw1s3e/DCS%20FA-18C%20Early%20Access%20Guide%20EN.pdf#page=427),
and [ED's radar equipment/ALIC table](https://www.digitalcombatsimulator.com/upload/iblock/59b/a9dv0tvbah95d8ik2s1wn5ebk6tbf4wg/DCS%20FA-18C%20Early%20Access%20Guide%20DE.pdf#page=265).
The human-readable emitter designation is used instead of an aircraft-specific
short RWR symbol. The installed DCS `AN_ALR_HarmIDs.lua` supplied type-to-ID
cross-checks; HARM IDs were not changed.

## Automated and preview validation

The integrated Lua 5.1 fixture checks `SA10-4` displaying **Big Bird** in
TARGETS, STATUS, MAP, DLINK, waypoint snapshots and F10 markers/menu labels.
Commands still use `SA10-4`. Equal-name radars remain independently selectable
and have distinct numbered F10 rows. Catalog coverage includes SA-10 variants,
Tin Shield, Buk search/tracking radars, older SAMs, EWRs and Western equipment.
The native panel fixture checks that two Big Bird rows send different unit IDs
and that header/map widgets use emitter labels. Gameplay calculations and the
supplied v2.0 reference remain unchanged.
The committed regression suite passed **311 tests**, with no failures, errors
or skips, using the existing Python 3.13/Lupa Lua 5.1 environment. The seven
pre-existing untracked radar-probe tests were excluded from this reproducible
committed-suite count. `git diff --check` passed.

[Fifteen generated Qt previews](../../screenshots/emitter-names/README.md) cover
normal/expanded HSD, emitter rows, repeated Big Bird names, long fallback names,
small widths, empty/stale/disabled views, pending/failed effects and transfer
messages. Bounds/overlap assertions and visual inspection passed. These are
layout previews, not live DCS/headset captures; the fixture omits native terrain.
The [previous previews](../../screenshots/radar-based-jamming/README.md) remain
available for comparison.

The existing compatible native client consumes `displayName`; this update
requires the new server mission adapter, without another client reinstall.
Live client display/headset acceptance of the new names remains pending.

## Server installation PASS

The user explicitly authorized closing the server if needed. Machine identity
was rechecked as **SERVERT**. The currently running dedicated-server process
and actual mission were inspected rather than reusing the earlier mission
selection: `DCS.release_server` now uses rotation entry 2,
`Missions/Marianas Growler HSD Test23mi333z.miz`.

Runtime source revision **`0b324c69fffe5eeab2230dd253c6013a129e521c`** was
committed/pushed on `codex/radar-based-jamming`, and `git pull --ff-only` on
Server PC succeeded before installation. Only the verified dedicated-server
process was closed. The existing server autoinstaller updated the hook, loose
mission source and this active embedded mission script, retaining DCS session
transport. The earlier rotation entry 1 mission was not updated in this step.

The mission archive passed ZIP integrity and the embedded script/installed
source/hook matched the committed files. Installed adapter: **1.8**. Installed
hook SHA-256 remained
`f12155285db662f5506d413105b3f269bb60bd643f77a4c569386aea701035a3`.
Updated active mission SHA-256:
`0a205cc76c0a495413f2a199eafdd0b10dc42b8256ac5fa25c88cc28cbfed0b2`.

Backups, relative to `DCS.release_server`:

- `Missions/Marianas Growler HSD Test23mi333z.miz.20261204-133120-850.bak`.
  Hash matches the pre-install archive:
  `ae97e38f19dd9739d84222b98a7a4ea48f1e9e817d94c724b292cd20e1da663e`.
- `Scripts/GrowlerBackups/20261204-133120-850/` holds the previous hook/source.

Rollback: close only this dedicated-server instance during a coordinated
window, restore this mission backup to its original name and the backed-up
hook/source to their installed paths, then restart the same profile and
verify the restored adapter/API log markers. Preserve the other mission copy
and all unrelated services/hooks.

Restarted the installed dedicated-server executable with
`-w DCS.release_server`. This launch reports DCS **2.9.32.30490**. Sanitized
startup markers below are **UTC** (Amsterdam/CET is one hour later):

```text
2026-12-04 12:32:04.192 Experimental DCS session EW RPC handlers registered
2026-12-04 12:32:14.257 simulation started, state=ssRunning
2026-12-04 12:32:15.071 Mission adapter v1.8 loaded (gameplay baseline v2.0; protocol v1)
2026-12-04 12:32:26.053 Mission sandbox/API round trip verified
```

The running server owned the configured UDP game listener on **10308**.
No Growler Lua update/jamming/defense error was observed in this startup window.
This verifies server installation/load/API startup, without claiming a LAN or
external access test. Live client display/headset confirmation of the new
labels remains pending; rejoin the updated server using the existing clients.

## User confirmation

After the adapter 1.8 server update, the user confirmed that the emitter-name
change worked live. This records the user's functional confirmation; the client
machine, connection and headset-specific checks were not independently recorded.
