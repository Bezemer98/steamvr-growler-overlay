# HSD moving-map feasibility

Assessment: 1 November 2026. Source inspection only; no implementation or live
DCS/VR validation was performed. The attached Hornet example is a visual
reference for a chart beneath tactical symbols.

## Current implementation

The default panel is a native DCS GUI window, not the retained legacy Qt/OpenVR
overlay. Implementing only `overlay/ui.py` would not update the default HSD.

- `dcs/Growler_NativePanel.lua:597` creates the plot background before the line,
  label and clickable target widgets. This is the natural insertion point.
- `dcs/Growler_TacticalMap.lua:62` creates a scene with the current center and
  range. It already follows ownship or the selected Expand transmitter.
- The plot is 620 by 528 logical pixels. The outer ring has radius 246 pixels;
  its selected range is a **radius**, not the full displayed map width.
- At 50 NM, the current transform is about 376.4 meters per logical pixel.
  The rectangular background therefore spans about 126 by 107 NM. Matching a
  provider's zoom to a nominal 50 NM full width would misalign the map.
- Grid north is up: DCS X is north and Z is east. The existing symbols do not
  rotate with aircraft heading.
- `dcs/Growler_MapRenderer.lua` uses native Static picture widgets for lines.
  It already demonstrates local PNG loading, image rectangles, sizing and
  rotation. Arbitrary chart cropping, clipping and texture-cache behavior still
  need verification.
- The mission MAP response supplies ownship position/heading and up to 12
  eligible emitter groups, bounded to 3800 bytes. The relay schedules requests
  about 1.1 seconds apart; actual response intervals can be longer.
- Coordinate conversion through client `terrain.convertMetersToLatLon` is
  already used for emitter readouts. Terrain identity is not in the MAP payload.

The geometry and position feed are enough for an initial moving background.
Map imagery does not need to travel through the server MAP response.

## Options

| Approach | Result | Relative effort | Main uncertainty |
| --- | --- | --- | --- |
| DCS `GUIMapView` | Native terrain map, potentially altitude/satellite modes | Medium if usable in flight; first requires a feasibility spike | Runtime terrain lifecycle, independent map instances and VR behavior |
| Offline georeferenced charts/tiles | Closest control over the chart appearance in the example | Low–medium for a regional demo; medium–high for a robust multi-terrain feature | Preparing imagery, projection, image cropping and texture memory |
| Online raster tiles with a local cache | Broad coverage with provider-dependent topo/satellite styling | Medium–high | Network/cache handling, provider terms and geographic alignment |
| Custom vector terrain layer | Clean coastlines, roads, rivers and airfields | High | Geographic data processing and a renderer beyond the present widget budget |
| External browser/Qt map | Rich web-map ecosystem | High for integration into this native HSD | Separate rendering/input path; does not directly supply a native GUI background |

These are engineering estimates, not measured implementation times.

### DCS-native map: best first experiment

The local DCS World Server installation contains
`dxgui/bind/GUIMapView.lua`. Its wrapper exposes `setCamera`, `setScale`,
`setMapBounds`, `loadClassifier`, `showLayer`, `setMapMode`, and
`removeMouseCallbacks`. Modes include `map`, `altitude`, `satellite`, and `scene`.
`Scripts/UI/InstantActionGenerator/InstantActionEditor.lua:562` demonstrates
creation, classifier loading and terrain-graphics initialization.

This is stronger evidence than assuming that a terrain query API can draw a map.
It is not proof that a second map works safely during a multiplayer flight.
The installed evidence is from the server installation; the VR client's bindings
must be checked too. The F10/editor map's appearance also need not match the
Hornet's cockpit chart.

Prefer investigating `GUIMapView` over borrowing `NewMapView`: the latter wrapper
retains a module-level shared widget. `GUIMapView` requests a new widget per
instance, but the underlying engine may still share terrain resources.
Do not copy the editor's global terrain-selection/reset sequence into a flight.

The spike should test a background-only instance, existing loaded terrain,
center/range alignment, target clicks, scaling, F10 switching, hide/show,
mission reload and VR performance. Failure should leave the plain HSD usable.

### Offline charts: best appearance control

Prepare a map pack with image tiles, terrain identity, projection and geographic
or DCS-grid bounds. Reproject charts into the terrain's DCS local grid, or warp
them during preparation, so they use the same transform as the symbols. A simple
latitude/longitude rectangle stretch is not a reliable general solution.

Use a small pool of image widgets behind the existing symbols, with clipped
tiles and discrete resolution levels. Avoid one enormous theater texture and
avoid regenerating/reloading a PNG every display frame. A single regional chart
is a useful proof of concept, not a complete multi-terrain solution.

### Online maps

