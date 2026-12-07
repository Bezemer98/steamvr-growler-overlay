# Individual radar jamming

This document records the earlier radar-control delivery. On the `new-jamming`
branch, see [per-pod jamming](NEW-JAMMING.md) for current allocation, quality,
analysis, heat and defensive behaviour. The unit-control limitations below
continue to apply.

The `codex/radar-based-jamming` branch replaces offensive battery-wide ROE
suppression with radar-unit emission control. In a battery containing Flap Lid,
Clam Shell and Big Bird, each radar is a separate pick. One offensive channel
serves one radar. Selecting Flap Lid does not issue commands to Clam Shell,
Big Bird, launchers or the battery controller.

## Behaviour

- HSD, EMITTERS and the manual F10 menu identify the exact radar unit.
  Adapter 1.8 shows the radar's emitter name, such as **Big Bird**, **Clam Shell**
  or **Flap Lid**, instead of the mission editor name. The EMITTERS tooltip identifies its
  parent group, internal unit identity and that radar's HARM/ALIC ID. Nearby radars retain independent
  hit boxes even when they share an emitter name. Short labels preserve their name suffixes, with full names
  in tooltips.
  F10 menu rows also have a local row number so two equal-name, equal-range
  radars retain separate menu commands.
- Every selected radar uses its own range, geometry, band classification,
  ECCM tier, success roll, hold and reacquisition timer. Existing scoring
  formulae, numeric tuning, heat, pod allocation and defensive missile spoofing
  remain in place. EWR units are included alongside SAM radars and ships.
- Successful offensive rolls call `unit:enableEmission(false)`. There is no
  ground/naval group ROE, alarm-state, AI, movement or weapon toggle. DCS decides
  how the loss of that radar affects the battery and its missiles.
- The old offensive launcher-group missile-deletion shortcut is removed.
  A launcher group does not identify which radar is guiding a missile.
  An accepted disable command is not evidence that guidance stopped.
- **JAMMED** requires an accepted disable command and `getRadar()==false`.
  **JAM PENDING** means DCS still reports emission, or readback is unavailable.
  **CTRL FAILED** means emission control was rejected/unavailable. These last
  two states remain neutral on HSD; they do not produce green effect lines.
  REACQ remains the radar's ECCM/retry window.
- Only a radar observed emitting is initially eligible. A dark radar owned by
  Growler remains discoverable during the hold, so suppressing it does not
  remove its own selection. Naturally dark radars are not automatically enabled.
- A hold has one owner. A second pilot selecting the same radar cannot release
  the first pilot's hold. The radar becomes eligible for another roll after its
  reacquisition window; overlapping holds do not stack.
- Emission is released on expiry, TX off/overheat, deselection, lost channel,
  loss of range/LOS, burn-through, pilot departure/change, jammer destruction,
  target deactivation or coalition change. Checks run on the existing one-second
  service and two-second offensive cadences. Unit name plus runtime ID and the
  original object's existence protect restoration from replacement-unit reuse.
- Failed restores retain ownership and retry through the bounded service loop.
  **RESTORE PENDING** reports that state when the target is still being reported.
  Unsupported emission calls never fall back to group-wide suppression.

A ship is one radar-bearing DCS unit. This does not claim independent control
of its internal antennas. Use this backend with exclusive emission ownership
of the affected radars; uncoordinated IADS/mission scripts can also change the
emission flag, and DCS readback does not identify the writer. Such coexistence
is not validated by this change.

## Transport and other controls

STATUS identifies adapter **1.8**, radar emission model **v1** and target scope
`RADAR`. Session protocol **v1**, authentication, current-slot command context,
replay protection and one outstanding request per player remain in place.
The new bounded target pages avoid putting every radar into one 4 KB reply.
The worker refreshes authoritative STATUS while collecting those pages and
discards incomplete lists on aircraft/mission changes. See [protocol](protocol.md).

DLINK shares the selected radar's identity and position. SEND TO JET also uses
that exact radar position, with the existing one-waypoint limit and transfer
controls. Passive discovery remains independent of TX and the effective jam
range, with the existing 100 NM UI export limit. The older RWR text feed still
summarises groups; it is not the native panel's selection or effect backend.

## Update and rollback

