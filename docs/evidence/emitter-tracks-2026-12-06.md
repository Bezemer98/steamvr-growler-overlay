# EMITTERS correlation and estimated waypoint export — 6 December 2026

Server PC SERVERT. Branch codex/emitters-tracks, based on main d114a3e.
Adapter 1.17; session protocol and target paging remain v1. Runtime revision is
the commit containing this evidence. No installed server/client files changed.

EMITTERS target records use the same receiver summary as ESM and HSD, adding
track ID, quality, estimate, observation age and uncertainty ellipse. Native
rows display estimated coordinates/range and bearing; unresolved rows do not
fall back to truth coordinates from the legacy coordinate page.

SEND TO JET snapshots the fresh estimated grid coordinate, converts it to
lat/lon and samples terrain elevation there. Requires a correlated current
emitter/receiver identity, Q2+ located estimate, observation age <=15 seconds,
estimated range <=100 NM and valid terrain conversion. Original emitter
eligibility, aircraft-ID validation and one-waypoint/51–58/59/cancel/warning
rules remain. The aircraft receives an uncertain estimate, not guaranteed
target-quality coordinates. Jamming calculations are unchanged.

Automated PASS: 403 tests, 402 passed and one SDL2 dependency skip. Tests cover
equality between target-page and HSD summaries, export differing from truth,
terrain elevation sampled at the estimate, unresolved/stale/replaced emitters,
range/eligibility, numeric aircraft ID, occupant isolation and UI correlation.
Old truth-position waypoint assertions were replaced by real integrated-mission
tests. ZIP CRC and embedded adapter equality pass; git diff --check passes.

Generated Qt previews inspected: [EMITTERS](../../screenshots/emitter-tracks/45-emitter-tracks.png)
and [transfer selection](../../screenshots/emitter-tracks/46-emitter-estimate-transfer.png).
The renderer's bounds/overlap checks pass, including its minimum-size, empty,
stale and dense scenes. These are native-widget fixture renders, not live DCS
or VR captures. Regenerate with `python docs/render_native_ui.py --output-dir screenshots/emitter-tracks`.

The repository solo test mission embeds 1.17. Installed Saved Games copies are
unchanged. Pending: server/client installers, mission reload and loaded-version
log confirmation, live terrain sampling, cockpit coordinate comparison and VR
readability/hit-testing. No LAN/external multiplayer test was run. Use installer
hook/mission backups and the previous mission to roll back a later deployment.
