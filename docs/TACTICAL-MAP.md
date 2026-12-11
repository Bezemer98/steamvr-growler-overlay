# HSD jammer panel

On the `new-jamming` branch, adapter 1.20 uses [per-pod channel cards](NEW-JAMMING.md#pod-controls)
on OPERATE and hides the three legacy global header reports. HSD/EMITTERS picks
remain compatible, including deselection of an explicitly assigned channel.
The fixed-card description below records the earlier layout.

**HSD** is the default native DCS page. Its 620 x 528 tactical plot is 26% taller
than the previous 620 x 420 plot, using the space recovered from the footer. The compact header stays visible on every tab:
transmit/stop, heat, offensive/defensive pod allocation, link/slot readiness and
three fixed target cards, numbered left to right. Each occupies one third of
the header and shows a target name, current effect, aircraft-relative grid bearing and range. They do not rotate.
Only three targets are displayed; this does not change the script's channel
capacity. Picked targets remain named in the cards during TX-off standby.
Reports come directly from the script, including JAMMED, REACQ and BURNTHROUGH.
A picked target is a request, not proof that it is being jammed.

On the radar jamming branch, each plotted target/pick is an individual radar
unit, including separate radars in one battery. Each offensive channel serves
one radar. Adapter 1.8 uses emitter labels such as Big Bird or Clam Shell;
multiple radars with the same label still have separate unit identities and picks.
JAMMED requires an off emission readback; JAM PENDING and CTRL FAILED remain
neutral. See [radar jamming](RADAR-JAMMING.md) for updated semantics and previews.

## Passive local tracks

The `Tracks` branch introduces adapter 1.9. Its HSD uses local bearing-based
position estimates. A `?` indicates a bearing-only contact with unknown range.
Moving across the emitter's line of sight builds a baseline. With sufficient
geometry the contact gains an estimated centre (`+`) and a thin amber simulated
95% uncertainty ellipse, styled after the supplied ESM reference images.
Hover for track ID, quality, observation age, estimated range and ellipse size.
The bottom readout shows full major/minor diameters in kilometres. Expand
centres on the estimate. Bearing-only contacts keep the aircraft view.

The receiver runs with TX off and the panel closed. Adapter 1.10 samples every
two mission seconds. Adapter 1.11 synthetic bearing noise improves from 0.20 to 0.025 degrees
as usable signal analysis accumulates, with a 12-second integration timescale.
Persistent receiver and path bias are each 0.005 degrees. The estimator uses
the corresponding 0.25-to-0.035-degree measurement sigma, a 0.010-degree bias
uncertainty floor and a 25 m position floor. These are gameplay calibration values.
Discovery uses the current hostile-emitter scan, LOS and 100 NM ceiling.
The current radar identity/type mapping supplies association and labels.
RF signature ambiguity and progressive emitter classification are future work.

The stationary estimator receives only sensor positions, measured bearings,
measurement times and angular errors. It requires a 250 m baseline and at least
0.5 degrees of useful crossing angle, rejects backward/far intersections, uses
bounded pair consensus and weighted angular fitting, and includes correlation,
residual and bias uncertainty. Repeated stationary samples refresh hearing
without adding independent looks. Each aircraft retains at most 32 tracks,
each with 24 independent looks over a 180-second window. Looks need at least
two seconds and 250 m of receiver movement between them. History thinning keeps
the oldest/newest rays and removes crowded interior looks to preserve useful
long baselines. Covariance caps the effective sample count at twelve.

Quality requires accumulated usable observations and sufficient accuracy.
Local Q1/Q2/Q3/Q4 reference milestones are 6/20/90/150 seconds after the first
observation. Cooperative reference milestones are 4/8/24/75 seconds, with Q5
at 150 seconds when accuracy permits. First detection uses the two-second
service. These lie within the user's supplied HTS timing ranges. Poor geometry,
interrupted emissions or insufficient accuracy delay promotion. Semi-major
radii of at most 10 km/3 km/500 m allow Q2/Q3/Q4. Q3 additionally needs three
looks. Q4 needs six looks and 5-degree accepted geometry. Q5 needs a radius
below 100 m, twelve looks and fresh evidence. A single receiver additionally
needs fifteen minutes of usable observations and at least 60-degree geometry,
making Q5 exceptional. These levels drive track information.

### ESM flight guide

Use **GUIDE OFF / GUIDE ON** beside MAP SET on HSD. It starts off and retains
the preference within the DCS session. A purple dashed arrow suggests a 10 NM
lateral baseline for the focused fresh track. Hover the toggle for the suggested
grid heading. The guide uses the estimated line of sight, or the measured
bearing before a fix exists, and favours the perpendicular direction requiring
the smaller heading change. A small direction deadband reduces left/right
flipping near a head-on course.

This maximizes instantaneous bearing change for single-aircraft AoA geometry.
It is a geometric advisory. Terrain, threats, airspace and cooperative formation
planning are outside its calculation. It follows map rotation and clipping,
and hides when track data is stale/unavailable or ownship is outside an expanded
view. The toggle is a local display preference. [Generated guide previews](../screenshots/esm-guide/README.md)
cover selection, heading-up, expansion, bearing-only, stale, dense and resized views.

Same-coalition live Growlers in the same parsed flight exchange original
observations server-side. FLIGHT participation is active independently of HSD
friendly-layer visibility. Starting with adapter 1.13, ESM-tab sharing can be
disabled. AoA sharing remains automatic with FLIGHT enabled; TDOA requires a
manually selected target and one of the partner's two shared TDOA slots. See [ESM settings](ESM-SETTINGS.md). A track uses one qualified peer per service tick,
requiring both aircraft to observe the same emitting radar, 15–60 NM receiver
separation and 30–120-degree crossing geometry. The estimator receives noisy
AoA and optional synthetic horizontal range differences for TDOA refinement.
Timing noise is equivalent to 50 m range-difference sigma plus 10 m of
persistent pair bias. Hover a track for LOCAL/FUSED, fresh contributor count
and accepted TDOA use. [Timed Qt previews](../screenshots/track-speed/README.md)
and [calibration evidence](evidence/track-speed-2026-12-04.md) document progression.

Silence preserves the last estimate, ages the measurement and grows uncertainty.
State becomes STALE after 15 seconds and DORMANT after 180 seconds. Tracks
expire after 600 seconds. Loss of signal gives no destruction confirmation.
Uncertainty also grows when hearing continues without a new baseline. Ships
use higher process uncertainty. Sustained inconsistent bearings discard the
stationary fix and rebuild. This is a conservative fallback for movement.
Pilot, slot and coalition changes reset the receiver. Replacement radars receive
new tracks. Original observations supply cooperative geolocation evidence.
Datalink selection lines terminate at estimates and add no observations.

Jamming probabilities and action eligibility continue to use the existing
backend. EMITTERS coordinate pages, F10 markers and SEND TO JET continue to use
their existing position source and transfer rules. The following older UI
description applies to those controls and legacy MAP schema 1 where it refers
to exact positions. The new HSD uses 48 segments per range ring and up to six
24-segment ellipses within the existing 320-line/32-label pool. Focused and
picked tracks have display priority. Hover DECLUTTER for omitted ellipse counts.

[Generated Qt previews](../screenshots/tracks/README.md) cover normal, expanded,
heading-up, stale, dense, resized, bearing-only, empty and disconnected views.
Update the server embedded mission and the client relay/panel together using
the existing installers during a coordinated test window.
[Server startup](evidence/tracks-server-2026-12-04.md) confirms the generated
test mission loads adapter 1.9 and passes its API check. Live client track,
multiplayer and headset validation remains pending.

### Track-test mission

Generate a separate mission using an existing Marianas Growler test archive.

```powershell
python scripts/build-tracks-mission.py "C:\path\Marianas Growler HSD Test.miz" "build\Tracks\Marianas Growler Tracks.miz"
```

The builder embeds the current integrated mission script, keeps the template's
radars, client aircraft, payloads and resources, and sets a northbound 35 km
route leg for each Growler-named client. Fly that leg at the starting altitude
with TX off to build a crossing baseline. The briefing lists the actual slot
types. The Server PC template currently provides EA-18G slot 1-1 and stock
Su-25T test slot 1-2. Install the generated test copy with the server installer
using explicit profile and mission arguments.

## Pick and expand a transmitter

1. The overlay requests manual targeting for your occupied aircraft and waits
   for **MANUAL PICK** confirmation. Automatic target selection is not offered.
   **PICK MANUALLY** on EMITTERS can request it again if needed; this control never selects
   AUTO. Transmit/start stays disabled until manual mode is confirmed.
2. Click a numbered emitter to pick or release that radar. Its name, actual
   aircraft-relative range and grid bearing appear below the HSD. A pending
   command shows `*` and temporarily disables that target to avoid double toggles.
   Clicking while manual setup is pending inspects the target without picking it.
3. Press **EXPAND x4**, then click the entity you want to expand around. Expand
   has its own selection mode, also available while manual setup is pending. The entity does not
   need to be picked for jamming. This click leaves all manual jammer picks
   unchanged. Before choosing an entity, **CANCEL EXPAND** exits the mode.
   The displayed outer-ring range becomes one quarter of the normal range:
   50 NM becomes 12.5 NM, centered on the chosen entity's current position.
4. While Expand is active, clicking another entity moves the expansion center
   without picking or releasing jammer targets. Overlapping symbols
   are separated into distinct hit boxes, with leader lines and small crosses at
   their true plot positions. Names carry the corresponding symbol number.
   If the expanded entity disappears from the exported contacts, HSD returns
   to the aircraft-centered view and waits for another Expand selection.
5. **RETURN** exits Expand mode and restores the aircraft-centered view and
   normal manual target picking. **FIT** also exits expansion and
   fits all picked contacts. **+ / -** changes range. Target selection does not
   automatically change the range or recenter the view.

Cyan is your aircraft and heading vector. HSD target symbols and captions use
**green for reported JAMMED**, **red for reported BURNTHROUGH**, and **amber for
REACQ**, the script's ECCM window. Three amber loading dashes animate while REACQ
is reported; they are indeterminate, not a jam probability or progress estimate.
Without a current report, the symbol stays neutral. Transmission off or missing
pilot state clears these effect colors. A `P` next to a name and a cyan outline
indicate a confirmed manual pick; the inspected symbol has a white outline.
Ownship-to-target lines mirror each current reported effect: solid green for
JAMMED, solid red for BURNTHROUGH, and three animated amber segments for
ECCM/REACQ. Lines end at true plot positions, including the clipped position of
off-scale targets, rather than displaced click boxes. A manual pick alone does
not create an effect line. Effect lines clear with their reports or TX OFF;
the cyan inspection line remains for a focused target with no current effect.
When ownship is outside an expanded view, effect lines are omitted.
Ownship has a thicker arrow/heading line drawn above the grid and target lines,
with a separate single-line YOU label. The vector shows heading, not velocity. An aircraft outside the expanded area is explicitly
reported as **OWN AIRCRAFT OUTSIDE EXPAND**; it is never drawn at the expansion
center. Distances and grid bearings below the plot always refer to your aircraft.
A symbol with `>` is off scale relative to the current view; its real range and
coordinates are retained. Picking an exported group still goes through the
server's existing eligibility checks and manual-target command.

The HSD has no coordinate toggle or bottom target readout. Hover a symbol for
its name, aircraft-relative range, bearing and effect. The plot fills the freed
space; rings use 96 line segments each instead of 48. This improves geometry
smoothness, while DCS still controls final VR GUI texture sampling. Resize the
panel to allocate more native GUI pixels; no independent per-HSD supersampling
control is exposed by this implementation.

Grid north follows DCS local +X; east follows +Z. Grid bearings are not magnetic
or geodetic true bearings. Each radar uses its own unit position, bearing and
range. Only the eligible enemy radar set is
exported; there is no coalition-wide contact feed.

## Moving-map prototype

The HSD button previously used for MANUAL PICK now switches **BLACK / MAP VIEW**.
MAP VIEW is the default. It starts in **ELEV** and creates an independent native DCS `GUIMapView`
behind the tactical symbols. It follows ownship or the Expand transmitter,
shares the existing zoom/FIT scale, and stays grid-north-up. The existing roughly
1.1-second position feed determines movement; this prototype adds no prediction.

With MAP VIEW selected, bezel-style controls appear along the plot edges:

- Left: **BRT + / BRT -**, 0â€“100% background brightness in 10% steps.
- Right: **CON + / CON -**, 0â€“100% native background contrast in 10% steps.
- Bottom left: **CHART / ELEV / SAT**, cycling DCS's map modes.
- Bottom right: **RESET**, restoring BRT 70, CON 100 and ELEV.

Display adjustments affect only the background, leaving tactical-symbol colors
and brightness intact. Brightness dims toward black; contrast reduction blends
toward mid-grey. This is not a contrast boost or gamma adjustment. Settings last
for the DCS session; switching to BLACK and back keeps them.

If native initialization or projection calibration fails, HSD returns to BLACK,
shows a diagnostic and keeps tactical picking usable. Clicking BLACK retries
MAP VIEW. Details are logged under `GrowlerMapBackground` in `dcs.log`.
The map is hidden outside HSD, when the panel is hidden, during waypoint
transfers, and when positions are unavailable. Mission changes release its
native instance. The feature does not select or reload global terrain.

This is an experimental client-only implementation. Update the VR PC with
`scripts/install-native-panel.ps1` while DCS is closed, then restart DCS and the
relay. No server update is needed if the current tactical-position feed already
works. The installer and VR client package include `Growler_MapBackground.lua`.

Automated checks use a simulated native map projection. A VR-PC flight must
still verify actual terrain drawing, alignment against known airfields/coasts,
mouse picking, BRT/CON overlays, all three styles, panel resizing, F10 switching,
pause/resume and mission reload. These checks cannot establish engine/VR support
without running the DCS client.

## Operate and Emitters

Band selection (BOTH / S-BAND / X-BAND) is in **OPERATE**; target-mode selection
is only in EMITTERS and HSD. **1:1** and **HIDE** are small top-bar buttons.

**EMITTERS populates with TX OFF.** The discovery path is independent of the
transmit switch, jammer power, pod loadout and effective jamming range. It scans
live, active enemy radar emitters with LOS, up to the 100 NM UI ceiling. Contacts
can be inspected, selected and exported before they enter jamming range. Actual
jamming still uses the original range/probability calculations. The former
roughly 55â€“60 NM contact-list cutoff inherited from jammer scoring is removed.

The **FILTER: type** button cycles **ALL / EWR / SAM / SHORAD / SEA / OTHER**.
The range button cycles **100 / 80 / 60 / 40 / 20 NM**, starting at 100.
The selected range is applied before coordinate-page slicing so row coordinates
remain aligned with the filtered list. It filters EMITTERS; HSD and F10 retain
the overall 100 NM export ceiling. Live-unit, active-emitter and LOS checks still
apply. The shared scan's existing emitter-type and performance limits remain.
Classification uses the whole group's DCS attributes and known unit families,
never its mission-editor group name. Ships take SEA priority. Medium/long-range
battery roles take SAM priority over SHORAD and EWR, so a battery's search radar
stays with that battery. Short-range SAMs/radar AA take SHORAD priority over EWR.
Standalone EWR-tagged radar groups are EWR; unknown/modded cases remain OTHER.
Changing a filter hides rows without changing any manual target picks.

Each row shows an aircraft-relative grid bearing, degrees-and-decimal-minutes coordinates followed by representative
emitter height in **FT MSL**. A missing height is explicitly shown as ALT --.
Coordinate requests use the same filter and page as the visible eight rows, so
later pages are not limited to the HSD's 12-contact export. Unavailable or stale
positions are withheld. Ground-coordinate fallback remains explicitly labeled
if the client terrain conversion is unavailable.

Emitters has exactly one visibility option: **SHOW ON F10: ON / OFF**. It controls
current eligible-transmitter markers for the pilot's DCS group. It does not enable
the old RWR message feed. Markers update as emitters move and are removed when
contacts disappear, visibility is disabled, the aircraft is lost, or its pilot
changes. No sticky mode, marker cleanup button or RWR controls are exposed.

## Server support for filters, height and F10 visibility

Update **both** the VR PC and the server hook/embedded mission adapter using the
steps below. The F10 switch, filtered coordinate pages, category metadata, height and 100 NM
export cap need this release's server adapter and hook. Until then the F10 switch is disabled with an update
hint; the existing HSD and jammer controls remain usable. Restart the client
relay after updating the server. The firewall and mission
sandbox do not need changes. The supplied gameplay source remains an unchanged
byte prefix; server additions are confined to the appended UI adapter.

DCS owns rendering and mouse input. Native symbol labels use single-line skins,
zero padding and conservative width allowances to avoid clipping in VR.

## Initial tactical-map installation (server and client)

Normal controls still work with the previous server version. The map needs the
new read-only `MAP` request and position adapter. Updating only the VR PC cannot
provide those positions.

### Server

1. Pull the update into the server checkout.
2. With DCS Server closed, back up its installed `Growler_AEA_Hook.lua`, then
   copy the updated `dcs/Growler_AEA_Hook.lua` into that server's existing
   `Scripts/Hooks` folder. In the current setup this is
   `%USERPROFILE%/Saved Games/DCS.release_server/Scripts/Hooks`.
3. Update the mission's DO SCRIPT FILE content to the new
   `dcs/Growler_AEA_Script.lua`. The original gameplay file remains its unchanged
   byte prefix; map code is in the appended UI adapter. If the script is embedded
   in a `.miz`, replace the embedded file in Mission Editor and save the mission.
   Pulling Git or replacing an external file does not update an already embedded
   or already running mission script.
4. Restart DCS Server and load the updated mission. Pair again through chat if
   the server restart cleared its pairing state.

No additional firewall opening or mission-sandbox change is needed.

### VR PC

Close DCS and the relay. From the client checkout:

```powershell
git pull --ff-only
.\scripts\install-native-panel.ps1 -DcsProfile "$env:USERPROFILE\Saved Games\DCS.openbeta"
```

Restart DCS and launch the relay with the existing environment:

```powershell
.\.venv-client\Scripts\python.exe -m overlay.native_panel --config config/connection.session.json
```

The installer copies the new `Growler_TacticalMap.lua` next to the theme and
dialog. Restart the relay after upgrading the server: an unsupported MAP probe
is disabled for that connection to avoid repeatedly probing an old server.

## Freshness and limits

Positions are requested about once every 1.1 seconds while the panel is visible, including for standby header bearings; they
are not frame-rate telemetry. The HSD snapshot contains your own aircraft and up
to 12 eligible groups, with selected groups first. The server keeps the JSON
under 3800 bytes and reports omitted contacts. Contacts without valid current
positions are omitted. Missing or stale snapshots remove the plotted positions;
there is no invented bearing or stale-track extrapolation. Changing aircraft or
losing the link clears the map. Existing controls and script calculations are
unchanged.

If HSD says to update the server, verify **both** its hook and mission adapter
were replaced and restarted/reloaded. If it reports a renderer error, paste that
message: native map drawing is isolated so the other pages stay usable.

## Acceptance

On the VR PC, show HSD with Ctrl+Shift+J. Confirm the header and jam feed remain
visible while changing tabs. Confirm manual mode, click a known target, and verify
one command is sent, `*` clears after confirmation and selection matches EMITTERS.
Check that a double click does not immediately toggle back. Check pause, cooldown,
slot changes, stale positions and disconnects.

Press Expand, choose an entity, and compare the plot center with its position.
Verify manual jammer picks stay unchanged when expanding or changing the center.
Verify red/green/ECCM symbol states match the live script reports. Verify
nearby targets have separate hit boxes and leader lines preserve their real
positions. Move the aircraft and, if possible, the transmitter: the expanded view
follows the transmitter while range/bearing still reference the aircraft. Check
RETURN, FIT, zoom, filters, height and edge resizing, including minimum size.
Confirm DCS retains focus and cockpit switches do not operate under the panel.
Live DCS/VR rendering and hit-testing require this headset check; automated tests
and sample-data previews do not replace it.

These layout previews use sample mission data:

![Normal HSD](ui-preview-map.png)

![Transmitter-centered expansion](ui-preview-hsd-expanded.png)

Status labels and tooltips omit countdown seconds; the internal effect timers and ECCM animation are unchanged. A missing or coincident-point bearing is shown as --- rather than invented. This bearing/label update is client only.


## EW datalink

The DL button cycles **Flight**, **Global** and **Off**. Flight is the default
and uses the flight number from Mission Editor names such as [EA-18G]1-2.
Global shows eligible friendly Growlers in the same mission. Use Global for
older slots without a flight/member suffix.

Cyan aircraft symbols show a friendly Growler's heading and slot suffix.
Dashed cyan lines show its manual EW selections, including while it is in
standby. A cyan diamond marks a target outside your local contacts. Source
badges list the wingmen who selected that group and include YOU when your
own selection matches. Use DL INFO to cycle peers and hover it to inspect
the full slot name, TX state and plotted selections. The plotted count and
omission count reflect server limits and display decluttering.

Datalink targets are display-only. Existing jammer effects continue to reflect
ownship reports. Cross-machine testing requires the updated server hook,
mission adapter v1.3 embedded in the .miz, and the updated native client and
relay. The EW datalink proposal describes the single-PC and two-pilot checks.

### TDOA awareness (adapter 1.15)

HSD emitter labels show TD for active accepted timing and TD? for a selected
TDOA job waiting for usable timing. The second footer row shows fusion state,
contributors, assigned slot, waiting reason and Shared by <callsign> for a
partner job. The TDOA n/2 footer counter includes borrowed slots and is hidden
while MAP SET uses that row. Friendly DL display visibility does not disable
these cues. [Generated previews](../screenshots/tdoa-awareness/ESM-README.md)
cover active, geometry-limited, shared, small and category-selector states.

### Cooperative guide (adapter 1.16)

GUIDE remains optional and shared with ESM STATUS. For a fresh estimated track,
the mission selects a current same-flight partner, preferring accepted TDOA
participation and useful observations. Separation below 15 NM, above 60 NM or
crossing outside 30–120 degrees produces INCREASE SEPARATION, REDUCE SEPARATION
or IMPROVE CROSSING ANGLE. Other states include GEOMETRY GOOD, PARTNER NOT
OBSERVING, TRACK NOT BUILDING and LOCAL BASELINE. Partner loss removes cooperative
steering. The footer advice remains independent of friendly DL display layers.

With an estimated location, 16 candidate headings are evaluated over a 2 NM
ownship projection, holding the partner at its measured position. The chosen
heading favours useful separation/crossing with a small turn penalty. Status
changes persist for four seconds; heading updates are at least six seconds
apart. The existing drawn line remains 10 NM long. Bearing-only tracks retain
the lateral-baseline guide. The guide does not predict partner manoeuvres,
route around terrain/threats or guarantee a Q level. Q5 thresholds are unchanged.

[Generated Qt previews](../screenshots/esm-workflow/ESM-README.md) include the
guide, event history, fix notice and completion controls. Live VR checks remain
separate from these previews.
