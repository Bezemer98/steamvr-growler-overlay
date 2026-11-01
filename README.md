# Growler EW SteamVR

Local development workspace for a VR control panel for the supplied Growler jamming script.

For sharing updates between the server and VR PC, see the
[Git workflow](docs/git-workflow.md). VR-PC dependencies are installed with
`uv pip install --python .\.venv-client\Scripts\python.exe -r requirements.txt`.

For server updates, double-click **`update-dcs-server.bat`**. It pulls the latest
code and backs up/replaces this project's server hook. To update an embedded
mission script too, run `update-dcs-server.bat -Mission "C:\path\mission.miz"`.
See the [server updater instructions](docs/git-workflow.md#server-updater).

The default client uses a **native DCS GUI panel and DCS's own mouse**. Press
**Ctrl+Shift+J inside DCS** to show/hide it. Its connection relay has no desktop
window and does not capture the mouse or disable DCS devices. See
[native DCS panel setup](docs/NATIVE-DCS-PANEL.md).
The external SteamVR overlay is retained only behind `--legacy-steamvr`.
EMITTERS now has cycling type/range filters and [SEND TO JET](docs/FA18-SEND-TO-JET.md)
for independent waypoint selections. The Hornet waypoint component and selected
DCS-DTC helpers are bundled; no separate DCS-DTC installation is required.
Transfers require the updated server hook/mission adapter and client installer.
The native [HSD jammer panel](docs/TACTICAL-MAP.md) supports direct manual target
picking, transmitter-centered expansion, and persistent jamming reports. Initial
map setup needs the server hook and mission adapter. This release also updates
them for the F10-only visibility switch and paged transmitter coordinates.

## Goal

Provide a readable EW panel accessible with the native DCS mouse while DCS
retains foreground focus. Each pilot runs the local relay and native panel on
their own PC and controls only their own occupied Growler. Keep F10 as a fallback.

## Protected gameplay source

`Growler_AEA_Script_v2_0_jam_rework.lua` is the source file supplied for this project. Its jamming calculations and in-mission behavior are the baseline to preserve. UI integration should add a small, validated control/status API and route existing F10 actions through the same state changes; it must not replace or rewrite the jamming model. The `fixes` branch intentionally updates heat caps and CJS pod detection in the integrated script; the supplied source remains unchanged. See [mission script versions](docs/MISSION-SCRIPT-VERSIONS.md).

## Local environment discovered

- DCS client profile: `%USERPROFILE%\Saved Games\DCS`
- Dedicated-server profile: `%USERPROFILE%\Saved Games\DCS.release_server`
- The server profile already has SRS, DCS Server Bot, LotATC, and Tacview hooks in `Scripts\Hooks`.
- The agreed server hook install folder is `C:\Users\koenb\Saved Games\DCS.release_server\Scripts\Hooks`.

Do not overwrite existing server hooks or install files until integration is ready. Keep secrets and pilot tokens out of the repository.

## Planned components

- `overlay/` - SteamVR/OpenVR overlay and oversized controller UI
- `dcs/` - server hook and the adapted mission script
- `config/` - safe examples and local-only settings
- `docs/` - install, multiplayer, and troubleshooting notes

## Current status

The 30 October bridge fix uses `mission -> a_do_script` for commands and DCS
`userEvent -> onGameEvent` for replies. It bypasses the empty-return behavior
seen in the 29 October logs. The hook performs a read-only mission/API startup
self-test. The real DCS mission/API status round trip passed on 30 October;
paired-pilot control and SteamVR validation are still required.
See [bridge fix notes](docs/mission-bridge-fix.md).

This folder continues the earlier build. Connection setup now uses a server IP
and TCP port 44321 with a locally generated, pinned TLS certificate. A domain
and purchased certificate are unnecessary. SRS/Olympus keep their own ports.

LAN setup: the server is `192.168.1.76` and the VR client is `192.168.1.75`.
The prepared `config/connection.lan.json` profile connects the VR PC to
`192.168.1.76:44321` and automatically verifies the server certificate. Pilots
do not install or manually verify a CRT. The DCS hook stays on server loopback
`127.0.0.1:44322`. See the LAN and external-pilot sections in the install guide.

No manual UCID entry is needed. The overlay generates a private credential and
shows a `/growler <code>` command to enter in DCS chat. The server uses the chat
sender's DCS identity and follows their occupied unit. The existing `[EA-18G]`
unit-name prefix and per-unit jammer initialization determine eligibility. Each
eligible aircraft keeps an independent jammer instance. Pair again after a DCS
server restart; ordinary overlay reconnects retain pairing while the hook runs.

See [installation steps](docs/install-and-configuration.md). Tests cover local
TLS, pairing expiry, multiple pilots, slot changes, and overlay replacement.
Live DCS/SteamVR testing is still required.

- The supplied v2.0 Lua file is preserved unchanged at the project root.
- A mission-side UI adapter is in `dcs/Growler_AEA_Script.lua`; it validates controls and reads state while leaving the existing jamming model intact.
- A loopback-only DCS hook and TLS TCP relay are in `dcs/` and `server/`.
- The Qt panel contains the full F10 control inventory and targets live SteamVR/OpenVR overlay rendering.
- The server mission/API round trip and desktop controls have been verified. The
  latest native VR mouse handoff still needs the VR-PC acceptance check in
  [mouse setup and controls](docs/VR-MOUSE-CONTROLS.md).

See [`docs/architecture.md`](docs/architecture.md), [`docs/protocol.md`](docs/protocol.md), and [`docs/f10-control-inventory.md`](docs/f10-control-inventory.md) for the integration design and scope.
