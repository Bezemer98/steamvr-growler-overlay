# ESM activity, completion and guidance · 6 December 2026

Machine: SERVERT (Server PC). Branch Tracks, baseline
`fbc48205d4e36b059ab6920adcae48fec9a1081a`; runtime revision is the commit
containing this evidence. Adapter 1.16, ESM settings/transport capability 4.
Session protocol v1 and numeric track schema 1 remain unchanged.

## Delivered

- Observation-derived, receiver-scoped 32-event history, four rows per page.
  New/lost/reacquired events follow usable observations. Possible relocation
  uses the existing sustained bearing-inconsistency detector after Q3.
- Six-second stable fix-ready events, scoped alerts, unit-specific DCS text,
  a brief panel-header notice and optional asynchronous local Windows chime.
  Identity/context changes establish silent baselines; stale/repeated replies
  and opening the panel do not replay sound.
- Captured per-request goals, completion/holding state, policy changes keyed
  by owned request ID, explicit and automatic release, immediate borrowed-slot
  cleanup and four bounded immutable completed-fix snapshots. Independent
  requests remain intact. Borrowers can dismiss only their own participation.
- Partner-aware measured separation/crossing advice and a bounded 16-heading
  search over a 2 NM projection. Four-second status and six-second heading
  persistence reduce oscillation. The HSD line remains 10 NM long, with local
  lateral guidance when range is unresolved.
- Native TDOA, EVENTS and OPTIONS sections, matching F10 controls, capability
  allowlists and current documentation. Track choices use four rows across
  eight pages to preserve payload headroom and access to all 32 tracks.
- Repository solo test mission rebuilt with the current adapter and helper.
  Jamming, heat, power, missile effects, Q thresholds and SEND TO JET are unchanged.
  No collection-assignment feature was added.

## Automated PASS

Full Git-selected Python/Lua 5.1 suite plus the two new test modules:
**400 tests: 399 passed, one SDL2 virtual-controller dependency skip**.
The launcher tests deliberately log two failing child-runtime exits as fixtures;
their assertions pass. Run with the configured `.venv-server` environment and
`tests` on `sys.path`, selecting Git-tracked `tests/test_*.py` plus
`test_esm_workflow` and `test_esm_notifications` before staging.

Coverage includes activity without UI polling, stale estimate growth,
measurement-derived relocation, stability reset/no chatter, scoped text/audio,
reconnect/mission/context/receiver changes, matching-slot cleanup and ownership,
expiry, simultaneous-fix deduplication, F10 occupant validation, dense long-label
watchlists with all 32 choices accessible, measured guide states/steering,
native controls and current request IDs, protocol validation, installer and
existing jamming/track/waypoint regressions. STATUS budget assertions pass.

ZIP CRC and embedded adapter/helper byte equality pass for
`missions/Marianas Growler Solo TDOA Test.miz`. The original mission template
and supplied gameplay reference are unchanged. `git diff --check` passes.

## Generated-preview inspection PASS

Regenerate: `python docs/render_native_ui.py --output-dir screenshots/esm-workflow`.
[Preview manifest](../../screenshots/esm-workflow/ESM-README.md).

Inspected normal/minimum-size TDOA completion and event history, incoming shared
completion with requester-only buttons disabled, explicit HOLD, released-fix
snapshot, empty history, notification preferences, fix-ready header, active and
poor-separation HSD guidance, and the renderer's bounds/overlap checks. Previous
preview folders are preserved. These are Qt renders of native widgets driven
by mission fixtures, not live DCS or headset captures.

## NOT TESTED / deployment

No installed hook, Saved Games mission, server process or client installation
was changed. DCS version/loaded-hook evidence is not applicable to this source
validation. No LAN/external multiplayer run took place for this change.

Pending: server/client installers and mission reload; loaded adapter 1.16 and
mission API round-trip log confirmation; real unit-specific message delivery,
Windows sound-scheme/default headset output, actual VR sizing/cursor behaviour,
and two-client participation/reconnect/mission/slot/coalition changes. Use the
installer's hook/mission backups and the previous mission to roll back a later
deployment. Do not equate the simulated receiver test with a second network client.
