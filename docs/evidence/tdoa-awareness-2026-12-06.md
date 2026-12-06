# TDOA sharing awareness · 6 December 2026

Branch Tracks, based on `8a2879f8557e1e70dc168d172a967e5710bed061`.
Adapter **1.15**, ESM settings/transport capability **v3**. Session protocol v1
and track schema 1 remain unchanged. No installed server or client was changed.
The user reported that the preceding one-client test appeared to work; that is
not live validation of the new labels, HSD cues or category selector.

## Changes

Accepted partner slots show Shared by <callsign>. The label comes from the live,
validated requester aircraft, with pilot/slot fallbacks. Control characters
are removed and UTF-8 labels are bounded safely. Display labels never become
command identities. Expired/replaced requesters cannot acquire a new label on
the old job.

HSD shows TD / TD? emitter tags, selected-track fusion/contributor/slot/waiting
information and sharing origin. TDOA n/2 includes borrowed slots. MAP SET hides
only the counter that would overlap its controls. These cues remain independent
of friendly datalink display visibility. Full callsigns/status remain in tooltips.

Threat priorities now include ALL, EWR, SAM, SHORAD, SEA and OTHER, matching the
jammer emitter filter, with the existing custom-watchlist editor retained.
Collection rates, geometry gates, jamming and cockpit transfer are unchanged.

The test helper adds Partner requests your selected track. This produces a
real mission-side reverse request from the simulated receiver, allowing a
single human to see an incoming Shared by label. The AI stays passive and
has no authenticated player-command access. The committed test mission was
rebuilt with the current adapter and helper.

## Validation

Automated PASS: the full Git-selected run executed 369 tests, with 368 passing
and one SDL2 virtual-controller dependency skip. After fixing an empty notice
that hid the current pilot header in previews, all 63 native-panel tests passed,
including the additional regression. The combined runs cover 370 distinct
tests, with 369 passing and the same dependency skip.

Checks include requester identity/fallback/stale attribution, category admission
priority and dropdown choices, active/waiting HSD cues with friendly DL hidden,
MAP SET layout, reverse simulated requests, existing TDOA geometry/capacity,
pilot/slot binding, protocol and installer regressions. ZIP CRC and embedded
adapter/helper byte equality pass. `git diff --check` passes.

[Generated previews](../../screenshots/tdoa-awareness/ESM-README.md) use the
actual native widgets and mission reports against synthetic DCS fixtures.
Shared-slot, active HSD, geometry-limited HSD, minimum-size HSD and category
dropdown views were inspected. The recipient header identifies Bravo while
the borrowed slots correctly identify requester Enfield11. New views preserve
the earlier screenshot sets. These are Qt previews, not live DCS/VR captures.

Live client/server reload, F10 reverse-request interaction, callsign availability
on the user's aircraft, two-client behaviour and headset readability remain
pending. Update the server hook, embedded mission, relay and client panel
together before testing; capability v2 is intentionally not accepted for the
new selector. Use repository installers and their backups for deployment and
rollback. No live installation or restart was performed for this change.
