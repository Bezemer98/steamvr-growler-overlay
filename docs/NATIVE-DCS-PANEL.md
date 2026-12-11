# Native DCS mouse panel

DCS draws and hit-tests this panel with its own mouse, including its VR GUI
cursor. The companion process is a windowless relay: no Qt panel, SteamVR
overlay, OS input hooks, cursor warping, or DCS device disabling.

This is a DCS GUI window. Drag its title bar within DCS's GUI surface. It uses
DCS's VR GUI sizing/placement, rather than the old world-space board transform.

Drag any edge or corner to scale the panel proportionally, including buttons,
labels and text. Horizontal and vertical edges both control the overall scale;
the panel keeps its aspect ratio. Size is bounded between 60% and 180% of the
default. **1:1** in the top bar restores the default without issuing a jammer command.
The size applies to the current DCS session; reopening the panel keeps it, while
restarting DCS restores the default. Hidden panels have no active resize handles.

On the new-jamming branch, OPERATE uses one native card per current pod. Two pods
use two columns; three pods use three. Each card owns its configuration, heat
and channel rows. Click a target channel to choose a current compatible track or
clear that channel. The picker is temporary and paged, with quality, band and
stale/unavailable reasons. Server-confirmed assignments stay visible while a
change is pending. Guard channels display automatic preparation targets.

The old three numbered global report cards are hidden for pod-capable missions,
and the duplicate dialog caption is blank. The native draggable title strip is
retained. OPERATE height is 570 for one/two pods and 680 for three at 1:1; other
pages retain 720. Page/pod-count changes preserve proportional scaling. See the
[current card previews](../screenshots/pod-channel-cards/README.md). Live VR
readability and native DCS hit-testing remain pending for this revision.

## Update the VR PC

Close DCS and any manually launched relay. Update the checkout, then rerun the
native installer from the same folder:

```powershell
git pull --ff-only
.\scripts\install-native-panel.ps1 -DcsExecutable 'C:\Program Files\Eagle Dynamics\DCS World\bin\DCS.exe'
```

For another Saved Games profile:

```powershell
.\scripts\install-native-panel.ps1 -DcsExecutable 'C:\path\DCS.exe' -DcsProfile "$env:USERPROFILE\Saved Games\DCS.openbeta" -ProfileSelector 'DCS.openbeta'
```

The installer adds `Scripts/Hooks/Growler_NativePanel.lua`, a dialog under
`Scripts/GrowlerNativePanel`, and matching private relay keys. It moves only
this project's old `Growler_VR_MouseGate.lua` into `Scripts/GrowlerVRBackups` so
the mouse-disabling helper is no longer loaded. Other hooks are untouched.
Use the actual executable and the profile selected by your shortcut. Keep `local.key` and
`config/native-panel.local.json` private.

Start DCS normally. The installer registers a per-login task that starts and
stops the relay in the background. For task repair, removal, and diagnostics,
see [network automation](NETWORK-AUTOMATION.md).

## Use and troubleshooting

The relay follows the multiplayer server you joined. It reports
**EW NOT AVAILABLE** if the server does not answer the EW capability
request. Occupy an eligible Growler slot to enable controls.
See [DCS session installation](DCS-SESSION.md).

Press **Ctrl+Shift+J inside DCS** to show/hide the panel; a HOTAS button can emit
that keyboard chord. DCS handles the shortcut. Use the native DCS mouse on
**HSD**, **OPERATE**, **EMITTERS**, **ESM**, **CONFIGURE** and **DISPLAY**. Highlighted controls
show confirmed settings; selected target rows are highlighted and say `SELECTED`.
There is no capture toggle, head-aim activation test, or green replacement cursor.

The panel opens on HSD. All jammer targets are picked manually; AUTO SELECT and
the HSD AUTO toggle have been removed. The relay requests MANUAL for your occupied
aircraft, including after a jammer-settings reset, and waits for server
confirmation before allowing transmit/start. PICK MANUALLY / ENABLE MANUAL are
recovery controls, never switches to automatic selection. This uses the existing
mission API. DCS session control requires the current hook and adapter v1.6.

Pick targets in MANUAL PICK mode. For a closer
view, press EXPAND x4, then choose an entity. Expand selections do not change
manual jammer picks; clicking another entity moves the expanded view. RETURN
restores the aircraft view and normal manual picking. The
compact header and live jam reports remain visible on every tab.
Use OPERATE for power and pod strategy. **SELECT EMITTERS**
requests manual targeting and opens EMITTERS; rows become clickable after the
server confirms manual mode. Empty lists, selection counts and page navigation
explain the targeting state. CONFIGURE contains pod loadout and coverage; band selection is in OPERATE.
DISPLAY contains messages, in-game status presentation and reset. EMITTERS has
the single SHOW ON F10 visibility toggle, without RWR or sticky controls.