Server PC was subsequently updated at the user's request on 4 December 2026;
adapter 1.7 loading and the mission API check were verified. See the
[server deployment record](evidence/radar-based-jamming-server-2026-12-04.md).
The subsequent [emitter-name update](evidence/emitter-names-2026-12-04.md#server-installation-pass)
installed adapter 1.8 in the user's active `Marianas Growler HSD Test23mi333z.miz`
mission and verified startup/API operation after an authorized restart.
Client/headset confirmation of the new names remains pending. Coordinate a
test window before further deployment, and use a test mission copy first.

1. On Server PC and participating clients, check local Git changes and use
   `git switch codex/radar-based-jamming` and `git pull --ff-only`. Stop if
   local changes conflict or histories diverge. Record `git rev-parse HEAD`
   on each participating machine and use the same revision.
2. With the intended Server PC DCS profile/mission confirmed and DCS closed,
   run `autoinstall-server.bat` using explicit profile and test-mission arguments
   when needed. Both the hook and embedded mission script must be updated.
   The updater recognises integrated revisions without requiring their old
   gameplay prefix, while retaining the stable filename and API signatures.
3. With DCS closed on each client, run `autoinstall.bat` from the updated branch
   to update the relay and native panel. An old hook with the new mission
   produces an explicit paging update requirement on the new client.
4. Reload the test mission and verify the server log reports
   `Mission adapter v1.8 loaded`. Check live STATUS for `targetScope=RADAR` and
   `jammingModel=RADAR_EMISSION`. Source hashes and installer success alone
   do not establish which embedded script the running mission loaded.

Rollback uses the installer's previous hook and mission backups, or the prior
Git revision with the matching installers during a coordinated closed-DCS
window. Reload the restored mission and verify its adapter version in logs.
Keep the supplied `Growler_AEA_Script_v2_0_jam_rework.lua` unchanged.

## Evidence and live acceptance

The user confirmed successful individual-radar control in a complete SA-10
battery in the ChatGPT history chat **Write DCS Radar Test**. That is the
feasibility input; it does not constitute a live test of this integrated build.
The user subsequently reported that the integrated radar jamming works and
supplied desktop DCS captures showing the 1.7 labels. Adapter 1.8 changes those
labels; it does not change jamming behaviour. The [emitter-name previews](../screenshots/emitter-names/README.md)
show the new labels, including multiple Big Bird contacts with distinct identities.
The [source validation record](evidence/radar-based-jamming-2026-12-04.md)
records 307 committed-suite tests passing and the generated-preview inspection.

Generated Qt layout previews, including normal/expanded HSD, emitter rows,
pending/failure states, long labels, dense scenes, small sizes, stale and empty
data, are in [the preview set](../screenshots/radar-based-jamming/README.md).
The existing [current previews](../screenshots/current/README.md) remain as
before-change evidence. Qt does not render DCS terrain or prove headset quality.

After deploying the test revision, check the following and record actual
machine, revision, DCS version, profile, mission, adapter/hook and connection in
`docs/evidence/`:

1. On Server PC, start with three emitting SA-10 radars in one battery and an
   independent control site. Pick only one radar, compare its emission with its
   peers, then pick two together and observe independent outcomes/recovery.
   Record tracking and launches separately from emission readback.
2. Check TX off, clearing/deselecting, channel reduction, range, terrain LOS,
   burn-through, radar destruction/replacement and mission restart. Compare
   release/recovery with the original emitting baseline. Repeat on an older
   SAM, a self-contained SHORAD and a ship, including a moving case.
3. Use VR PC and 4G PC together on their actual connection. Select different
   radars in the same battery, then the same radar. Check ownership, pilot
   departure/reconnect, slots/coalitions, stale replies and DLINK identity.
   A 4G PC run over LAN is a LAN test.
4. On VR PC, verify dense/co-located picks, tooltips, long labels, resizing,
   cursor hit-testing, readability and performance in the headset. Check one
   SEND TO JET snapshot for the selected radar without changing its transfer
   limits or cancellation workflow.

The user reports working individual-radar jamming. Structured multiplayer/VR
acceptance and live client confirmation of the 1.8 labels remain pending.
Server installation, mission load and API startup are verified separately in
the deployment records; they do not establish client display/headset behaviour.
