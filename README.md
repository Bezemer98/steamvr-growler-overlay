# Growler EW SteamVR

The native DCS panel controls Growler electronic warfare through the current
DCS multiplayer session. Each pilot controls the aircraft they occupy. The
panel uses the DCS cursor and opens with **Ctrl+Shift+J**.

## Install

The optional EA-18G cockpit test changes the CJS Player Module and the
shared DCS client input loader. It links the JAM page to the existing native
panel hook in the same profile when available. Close DCS, remove any earlier test with
**uninstall-mfd.bat**, then run **autoinstall-mfd.bat**.
See [MFD testing and rollback](docs/MFD-TEST.md).

- On the dedicated server, close DCS and run **autoinstall-server.bat**. It
  backs up the Growler hook and the selected mission before updating them.
- On each pilot PC, close DCS and run **autoinstall.bat**. It finds the DCS
  executable and Saved Games profile, installs the native panel, and
  registers a local relay that starts when you launch DCS normally.
- Join the server and enter an eligible `[EA-18G]` slot. Open the panel and
  check for **READY**.

The server runs EW inside DCS. The pilot relay listens only on loopback.
See [installation and migration](docs/DCS-SESSION.md) and the
[live test evidence](docs/evidence/dcs-session-2026-11-09.md).

## Controls and gameplay

The [HSD](docs/TACTICAL-MAP.md) supports emitter selection, coordinate pages
and EW datalink. The native installer bundles the cockpit component for
[SEND TO JET](docs/FA18-SEND-TO-JET.md). Existing F10 controls remain available.
The separate [ESM tab](docs/ESM-SETTINGS.md) controls passive collection priorities,
focus objectives, cooperative fixes and track retention.
The `new-jamming` branch adds [per-pod barrage and deception](docs/NEW-JAMMING.md),
using the existing ESM tracks and native EW panel. Live DCS calibration is pending.
For testing with one connected pilot, use the [solo TDOA mission](docs/SOLO-TDOA-TEST.md).
On the radar jamming branch, select individual radars within a battery;
each offensive channel affects one radar unit. See [radar jamming](docs/RADAR-JAMMING.md)
for the behaviour, update requirements and test procedure.

The supplied `Growler_AEA_Script_v2_0_jam_rework.lua` is the gameplay
baseline. The integrated `dcs/Growler_AEA_Script.lua` exposes the mission
API and includes the changes described in
[mission script versions](docs/MISSION-SCRIPT-VERSIONS.md).

See the [architecture](docs/architecture.md), [protocol](docs/protocol.md)
and [Git workflow](docs/git-workflow.md).