Keep fetching, caching and image preparation in the client companion process;
avoid network/image work in DCS frame callbacks. This needs a small additional
local map-provider interface and terrain/projection metadata. Standard web tiles
use a different projection from the HSD's local grid and need reprojection or a
carefully verified transform.

Use a provider permitting the intended cache/offline behavior. The public OSM
standard tile service prohibits bulk/offline prefetch:
https://operations.osmfoundation.org/policies/tiles/ .

## Recommended scope

First validate the native `GUIMapView` route on the VR client. If it renders an
independent in-flight background reliably, it could avoid separate map packs and
tile services. If it fails, implement an offline chart pack for one terrain first.

For either route, begin with grid-north-up, existing ownship/Expand centering,
existing zoom/FIT, and MAP OFF/ON plus background brightness. Keep map details
subdued so jam-state colors and clickable symbols remain legible. Keep the same
center and scale for background and symbols, including the expanded view.

A map will move with the existing feed, but it will step at roughly one-second
intervals. Smooth movement is a separate enhancement: prefer a client-local,
identity-checked ownship source if permitted, or bounded interpolation with
explicit freshness handling. Do not independently smooth the background while
leaving tactical symbols on a different transform. Preserve pause, slot-change
and stale-data behavior. Existing heading data is not a velocity vector.

Heading-up is a later feature: it requires rotating map geometry, symbols,
heading vectors, off-scale handling and hit-test positions together, while
keeping text readable. It is more than rotating a background image.

The initial grid-north-up version can likely remain client-only using the current
MAP feed and client terrain metadata. Server/protocol changes become necessary
only if those data sources prove insufficient or higher-rate server telemetry
is chosen. No jamming-model change is required.

No source code, installed DCS files, or existing user changes were modified by
this assessment.

## VAICOM Community comparison

Inspected public `master` tree at commit
`af6fac550ce7f444b6b1d5f3231749d8558d3387` on 1 November 2026.

VAICOM's current EFB moving map is a browser implementation hosted by its C#
OpenKneeboard bridge, not a DCS GUIMapView implementation. The bridge serves
the UI over local HTTP, with optional LAN access; the frontend polls state.

`VAICOM/Extensions/Kneeboard/OKB/js/okb-03-flightplan.js` loads MapLibre GL JS
4.7.1 from a CDN. Around lines 3278–3440 it creates a MapLibre map using
OpenFreeMap Liberty/Dark styles, or an authenticated Navigraph raster-tile
endpoint. Its overlay renderer projects geographic features into the map view.
The follow camera supports north-up, a mode labeled Track-Up, centered/lower-third
anchoring, smoothing and limited prediction. The labeled Track-Up mode takes
ownship heading in the inspected code; do not assume it is ground track.

`VAICOM/Helpers/MapCoordinateConverter.cs` and `MapProjectionCatalog.cs`
convert theater-specific DCS grid coordinates through inverse Transverse Mercator.
This reinforces the need for proper projection handling rather than treating DCS
grid coordinates as latitude/longitude.

For this project, an independently implemented MapLibre/OpenFreeMap page would
make a separate browser/OpenKneeboard map moderately straightforward. Putting
that map beneath the native HSD widgets remains a larger integration task:
our current native implementation has no embedded web renderer or shared browser
texture bridge. Offscreen rendering to images would need texture-update and
latency tests, while also keeping the map and native-symbol transforms aligned.
Moving the entire HSD to a web view would also require rebuilding its controls
and input routing. VAICOM therefore validates the browser option but does not
remove the main obstacle to using it inside the current native panel.

Reuse has an explicit repository limitation: the root MIT license excludes
OKB Out, and `VAICOM/Extensions/Kneeboard/OKB/OKB-OUT-PROPRIETARY-LICENSE.md`
states that code in that folder may not be copied, modified or adapted without
written permission. Treat it as an architectural reference, not a component
available for unrestricted reuse. MapLibre and OpenFreeMap can be evaluated
independently under their own licenses and service terms.

Sources:
- https://github.com/Penecruz/VAICOM-Community/blob/af6fac550ce7f444b6b1d5f3231749d8558d3387/VAICOM/Extensions/Kneeboard/OKB/js/okb-03-flightplan.js
- https://github.com/Penecruz/VAICOM-Community/blob/af6fac550ce7f444b6b1d5f3231749d8558d3387/VAICOM/Extensions/Kneeboard/OpenKneeboardBridge.cs
- https://github.com/Penecruz/VAICOM-Community/blob/af6fac550ce7f444b6b1d5f3231749d8558d3387/LICENCE.md
- https://github.com/Penecruz/VAICOM-Community/blob/af6fac550ce7f444b6b1d5f3231749d8558d3387/VAICOM/Extensions/Kneeboard/OKB/OKB-OUT-PROPRIETARY-LICENSE.md
- https://maplibre.org/maplibre-gl-js/docs/
- https://openfreemap.org/