During Send to Jet, a full-panel warning says **DO NOT TOUCH COCKPIT OR PANEL
BUTTONS**, shows transfer progress and hides the normal controls. **CANCEL
TRANSFER** stays available; the warning remains until the relay confirms the
transfer has stopped or finished. Closing and reopening the panel retains the
warning while entry is running. This warning does not lock cockpit input.
Resetting jammer settings requires a second click within five seconds.
The [ESM settings tab](ESM-SETTINGS.md) has SETUP and STATUS
views with paged dropdown selectors, plus TDOA completion, EVENTS history and
OPTIONS for fix alerts, optional chime and new-request auto release. Its focus
selection is separate from jammer picks. ESM FLIGHT sharing
controls actual observation exchange; the HSD DL selector controls display.
Update the server hook, embedded mission adapter and clients together for ESM
settings. Unsupported servers show an update message with disabled controls.
See [UI layout previews](UI-REDESIGN.md).
On the radar jamming branch, EMITTERS and HSD select individual radar units;
one offensive channel is used per radar. Adapter 1.8 rows show the emitter name
(Big Bird, Clam Shell, Flap Lid and other supported radar designations), with
the parent battery in the tooltip. Co-located radars retain separate hit boxes,
selections and reports. See [radar jamming](RADAR-JAMMING.md) and the
[generated previews](../screenshots/radar-based-jamming/README.md).
The [HSD guide](TACTICAL-MAP.md) covers direct target picking and transmitter-
centered expansion. Initial tactical-map setup needs the server hook and mission
adapter. The F10-only switch and full paged coordinate list need the current server hook
and embedded mission adapter as well as the VR-PC update.

- No panel: verify the Saved Games profile and restart DCS. Check `Logs/dcs.log`
  for `GrowlerNativePanel` and `Native DCS widgets ready; toggle Ctrl+Shift+J`.
  The runtime log should also show `DCS native hook: GUI ready`. If it shows
  `GUI creation failed`, the remainder of that line is the actual loader error.
  A connected server does not confirm the DCS client hook or GUI loaded.
- Relay offline: check the `Growler-DCS-Client` task and the supervisor log.
- Server offline: check the panel detail and the installed server hook version.
- No Growler slot: occupy an eligible aircraft on the configured server.
- Old `VR MOUSE` badge or green ring: close the legacy overlay.

The local relay listens only on loopback UDP 44324 and checks a random token and
named action values. EW traffic uses the DCS multiplayer session.
Native controls need the corresponding server hook and mission adapter. HSD position support needs the server
updates linked above.
No new firewall or mission-sandbox changes are required. Commands are not retried.

## VR-PC acceptance

Show the panel in a mission and click OPERATE/EMITTERS with the DCS cursor. Confirm
DCS stays in the foreground, no cockpit switch also operates, and a real status
change returns. Resize using horizontal/vertical edges and corners, check that
text and controls scale together and remain clickable, then try Reset size.
Check hiding, pausing, slot changes, relay shutdown and reconnect.
These checks require the actual VR client; automated Lua/relay checks do not
prove VR hit-testing or cockpit click exclusion.

This uses the installed DCS `DialogLoader`/widget APIs.
[DCS Scratchpad](https://github.com/rkusa/dcs-scratchpad) is a reference for this
native GUI approach and its VR use. No Scratchpad installation is required.

The startup fix corrects the dialog bounds to the loader's direct `{x,y,w,h}`
shape, retries delayed GUI creation, and starts through either simulation start
or mission-load completion. Hidden panels keep their DCS shortcut host active
with content hidden and mouse hit-testing disabled. Pulling Lua/layout updates
requires rerunning the client installer and restarting DCS. The optional
`test_dcs_dialog_loader.py` check uses installed DCS loader files; set
`GROWLER_DCS_ROOT` to your installation path to run it on another machine.

HSD uses the larger clean tactical grid without a footer readout or coordinate toggle.
Terrain backgrounds are deferred. Update the server hook and mission adapter for the F10 switch and paged
transmitter coordinates. Band selection is in OPERATE; EMITTERS contains
six system filters, positions plus FT MSL height, and the single SHOW ON F10 toggle.
See [tactical map details](TACTICAL-MAP.md).

EMITTERS has a cycling **FILTER: ALL / EWR / SAM / SHORAD / SEA / OTHER**
button and **RANGE: 100 / 80 / 60 / 40 / 20 NM**. Filters retain the existing
emitter eligibility checks and do not change jammer picks. The updated mission
adapter's UI export ceiling is 100 NM; the original gameplay model is unchanged.

**SEND TO JET**, below Clear selection, starts independent waypoint selection.
Select emitter rows, then press **SEND n TO JET**. The WPT button chooses the
first reserved destination from 51â€“58 before selection; the batch overwrites
consecutive slots through 58. Waypoint 59 is reserved for bullseye and excluded
from transfers. The updated native installer bundles the necessary
Hornet waypoint helpers; no separate DCS-DTC app or script install is needed.
The updated server hook/mission adapter is also required.
See [waypoint transfer setup and limits](FA18-SEND-TO-JET.md).
