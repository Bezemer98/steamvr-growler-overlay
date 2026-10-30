# HSD jammer panel

**HSD** is the default native DCS page. Its 620 x 420 tactical plot is 47% larger
than the previous 620 x 286 map. The compact header stays visible on every tab:
transmit/stop, heat, offensive/defensive pod allocation, link/slot readiness and
two live jammer reports. More than two reports rotate through the header every
five seconds; hover either row for the full list. Reports come directly from the
script, including JAMMED, REACQ, BURNTHROUGH and diagnostic messages. A selected
or picked target is a request, not proof that it is being jammed.

## Pick and expand a transmitter

1. Press **AUTO TARGET** to request manual targeting. Wait for **MANUAL PICK**;
   mode and target highlights change only after the server confirms them.
2. Click a numbered emitter to pick or release its group. Its name, actual
   aircraft-relative range and grid bearing appear below the HSD. A pending
   command shows `*` and temporarily disables that target to avoid double toggles.
   Clicking while AUTO is active inspects the target without changing selection.
3. With the transmitter picked, press **EXPAND x4**. The expansion center is
   **that transmitter**, following its current position, rather than your aircraft
   or an anonymous cluster. The displayed outer-ring range becomes one quarter
   of the normal range: 50 NM becomes 12.5 NM.
4. Pick neighboring contacts directly in the expanded view. Overlapping symbols
   are separated into distinct hit boxes, with leader lines and small crosses at
   their true plot positions. Names carry the corresponding symbol number.
   The expansion stays anchored to the original transmitter while inspecting or
   picking its neighbors. If it disappears from the exported contacts, HSD returns
   to the aircraft-centered view.
5. **RETURN** restores the aircraft-centered view. **FIT** exits expansion and
   fits all picked contacts. **+ / -** changes range. Target selection does not
   automatically change the range or recenter the view.

Cyan is your aircraft, green is a confirmed manual pick, and the cyan outline
marks the inspected contact. An aircraft outside the expanded area is explicitly
reported as **OWN AIRCRAFT OUTSIDE EXPAND**; it is never drawn at the expansion
center. Distances and grid bearings below the plot always refer to your aircraft.
A symbol with `>` is off scale relative to the current view; its real range and
coordinates are retained. Picking an exported group still goes through the
server's existing eligibility checks and manual-target command.

**COORD: OFF / ON** shows the inspected transmitter's latitude/longitude below
the plot. If conversion is unavailable, it explicitly shows DCS local X/Z metres.
With coordinates off, the inspected emitter's current jammer report appears
there when provided by the script. The header's reports remain visible either
way. Terrain backgrounds remain deferred.

Grid north follows DCS local +X; east follows +Z. Grid bearings are not magnetic
or geodetic true bearings. Each group uses one representative emitter from the
existing scoring scan. This can differ from the nearest unit in the group, whose
range appears in the emitter list. Only the existing eligible-emitter set is
exported; there is no coalition-wide contact feed.

## Updating an existing tactical-map client

This HSD update is **client only** if your server already supplies tactical
positions. Close DCS and the relay, pull Git, rerun the VR-PC installer below,
and restart DCS and the relay. No server/mission reload or Python bridge change
is needed. The original jammer gameplay source and its adapter are unchanged.

DCS owns rendering, mouse input and window placement. This update reuses the
working Static-based renderer, its counterclockwise rotation correction, and the
existing target/transmit commands. It introduces no desktop input capture.

HSD symbol captions use single-line skins with zero padding and conservative
font-width allowances. This prevents DCS from wrapping a short caption's number
above its name and clipping both inside the label box. Name placement reserves
that full width before testing collisions with neighboring symbols and labels.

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

No Python TLS bridge update, firewall opening or mission-sandbox change is needed.

### VR PC

Close DCS and the relay. From the client checkout:

```powershell
git pull --ff-only
.\scripts\install-native-panel.ps1 -DcsProfile "$env:USERPROFILE\Saved Games\DCS.openbeta"
```

Restart DCS and launch the relay with the existing environment:

```powershell
.\.venv-client\Scripts\python.exe -m overlay.native_panel --config config/connection.lan.json
```

The installer copies the new `Growler_TacticalMap.lua` next to the theme and
dialog. Restart the relay after upgrading the server: an unsupported MAP probe
is disabled for that connection to avoid repeatedly probing an old server.

## Freshness and limits

Positions are requested about once every 1.1 seconds while HSD is visible; they
are not frame-rate telemetry. Each snapshot contains your own aircraft and up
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
visible while changing tabs. Switch AUTO/MANUAL, click a known target, and verify
one command is sent, `*` clears after confirmation and selection matches EMITTERS.
Check that a double click does not immediately toggle back. Check pause, cooldown,
slot changes, stale positions and disconnects.

Pick a transmitter, expand, and compare the plot center with its position. Verify
nearby targets have separate hit boxes and leader lines preserve their real
positions. Move the aircraft and, if possible, the transmitter: the expanded view
follows the transmitter while range/bearing still reference the aircraft. Check
RETURN, FIT, zoom, coordinate toggling and edge resizing, including minimum size.
Confirm DCS retains focus and cockpit switches do not operate under the panel.
Live DCS/VR rendering and hit-testing require this headset check; automated tests
and sample-data previews do not replace it.

These layout previews use sample mission data:

![Normal HSD](ui-preview-map.png)

![Transmitter-centered expansion](ui-preview-hsd-expanded.png)
