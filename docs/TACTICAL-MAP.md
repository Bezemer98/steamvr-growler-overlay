# Tactical moving map

The native **MAP** tab follows your aircraft and shows eligible emitter groups
on a range grid. Cyan is your aircraft and heading; selected jamming targets are
highlighted green. Select targets in EMITTERS, then open MAP to see their location.
The map automatically fits a changed selection. Your aircraft stays centered as
you move. **BG: CLEAN** toggles between the clean grid and DCS's native terrain
background beneath the same markers. The terrain uses the installed mission
terrain, with no online map service or API key. **LOCATION: OFF / ON** shows the
inspected transmitter's latitude/longitude below the map. If terrain coordinate
conversion is unavailable, it explicitly shows DCS local X/Z metres instead.
Coordinates describe the group's representative emitter, even when its marker is
off scale; they are not the clipped edge-marker position.

Terrain starts off. The background is a separate `GUIMapView`, not the shared
F10/mission-editor map instance. Its camera and scale follow the aircraft and
range rings. The panel checks center, scale and north/east orientation before
showing it. If initialization or alignment fails, it returns to the clean grid
and reports the reason in `dcs.log` under `GrowlerNativePanel`. Click **BG: CLEAN**
to retry. Changing missions releases this separate map instance. This optional
native terrain path still requires verification in the actual DCS/VR client.

Use **+ / -** to zoom, or **FIT SELECTED** to fit selected emitters again. The
half-range and full-range rings are labeled in nautical miles. A numbered marker
at the outer ring with `>` is beyond the selected range; it indicates bearing,
not the actual range. Click a marker to inspect its name, real range and grid
bearing below the map. Marker clicks never select/deselect or command the jammer.

Grid north follows DCS local +X; east follows +Z. Grid bearings are not advertised
as magnetic or geodetic true bearings. Each group uses one representative emitter
from the existing scoring scan. This can differ from the nearest unit in the
group, whose range appears in the emitter list. Only the existing eligible-emitter
set is exported; this does not add a coalition-wide contact feed.

## Installing the renderer/background fix

If tactical positions already arrive from your server, this fix is **client
only**. Close DCS and the relay, pull Git, rerun the VR-PC installer below, and
restart DCS and the relay. The installer also copies `Growler_MapRenderer.lua`
and its tiny `Growler_MapPixel.png` texture. Line drawing now uses standard
native Static widgets instead of the `OverlayWidget:addLine` call that produced
`Invalid arguments` on the VR client. DCS continues to own rendering and input.
No server or mission reload is needed for these two toggles or coordinates.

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

Positions are requested about once every 1.1 seconds while MAP is visible; they
are not frame-rate telemetry. Each snapshot contains your own aircraft and up
to 12 eligible groups, with selected groups first. The server keeps the JSON
under 3800 bytes and reports omitted contacts. Contacts without valid current
positions are omitted. Missing or stale snapshots remove the plotted positions;
there is no invented bearing or stale-track extrapolation. Changing aircraft or
losing the link clears the map. Existing controls and script calculations are
unchanged.

If MAP says to update the server, verify **both** its hook and mission adapter
were replaced and restarted/reloaded. If it reports a renderer error, paste that
message: native map drawing is isolated so the other pages stay usable.

## Acceptance

On the VR PC, select a known emitter and open MAP. Compare its location/bearing
with the mission setup. Fly toward and past it: range and position should update
while the aircraft remains centered. Check heading, zoom, fit, off-scale markers,
marker inspection, coordinate toggling, clean/terrain toggling, edge resizing,
slot changes and disconnects. Compare terrain alignment at multiple zoom levels
and panel sizes, including near the map boundary. Open/close F10 as well to
confirm its camera remains independent. Verify marker
inspection sends no jammer command. Live DCS/VR rendering still needs this
check; automated geometry, transport and UI tests do not replace it.

Preview below uses illustrative data, not live mission contacts.

![Tactical map layout preview](ui-preview-map.png)
