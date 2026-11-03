# Growler EW datalink feasibility and implementation proposal

Research date: 2 November 2026. Reviewed local `main` at
`1dfb8158bee606071d8a5b07c06f8d41ca3023cc`, current source, documentation and
recent HSD history. Research and design only; no runtime changes or installation.
The user's reference image illustrates wingman vectors and association lines.
The requested scope is EW jamming only: radar locks and air-target sharing are excluded.

User clarification: the datalink is visual situational awareness. Its primary
purpose is to show that another Growler has selected the same EW targets.
It does not coordinate jammer assignments or change any aircraft's tasking.

## Assessment

**Feasible with the existing mission script and authenticated connection.**
The mission already knows each occupied Growler's position, orientation, selected
emitter groups, active assignments and reported jammer effects. Each pilot's HSD
can receive a filtered view of other friendly Growlers and draw lines from those
aircraft to their EW targets. Pilots do not need direct connections to one another.

This is a project-specific EW sharing layer for aircraft in the same running DCS
mission. Separate DCS servers are outside this proposal. It does not require
changing the jammer probability, range, heat, channel allocation or effect model.

## Evidence in this checkout

| Component | Existing foundation and implication |
| --- | --- |
| `dcs/Growler_AEA_Script.lua`, `AEA.jammers`, `updateAll`, `vrFindPlayer` | Per-unit instances already exist. Enumeration must revalidate live existence, current human occupancy, eligibility and coalition; registry membership alone is insufficient. |
| `manualTargets`, `manualOrder`, `assigned` | Separate manual intent from assignments currently serviced by the jammer. A manual selection does not prove transmission or an effect. |
| `AEA.targets`, `applyJam`, `releaseJam`, `engageGroup` | Ground/ship effect state is shared by target group. `ts.jammer` records the owner of a successful hold. Multiple aircraft selecting a site does not mean each caused the jam. |
| `vrMap`, `vrMapPoint` | Local-meter position export, altitude and heading already work. Current MAP contains ownship and up to 12 emitter groups. |
| `dcs/Growler_TacticalMap.lua` | Existing projection, heading arrow, expansion and effect-line geometry can support wingman symbols. |
| `dcs/Growler_NativePanel.lua`, `Growler_MapRenderer.lua` | Default HSD is native DCS GUI. It has 12 emitter buttons and fixed renderer pools of 320 lines and 32 labels. Additional tracks need their own symbols and an explicit rendering budget. |
| `overlay/worker.py`, `overlay/native_panel.py` | Existing TLS polling, local GUI relay and stale-state handling can carry another read-only snapshot. MAP requests are scheduled about 1.1 seconds apart; relay map freshness is four seconds. |
| `dcs/Growler_AEA_Hook.lua`, `docs/protocol.md` | Authenticated pilot binding, one pending mission request per connection, 4096-byte mission reply limit and bounded MAP responses already exist. |

Recent commit `30239f4` added ownship-to-target effect lines. This proposal
extends that display concept to remote aircraft while keeping the existing
controls scoped to the requesting pilot. `docs/architecture.md` currently limits
responses to own EW state; implementing this requested shared display requires
updating that documented contract.

