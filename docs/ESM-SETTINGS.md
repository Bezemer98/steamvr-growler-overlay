# ESM setup

Adapter **1.16** provides a separate ESM tab with **SETUP**, **STATUS**, **TDOA**,
**EVENTS** and **OPTIONS** views.
Its controls are gameplay abstractions, not verified ALQ-218 cockpit controls.
The layout follows the supplied Designer.jpg reference while preserving the
existing native header, DCS mouse, scaling and transfer overlay.

## Collection modes

| Mode | Simultaneous building tracks | Analysis speed |
| --- | --- | --- |
| WIDE | 10 | 0.75x |
| BALANCED | 5 | 1x (existing reference timings) |
| FOCUS | 2 | 2x |

These are exact mode rates, including when fewer tracks are available. Threat
and sector priorities rank admission to slots; they do not multiply speed.
FOCUS uses its two manually chosen dropdown slots. Accepted TDOA jobs take
priority in collection slots and can displace a lower-priority collection target.
They do not increase the mode's collection capacity. Other emitters retain
basic bearing warnings and freshness; their geolocation history ages normally
without new independent analysis. Storage remains bounded to 32 tracks.

Raw sensing runs every two mission seconds with the panel closed or TX off.
Speed changes usable analysis integration and measurement refinement. Movement,
AoA geometry, accuracy, observation age and the Q3/Q4 objective still matter.
A stationary aircraft cannot create missing triangulation. Exceptional local
Q5 retains its fifteen-minute wall-time and excellent-geometry conditions.

SETUP threat priorities match the jammer emitter filter: ALL, EWR, SAM, SHORAD,
SEA and OTHER. The existing CUSTOM WATCHLIST option is retained. Sector and
sharing settings remain separate. CUSTOM opens an
editor for up to eight observed radar types, with staged checkboxes, SELECT PAGE,
CLEAR ALL, APPLY and CANCEL. APPLY atomically replaces the watchlist and selects
CUSTOM; CANCEL sends no watchlist or plan change. Choices are paged in groups
of four so all 32 tracked emitters remain accessible within protocol limits.

## Manual TDOA and partner capacity

Requests are communicated inside the authoritative server mission, not through
chat or a new connection. An authenticated SET creates the requester's job. The
two-second receiver service reserves a partner slot when available. That
partner's normal STATUS response returns the accepted job; observations and
timing samples remain inside the mission sandbox.

Accepted slots read **Shared by <callsign>**. The server uses the requester's
aircraft callsign when available, otherwise its pilot name, then its slot name.
The bounded display label is separate from authentication and job identity.

Each aircraft has **two TDOA slots total**, shared between its own manually
selected targets and accepted partner jobs. Select a radar in TDOA SLOT 1 or 2
and the server requests cooperative timing for that specific emitter identity.
A same-flight, same-coalition partner automatically accepts if a slot is free.
Accepting consumes one of the partner's two TDOA slots. Full partners keep their
existing assignments; a waiting request may be accepted after space is released.
Two aircraft selecting the same emitter can cooperate using one slot each.
Automatic AoA sharing continues independently for active collection tracks.
No timing measurements are created for unselected/unaccepted emitters.

Choose NONE / RELEASE SLOT to stop a slot. Releasing a partner job dismisses that
specific request until its owner issues a new request. Own requests expire after
five mission minutes. Sharing OFF, disconnect, pilot/slot/coalition changes and
emitter replacement invalidate participation. Slot choice never changes jammer
picks, power or transmission. TDOA still needs both receivers to observe the same
emitter, 15–60 NM separation and 30–120-degree crossing geometry. The timing
model remains synthetic and noisy. A slot reservation does not guarantee a fix.

## Status and native dropdowns

TDOA captures the current Q3/Q4 objective and default auto-release setting when
each request is created. Later changes to defaults do not alter existing jobs.
The requester's live estimated track must satisfy its captured goal continuously
for six mission seconds, with observations no older than six seconds. Quality
fluctuations or sampling gaps reset the stability timer. Completion is an
irreversible milestone for that request, not a promise of current precision.

TDOA shows OBJECTIVE MET with HOLD TDOA / RELEASE. HOLD keeps timing slots until
release or the original five-minute expiry; it does not extend the request.
AUTO RELEASE can be changed per owned request. Releasing an owned request frees
its matching borrowed slots immediately, preserving independent requests for
the same emitter. A partner can RELEASE its own borrowed slot, but cannot
change the requester's policy or close the originating request. Track-memory
HOLD is separate. The most recent completed fix is displayed with its timestamp,
estimated coordinates and full ellipse. Four snapshots are retained internally;
the live track continues aging and may lose quality after timing is released.

