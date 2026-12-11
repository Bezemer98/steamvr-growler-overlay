# Pod channel cards · 11 December 2026

## Source and environment

Server PC verified as `SERVERT`. Work is on `new-jamming`, based on
`7bff7fc487c62af150957cdfc5f2cdcec3d2ad2d`. This is source validation, not a
running DCS version record. The intended mission adapter is 1.20; the numeric
DCS session protocol and existing gameplay calibration remain unchanged.

Only implementation, tests, documentation and production previews belong to
this change. Pre-existing untracked probes, design briefs, concept screenshots,
archives and historical evidence are preserved separately.

## Implemented behaviour

- One native card per current pod, with two or three columns, modes, supported
  bands, barrage power, heat and server-confirmed channel assignments.
- Click an ATTACK channel to open a bounded three-row paged target popover.
  Compatible current tracks precede unavailable entries, with explicit reasons.
  Selecting or clearing sends one command; displayed assignment changes only
  after authoritative STATUS. PROTECT shows automatic radar preparation.
- Explicit pins bind pod/channel, receiver track and radar runtime identities.
  Replacement/clear releases only that channel's old effect. Capacity loss,
  pod replacement, global deselection and receiver changes clean up bindings.
- The old three global report cards, duplicate caption, redundant transmission
  controls and permanent lower emitter list are absent from this layout.
  The native blank draggable title strip remains.
- F10 channel submenus use the same validated operation. Existing HSD/EMITTERS
  global picks continue to fill unreserved channels. SEND TO JET is unchanged.

## Automated PASS

The discovery suite passes **430 tests**, including Lua 5.1 mission, widget,
hook and relay fixtures. Thirteen additional cases cover channel replacement,
clear, duplicate/stale/foreign tracks, band/quality/capacity/role restrictions,
receiver changes, jettison, F10 parity, server confirmation, context cleanup,
resizing, capability pairing and no timeout retransmission.

Existing environment: Python 3.13.1, Lupa 2.8 with Lua 5.1, PySide6 6.12.1.
Use the matching `.venv-server/Lib/site-packages` before `.test-deps` and
`.vr-test-deps` when reproducing discovery with this server environment.
`git diff --check` passes. The supplied gameplay reference remains unchanged.

## Generated-preview inspection PASS

All [twelve production previews](../../screenshots/pod-channel-cards/README.md)
were inspected. The Qt renderer executes the actual Lua widget tree and native
skins; these are not live DCS screenshots or headset tests. Cases include two
and three pods, both popovers, minimum sizes, unavailable/empty data, one pod,
old hook capability, long labels, lost targets and CONFIGURE. Bounds and overlap
assertions pass; intentional popover layering is exempt from overlap rejection.
The two/three-card OPERATE heights are 570/680 at the default width of 660;
other pages retain height 720. The minimum scale is 0.6.

Regenerate from the repository root:

```powershell
.\.venv-server\Scripts\python.exe docs/render_native_ui.py --pod-cards --output-dir screenshots/pod-channel-cards
```

## Live acceptance NOT TESTED

No installed files, mission archives, DCS processes or client checkouts were
changed. No live DCS version, mission, headset or LAN/external route applies to
this source-only run. The source branch is distributed through GitHub separately.

After both PCs pull the same pushed revision, close DCS and use the existing
server installer for the intended test mission/profile and the client installer
on VR PC. Verify adapter 1.20 in running mission logs and assignment capability
v1 in STATUS. Installer backups provide the rollback; reload to verify it.

Pending: Server PC actual emission/recovery and rearm checks; VR PC desktop
click routing, drag/resize and headset readability/performance; VR PC plus 4G PC
two-player independence, shared radar, reconnect, slot/coalition and mission
changes. Record the actual LAN/external connection. Do not equate mocks or Qt
previews with these live checks.