DCS officially documents object position, orientation and velocity access.
Position and heading therefore have a direct API foundation; a velocity vector
can be added if desired. The proposed default is a heading vector, consistent
with current ownship, explicitly distinguished from direction of travel.
Sources: [Object API](https://www.digitalcombatsimulator.com/en/support/faq/1259/),
[Unit API](https://www.digitalcombatsimulator.com/en/support/faq/1262/).

## Implementation options

| Option | Approach | Assessment |
| --- | --- | --- |
| Extend MAP | Add bounded wingmen, shared targets and association arrays to the existing snapshot. | Smallest prototype and naturally synchronized. The current 3800-byte JSON budget is already shared with up to 12 emitters; truncation could make flight or target data incomplete. Suitable only with explicit small-flight limits and visible omission counts. |
| Dedicated EW datalink snapshot | Add an authenticated read-only `DLINK` request beside MAP, with bounded pages if needed. Keep a separate relay cache and merge for drawing. | **Recommended.** Preserves current emitter capacity, makes sharing policy explicit and allows growth without silently overflowing MAP. Adds scheduling and snapshot-consistency work. |
| Client-to-client exchange | Each relay broadcasts its own information to other pilots or a new broker. | Possible but duplicates discovery, authentication and authoritative state that the mission already provides. No benefit for this same-server requirement. |

Use the existing TLS bridge and listener for either server-based option. A
dedicated datalink request means an additional allow-listed protocol operation,
not an additional public port. The Python byte-forwarding bridge should not need
a feature change.

## Recommended data model and sharing policy

Build one server-authoritative snapshot for each authorized recipient:

- `wingmen`: stable track identity, Mission Editor unit-name suffix, position, heading,
  altitude, TX state and optional preset/channel-use summary.
- `targets`: deduplicated group identity, system designation, representative
  emitter position and category. Include the targets referenced by shared
  associations even if absent from the recipient's local 12-contact MAP export.
- `associations`: source wingman, target identity and selected flag. These are
  sufficient for the first release. Assignment/effect details are optional later
  display enrichment, with the attribution rules below if implemented.
- Snapshot metadata: schema version, mission generation, own unit/slot identity,
  sample time, page/generation identifiers, totals and omission counts.

Only share live, occupied, eligible Growlers on the recipient's coalition.
Default participation can include every friendly script-enabled Growler,
including those using F10 without an overlay. Requiring an actively connected
overlay instead would need explicit hook-side session membership tracking.
Use the Mission Editor unit name `[EA-18G]<flight>-<member>` to assign flight
membership. The first number is the flight ID and the second is the member
number from 1 through 4. `[EA-18G]1-1` through `[EA-18G]1-4` share flight 1.
`[EA-18G]2-1` through `[EA-18G]2-4` share a separate flight 2. Derive the
recipient's flight from their occupied unit on the server. Existing eligible
names such as `[EA-18G]2` can still appear in Global and have no flight assignment.
Transmit off should still share position and selected EW intent; TX and datalink
participation are separate states.

Remote selections are display data. They must never enter the recipient's
`manualTargets` or automatically become valid local control/waypoint targets.
Existing local eligibility checks continue to govern any local selection.
Sharing a wingman's target outside ownship's eligible-emitter set is an explicit
EW intelligence feature; validate its coalition/net policy on the server.

Use current assignment data and authoritative effect state rather than parsing
formatted report text as the primary new wire contract. In particular:

- Selected, TX off: planned task only.
- Assigned, TX on: channel assignment; effect may still be unknown or unsuccessful.
- JAMMED: confirmed group effect, attributed to `ts.jammer` when present.
- REACQ/WINDOW: site is in a reacquisition window. `releaseJam` clears ownership,
  so report this as target state, not proof that a particular wingman caused it.
- BURNTHROUGH: preserve the script's existing reported semantics; do not calculate
  a new client-side success model.

Some assignment structures can survive TX-off transitions. Gate active
associations on current TX and live state rather than exporting stored tables
without validation. For targets outside the normal UI discovery range, resolve
only selected/assigned identities and omit unavailable coordinates explicitly.

## Proposed HSD presentation

- Cyan wingman arrows with a heading stem and the Mission Editor **unit name**
  suffix above the symbol. A pilot in `[EA-18G]1-1` sees `1-2` above
  `[EA-18G]1-2`. Global view uses the same full suffix so `1-2` and `2-2`
  are distinguishable. Use the existing `[EA-18G]` slot prefix, trim
  whitespace from the suffix, and preserve its text (including leading zeros).
  Use the full unit name as a fallback for an empty suffix. Keep the track key
  separate from the displayed suffix so a label collision cannot merge tracks.
  Label heading vectors accurately; optionally offer ground-velocity vectors later.
- Thin dashed lines from wingmen to selected EW systems, including standby intent.
- A small `1-2` or `YOU + 1-2` badge on a common selected target, derived from
  matching group identities. For example, if you and Growler 2 select the same
  SA-10 group, show one site symbol, a `YOU + 1-2` badge and the wingman's dashed
  association line. This badge means shared selection, not confirmed jamming.
- Preserve current ownship JAMMED/REACQ/BURNTHROUGH indications. Remote effect
  overlays are optional beyond the first release and must preserve ownership.
- An HSD `DL` filter with **Global**, **Flight** and **Off**. Default to **Flight**.
  Flight shows other Growlers with the same parsed flight ID on your coalition.
  A slot without a valid flight ID shows no flight peers and can select Global.
  Global shows all eligible friendly Growlers in the current mission. Off hides
  the datalink layer. Apply the selected scope to aircraft, lines, shared-only
  targets and badges together. Filter server snapshots by scope before applying
  track and payload limits so Global traffic cannot crowd out flight members.
- An inspect action showing the aircraft ID, TX,
  selected systems and assignments. Inspection must not execute a local target toggle.
- Shared targets carry a source badge. Deduplicate using group identity, not
  system designation: two separate SA-10 groups remain separate targets.
- Clip association segments to the visible plot, including expansion. Avoid
  joining independently clamped endpoints, which can misrepresent the line.
- Reserve line and label capacity for ownship and existing effects before drawing
  datalink associations. Render focused wingmen first and expose declutter/omissions.

This reproduces the useful visual relationship in the reference: wingman vector
to targeted system, with all associations referring to EW targets.
The datalink adds no target commands, automatic deconfliction, target sharing
actions or remote aircraft controls. Pilots use the visual overlap information
to coordinate themselves. Local target selection continues to work as before.

## Transport, freshness and compatibility

Advertise `ewDatalink: true` and a schema version through STATUS. Older missions
remain usable and display datalink as unavailable. Add the request to both hook
and mission allow lists; derive recipient identity from authentication as today.

Start around one snapshot per second while HSD is visible. Serialize requests
through the existing worker and prioritize commands; do not create competing
mission requests on the same connection. Cache same-coalition data briefly on
the server to avoid rescanning all wingmen and emitters separately for every pilot.

Keep each JSON page within the existing mission payload limit, checking the
actual serialized size including escaped names. A single maximum-size page must
still fit the client's percent-encoded record limit. Bound peer, target and
association counts; return omissions explicitly. If paging is needed, paginate
one frozen generation and publish a complete generation atomically. Expire
incomplete assemblies; never mix target references across generations.

Use local monotonic receipt age for freshness and server simulation time for
sample ordering. Clear datalink state on disconnect, slot/coalition change,
mission restart and expiry. Start with the existing four-second freshness
convention, validated against actual polling/page latency. Remove associations
with their expired source; never leave a stale green success line on the HSD.

## Work packages and validation

1. Mission exporter and hook request: same-coalition live membership, structured
   selections, bounded snapshots and capability. Assignment/effect enrichment
   can follow separately if requested.
2. Worker and native relay: serialized requests, separate datalink freshness and
   slot binding, optional page assembly, backward compatibility.
3. Native HSD: wingman arrows, shared target markers, association lines, inspection,
   display toggle, clipping and widget-budget changes. Legacy Qt support is separate.
4. Update protocol/architecture/HSD docs and the mission adapter version. Install
   the updated hook, embedded mission adapter and client only as a later deployment.

Use existing Lua/Python tests to cover two friendly Growlers and one enemy,
dead/deslotted instances, shared targets outside the recipient's MAP set, same-site
selections with one confirmed owner, TX off, REACQ, unknown effects, long/non-ASCII
names, oversized snapshots, stale pages, reconnects and mission/slot changes.
Geometry checks should cover crossing lines, off-scale wingmen, expanded views,
deduplication and renderer capacity. A two-pilot DCS/VR acceptance run must confirm
both HSDs show the same sampled tasking and that remote inspection cannot control
the other aircraft. No tests or live multiplayer validation were run for this
documentation-only assessment.

### Single-PC DCS validation

Before starting, prompt the user to make the changes below in a test copy of
the current mission and confirm when the updated `.miz` is ready. Wait for that
confirmation before loading the mission or running the validation.

1. Save a test copy of `Server_test_GrowlerVR_Diagnostic.miz`. Run the dedicated
   server, local relay and one DCS client on the same PC. Join the test mission as
   `[EA-18G]1-1`.
2. In the test copy, place two friendly AI aircraft named `[EA-18G]1-2` and
   `[EA-18G]2-1` within HSD range and an enemy radar group, such as `DL TEST SA-10`, within the
   player's emitter coverage. Give the AI aircraft a simple route so its heading
   and position change visibly.
3. Add a mission-local test fixture that samples the AI units' positions and
   headings and injects their tracks and selected radar group into the **read-only
   datalink snapshot**. Keep the fixture in the test mission copy and pass it
   through the same snapshot encoding and client display path as live tracks.
   The normal exporter requires a human-occupied slot, so placing an AI aircraft
   alone is insufficient. The fixture must stay out of jammer state and the
   production slot eligibility checks.
4. Verify the HSD starts in Flight with `1-2` above the moving wingman and a
   dashed line to the test emitter. Select that group locally and verify a
   single target symbol gains `YOU + 1-2`. Switch to Global and confirm `2-1`
   and its selection appear. Switch back to Flight and confirm all flight 2
   markings clear. Select Off and verify local picks are still visible.
5. Remove the injected track and confirm the marker, line and badge clear on a
   fresh snapshot or on expiry if updates stop. The single-PC run exercises the
   mission-to-HSD data path and display. Use the two-pilot run separately to
   validate live peer eligibility and each pilot's independent selections.

**Suggested first release:** friendly Growler positions/headings, dashed lines
to their selected EW systems, shared-selection badges and explicit TX state,
using a dedicated bounded EW snapshot. All added information is display-only.
Add paging only when serialized-size tests show the chosen flight-size limit
requires it. Remote assignment/effect details are optional later additions.