EVENTS retains 32 events per current receiver identity, newest first, in pages
of four. NEW EMITTER occurs once per track identity; TRANSMISSION LOST means
no usable observations for over 15 seconds; REACQUIRED occurs when observations
resume. Range, LOS and receiver availability can cause a loss, so it never
confirms destruction. POSSIBLE RELOCATION attaches to the existing three-sample
inconsistency/rebuild detector only after that track has established Q3.
Detection uses noisy measurements against the previous fit, not truth motion.
Selecting an event inspects the live track if it still exists. F10 provides
the same history and settings; no panel polling is needed to generate events.

OPTIONS controls fix-ready alerts: OFF / FOCUSED & TDOA / ALL TRACKS, defaulting
to FOCUSED & TDOA. A stable objective produces a unit-specific six-second DCS
message even with the panel closed, a brief panel-header notice and a history
entry. Repeated polls, ordinary quality fluctuation and reopening the panel do
not re-alert. A changed objective, estimator rebuild or new request can produce
a new fix event. OFF suppresses notices, preserving relevant history.

CHIME defaults OFF. When enabled it plays the Windows SystemAsterisk sound
asynchronously on the client default output; no mission-wide sound is sent.
The first status snapshot after a reconnect, slot/mission/command-context or
receiver change establishes a baseline without replaying past fixes. Alerts
older than eight mission seconds are silent. Simultaneous fixes remain separate
history/unit-text events; the panel header and chime coalesce to the latest.
Windows sound-scheme availability and actual headset output need live checking.

STATUS provides a track dropdown, quality, estimated coordinates, observation
age, contributors, LOCAL AOA / COOPERATIVE AOA / TDOA ACTIVE, limiting factor,
and full 95% ellipse dimensions. The small ellipse graphic uses the estimated
axis ratio and heading, scaled to its box. It uses a separate bounded 42-line
native widget pool; HSD drawing limits remain unchanged.

Track AUTO / HOLD / DROP retain their previous semantics. Held tracks age and
lose precision. Dropping clears local history and allows later redetection.
GUIDE ON/OFF is linked to the existing HSD helper preference. Sector heading
adjustments and RESTORE ESM DEFAULTS are on STATUS.

Dropdowns use a bounded popup made from the same native DCS buttons and skins.
The opaque surface consumes underlying clicks. Popup content is paged, closes
when leaving the tab or starting a transfer, and follows panel scaling. This
implementation does not rely on an unverified ComboList skin or popup API.

## HSD TDOA information

Emitter labels append **TD** for fresh accepted timing or **TD?** for a reserved
slot waiting for useful timing. The selected-track footer shows fusion state,
contributor count, slot number, waiting reason and requester callsign for
borrowed slots. Hover for the full slot status and existing datalink information.
A **TDOA n/2** counter includes own and partner jobs. It is hidden while MAP SET
occupies that footer row; the track cues remain available. These cues are
independent of the friendly-symbol DL display selector.

## Compatibility and checks

Update the server hook, embedded mission, client relay and panel together.
STATUS requires `esmSettingsVersion=4` and `esmSettingsTransportVersion=4` for
these controls. Older versions show an update message. Session protocol v1 and
track schema 1 remain unchanged. Actions retain authenticated pilot binding,
command context, bounded values, replay protection and no automatic SET retry.

[Generated previews](../screenshots/esm-workflow/ESM-README.md) show SETUP,
STATUS, focus selections, open dropdowns, watchlist editing, resizing, silence,
offline and compatibility states. These are Qt previews, not live DCS or VR
captures. Live dropdown hit-testing, headset readability and multiplayer checks
remain pending. No installer or running mission is updated by source changes.

Track settings have no effect on jammer probability, heat, power, missile logic
or SEND TO JET transfer eligibility. Receiver-band priority and sensitivity
controls remain future work.

## EMITTERS correlation (adapter 1.17)

EMITTERS shows the same track ID, Q level, estimated coordinates, observation
age and full 95% ellipse as ESM/HSD. Bearing-only tracks show unresolved location.
SEND TO JET uses a fresh snapshot of that estimate, with terrain elevation at
the estimate. Q2 is sufficient; a fresh uncertain coordinate remains uncertain
after transfer. No perfect radar position is substituted.
