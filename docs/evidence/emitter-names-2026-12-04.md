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
