# Native panel UI refresh

The native panel now follows the pilot's workflow instead of copying F10's menu
structure. The DCS mouse, shortcut, edge resizing, relay and jammer actions are
preserved. All existing named actions and values remain accessible.

- **OPERATE:** emission readiness, transmission/stop, power, offensive/defensive
  pod strategy, band selection and automatic/manual target selection.
- **EMITTERS:** a guided manual-selection flow, named emitter rows with range,
  explicit selected state, degrees-and-decimal-minutes coordinates, selection
  count, page count, clear selection and a single SHOW ON F10 toggle.
- **CONFIGURE:** loadout and coverage directions.
- **DISPLAY:** status display, message detail and reset.
- **HSD:** the default, larger tactical grid, direct manual target picks,
  transmitter-centered EXPAND x4 / RETURN, separate crowded hit boxes with leader
  lines, zoom/fit, and optional transmitter coordinates. Terrain backgrounds are deferred. See [server/client map setup](TACTICAL-MAP.md).

The persistent header shows slot/link readiness, emission state, heat and pod
allocation. **TX ON / STOP** also stops transmission directly. Two live report
rows remain visible across tabs, cycling when more reports exist. They retain
the script's JAMMED / REACQ / BURNTHROUGH and diagnostic text. Manual picks are
requests, distinct from reported effects. No sample contacts appear in the
working UI. Starting transmission is unavailable during cooldown; stopping
remains available. Selected styles follow server state. HSD effects are separate: green JAMMED,
red BURNTHROUGH and amber loading dashes for ECCM / REACQ. A P label and cyan
outline mark manual picks.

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
