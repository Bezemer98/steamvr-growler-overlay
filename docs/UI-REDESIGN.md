# Native panel UI refresh

The native panel now follows the pilot's workflow instead of copying F10's menu
structure. The DCS mouse, shortcut, edge resizing, relay and jammer actions are
preserved. All existing named actions and values remain accessible.

- **OPERATE:** emission readiness, transmission/stop, power, offensive/defensive
  pod strategy and band selection.
- **EMITTERS:** a guided manual-selection flow, named emitter rows with range,
  a cycling FILTER button, 100–20 NM range in 20 NM steps, explicit selected
  state, coordinates and height in FT MSL, selection count, page count, clear
  selection, SEND TO JET below it and a single SHOW ON F10 toggle. Jet selection
  is separate from jammer picks; see [waypoint transfers](FA18-SEND-TO-JET.md).
- **CONFIGURE:** loadout and coverage directions.
- **DISPLAY:** status display, message detail and reset.
- **HSD:** the default, larger tactical grid, direct manual target picks,
  transmitter-centered EXPAND x4 / RETURN, separate crowded hit boxes with leader
  lines, zoom/fit, and status tooltips. Terrain backgrounds are deferred. See [server/client map setup](TACTICAL-MAP.md).

The persistent header shows slot/link readiness, emission state, heat and pod
allocation. Three fixed target cards span its full width, showing name, effect,
aircraft-relative bearing and range without rotation. The top bar contains compact 1:1 reset and HIDE
buttons; footer buttons are removed. Target-mode selection lives in EMITTERS/HSD.
HSD uses a taller plot with no bottom readout or coordinate toggle. Rings use 96
segments for smoother curves. Native widget pixel density still follows DCS GUI
rendering and the chosen panel size.

The palette uses a dark surface, high-contrast text, green active controls, and
a direct stop action and red reset confirmation. Labels replace abbreviations where space permits.
Reset jammer settings uses an inline second-click confirmation that expires
after five seconds or when the panel is hidden. Reset size remains immediate
and does not issue a gameplay command.

These are **layout previews with sample data**, rendered from the actual Lua
widget bounds and theme. DCS font rendering and hover behavior may differ.

![HSD layout preview](ui-preview-map.png)

![Transmitter-centered expansion](ui-preview-hsd-expanded.png)

![Operate layout preview](ui-preview-operate.png)

![Emitter selection layout preview](ui-preview-emitters.png)

`python docs/render_native_ui.py` regenerates the previews with PySide6 and lupa
available. It checks all five pages, minimum size and offline layout for bounds
and widget overlap. Other QA images go under `build/native-ui-preview`.
Map drawing layers intentionally overlap the map canvas and markers.

Update with [the native-panel installer](NATIVE-DCS-PANEL.md). It now copies
`Growler_NativeTheme.lua` alongside the dialog. Restart DCS after installing.
Verify text readability, selected styles and clicking after resizing on the
actual headset; the previews do not replace that check.

Emitter rows and target cards show grid bearings. Effect/cooldown labels show the state without countdown seconds.
