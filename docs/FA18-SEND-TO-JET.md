# Send emitters to F/A-18C waypoints

Implemented 1 November 2026; live Hornet/VR acceptance remains outstanding.
Jamming controls and picks stay in the native VR panel.
On the radar jamming branch, emitter picks and waypoint snapshots identify a
specific radar unit within a battery. The destination contains that radar's current ESM estimated
position (adapter 1.17). Bearing-only or stale tracks cannot be transferred. The one-waypoint limit, slots 51–58, reserved slot 59, cancellation
and transfer warning are unchanged. See [radar jamming](RADAR-JAMMING.md).

## EA-18G EMIT page

The [optional MFD test](MFD-TEST.md#waypoint-transfer) uses the same native relay and Hornet uploader. On the left EMIT page, verify the inspected track, choose WPT 51–58 with PB12 and press PB15 twice to confirm the overwrite. PB14 cancels. The right HSD closes for entry. The transfer does not designate a target.

## Native panel workflow

1. On **EMITTERS**, press **SEND TO JET**, directly below Clear selection.
2. Choose the destination with **WPT 51** before selecting rows. It cycles
   51â€“58. These are reserved by this workflow, not guaranteed empty in a mission.
   **WPT 59 is reserved for bullseye and cannot be a transfer destination.**
3. Select one emitter/radar. Its row says **TO JET**; selecting another
   row replaces that pick. This works with TX OFF and leaves jammer picks alone.
4. Press **SEND 1 TO JET**. Only the selected destination slot is overwritten.
   Each transfer accepts exactly one waypoint to keep entry time bounded.
5. Leave the **right DDI and UFC** controls alone while entry runs. The uploader
   navigates the right DDI to HSI/DATA/WYPT and enters coordinates and elevation.
   It leaves that page and the last entered waypoint selected. It does not
   designate a target or modify weapon settings.

While transfer runs, a full-panel overlay shows **DATA TRANSFER IN PROGRESS**,
**DO NOT TOUCH COCKPIT OR PANEL BUTTONS**, and the current progress. Normal panel
controls are hidden. The warning also covers HSD and remains when the panel is
hidden and reopened. Cockpit input itself is not locked.

**CANCEL TRANSFER** on the overlay requests cancellation and keeps the warning
visible until the relay confirms entry has stopped. Outside a running transfer,
**Cancel jet** exits emitter selection mode. A stopped transfer may leave a partly entered
waypoint. Pause, slot changes and loss of the relay also stop it. Inspect the
affected slots before sending again. No upload is retried automatically.

### One waypoint per transfer

The panel, relay, export listener and uploader enforce one waypoint per send.
WPT 51â€“58 remain selectable; WPT 59 stays reserved for bullseye. Update the relay
and run the client installer, then restart DCS to load the new export component.

The result explicitly says **ENTERED (not read-back verified)**. It confirms that
the button sequence completed, not that latitude/longitude were independently
read back from the aircraft. Check the waypoints in the jet before using them.
The full result/mapping is also available in the status-line tooltip.

## Emitter names

Emitter names such as **Big Bird**, **Clam Shell** and **Flap Lid** travel in the
transfer record and appear in the progress/result mapping, for example
**WPT 51 Big Bird**. Repeated emitter names retain separate internal unit
identities. The chosen radar's fresh ESM estimated coordinates are used for the single transfer.

The stock Hornet cockpit-entry method does **not** provide waypoint-name entry.
DCS-DTC's [Hornet waypoint model](https://github.com/the-paid-actor/dcs-dtc/blob/main/dcs-dtc/New/Presets/V2/Aircrafts/FA18/Systems/WaypointSystem.cs)
has a Name field, but its [Hornet uploader](https://github.com/the-paid-actor/dcs-dtc/blob/main/dcs-dtc/New/Uploader/Aircrafts/FA18/Systems/Waypoints.cs)
uses sequence, latitude, longitude and elevation, and never uploads Name.
Consequently this version cannot display SA10 as the native jet waypoint name.
Native DTC GPS-point text is a different possible future route, not a feature
of this cockpit-button transfer.

## Setup

**No separate DCS-DTC installation is required.** The relevant Hornet code from
[DCS-DTC by the-paid-actor](https://github.com/the-paid-actor/dcs-dtc) is now
bundled in this repository and in the client ZIP. Our normal installer installs
the waypoint component together with the VR panel.

On the **VR PC**, close DCS and the Growler relay. From an existing checkout:

```powershell
git pull --ff-only
.\scripts\install-native-panel.ps1
```

If using the client ZIP, extract it first, open PowerShell in that extracted
folder and run the same installer command without `git pull`. Use the Python
environment and dependency setup in [client installation](CLIENT-INSTALL.md)
if this is the first Growler installation.

For another Saved Games profile:

```powershell
.\scripts\install-native-panel.ps1 -DcsProfile "$env:USERPROFILE\Saved Games\DCS.openbeta"
```

The installer handles these files automatically:

| Installed location inside the chosen DCS profile | Purpose |
| --- | --- |
| `Scripts/Hooks/Growler_NativePanel.lua` | Existing VR panel and controls |
| `Scripts/GrowlerNativePanel/Growler_JetExport.lua` | Local client waypoint listener and coroutine driver |
| `Scripts/GrowlerNativePanel/Growler_JetUpload.lua` | Hornet right-DDI/UFC button-entry sequence |
| `Scripts/GrowlerNativePanel/vendor/dcs-dtc/` | Bundled Hornet helpers, upstream attribution and GPLv3 license |
| `Scripts/Export.lua` | One added loader block for the waypoint component |

Existing `Export.lua` content is preserved and backed up under
`Scripts/GrowlerVRBackups`. Running the installer again does not duplicate the
loader or replace your existing relay key. SRS, Tacview and other exporters stay
in place. The installer also writes this checkout's private
`config/native-panel.local.json` with the matching key; launch the relay from
the same checkout/extracted folder you installed from.

Restart DCS, then start the Growler relay normally:

```powershell
.\.venv-client\Scripts\python.exe -m overlay.native_panel --config config/connection.session.json
```

There is no extra program to launch, manual file copy, DCS-DTC preset to build,
or external DTC upload button. Press **SEND TO JET** directly in our Emitters
page. Player export/cockpit access must be available on the multiplayer server;
live client/VR and integrity-check acceptance is still outstanding.

If you previously installed DCS-DTC, you can leave it installed. This component
uses its own listener and private helper namespace, so it does not need or
replace DCS-DTC's loader. Avoid simultaneous uploads from both tools: they would
operate the same right DDI/UFC controls.

The panel now actively checks the waypoint component. **Checking waypoint
export...** changes to **Waypoint export connected** only after an authenticated
reply. SEND TO JET remains disabled while this check is unavailable. This proves
the local component is running, not that a coordinate transfer has been verified.

If it stays offline, close DCS, rerun the native installer for the correct
profile and restart DCS. Look in that profile's `Logs/dcs.log` for
`GrowlerJetExport`. Successful startup logs **Bundled waypoint export loaded**
and **Waypoint listener ready on 127.0.0.1:44327**. Common causes are installing into a
different Saved Games profile or an exporter loaded later that replaces export
callbacks instead of chaining them.

For installations using `Saved Games\DCS.openbeta`, use the explicit profile
argument above. The former line **SEND TO JET ready; bundled client
export component required** was a misleading default label, not a load error.

The CJS EA-18G is accepted as a Hornet cockpit alias, using the same devices,
subsystems and waypoint sequence. Missing third-party cockpit files are asset
errors in the aircraft mod installation; the Growler
installer does not replace or repair third-party aircraft files.

### Diagnosing aircraft identity errors at the start of a transfer

The previous client compared the mission's `Unit:getID()` directly with
`LoGetPlayerPlaneId()` from Export.lua. Those identifiers belong to different
contexts and can differ for the same aircraft. Multiplayer diagnostics also
confirmed that both export lookups can return the pilot name in `UnitName`,
while the mission reports the Mission Editor unit name. Requiring those two
names to be equal prevented entry before any cockpit buttons were pressed.

The updated relay includes the mission unit name and paired pilot name from
authenticated server status in each waypoint record. The widget cannot supply
or override the pilot name. The export component accepts an exact match with
either name, then captures the local runtime ID, model and export name and
checks that they stay unchanged throughout the button sequence. Missing names,
an unrelated pilot/unit, respawns and model changes stop the transfer. The relay
also cancels if the paired pilot changes. The mission ID still detects aircraft
changes while gathering coordinates. The Hornet right-DDI/UFC sequence is
unchanged; live coordinate-entry acceptance remains outstanding.

Update the **VR PC checkout**, close DCS and the Growler relay, and rerun:

```powershell
git pull --ff-only
.\scripts\install-native-panel.ps1 -DcsProfile "$env:USERPROFILE\Saved Games\DCS.openbeta"
```

Restart DCS and the relay from that updated checkout. Both the relay Python code
and the installed `Growler_JetExport.lua` / `Growler_JetUpload.lua` must be updated.
An old export component now produces an **outdated** message instead of reporting
ready. This fix needs **no relay-server or mission-script update**; the loaded
mission adapter can remain **v1.1**. The footer omits Lua source paths, while the
full underlying error is retained locally in `dcs.log` under `GrowlerJetExport`.

If entry stops with **Occupied aircraft does not match paired unit**, the
Hornet/EA-18G model check passed, but the export name matches neither the paired
mission unit nor the paired pilot. Confirm the relay and installed Lua are both
updated. The updated client writes one
**Identity diagnostic v1:** JSON record per attempted transfer to the VR PC's
`Saved Games\DCS.openbeta\Logs\dcs.log`, before the name check and cockpit entry.
It records the requested mission unit name/ID and paired pilot, export model/runtime ID, and the
unit/group names returned by `LoGetSelfData()` and the occupied object's
`LoGetObjectById()` lookup. Missing values are `false`; a blocked or unavailable
object lookup is identified explicitly. The log excludes the authentication key
and transfer token. This diagnostic does not bypass the identity guard or change
the waypoint sequence. Update the VR PC with the installer command above,
restart DCS, attempt one transfer, then inspect this record alongside the error.

On the **server**, update both `dcs/Growler_AEA_Hook.lua` and the mission's
embedded `dcs/Growler_AEA_Script.lua`, using the existing
[server update procedure](TACTICAL-MAP.md#server). Restart/reload as documented.
No additional public ports or mission sandbox changes are needed.
This work changes source files only; nothing was installed on either PC.

## Filters and eligibility

- **FILTER: type** cycles ALL â†’ EWR â†’ SAM â†’ SHORAD â†’ SEA â†’ OTHER â†’ ALL.
- **RANGE** cycles 100 â†’ 80 â†’ 60 â†’ 40 â†’ 20 â†’ 100 NM.
- Changing either resets list pagination without changing jammer picks or jet
  selections. Hidden selections remain counted and may still be sent if the
  server confirms current eligibility within 100 NM. The range button filters
  visibility only; a fresh position just beyond a selected 60 NM view does not
  create a separate transfer cutoff.
- The adapter caps UI exports at 100 NM and retains enemy radar-type,
  live/active-unit, radar-emission and LOS checks. Discovery is independent of
  effective jamming range, so the old roughly 55â€“60 NM list cutoff is removed.
  Jamming probabilities and range limits remain unchanged. Fresh coordinate
  requests recheck discovery eligibility.

An old server may still supply only 60 NM. Its limitations are stated in the
range-button tooltip; SEND TO JET remains disabled without `waypointExport`.

## Implementation and limits

The native panel sends radar unit identities to its authenticated local relay.
The relay asks the existing paired mission API for a fresh, read-only `waypoint`
snapshot for the selected radar. The mission rechecks current eligibility and
returns that radar's latitude, longitude, FT MSL elevation and aircraft
unit ID. Expired, disappeared, out-of-range or invalid contacts fail the batch.
Elevation entry currently supports 0â€“25,000 FT MSL; other elevations are rejected.
Validation reports the specific failed field (range, elevation, coordinates or
aircraft identity). The old generic **Emitter outside transfer limits** message
was ambiguous. DCS can return aircraft IDs as numeric text: both `123.0` and
`"123"` are normalized, while malformed IDs remain rejected. Mission adapter
**v1.1** also normalizes them before sending. See [mission versions](MISSION-SCRIPT-VERSIONS.md)
to confirm the Lua version actually loaded by the server.

The relay sends a bounded JSON waypoint request to this project's loopback TCP
listener **44327**. The bundled export component authenticates the local key,
validates the aircraft/waypoint data and starts the upload coroutine. It accepts
waypoint records rather than executable Lua. DCS-DTC's separately installed
listener on 43001 is no longer used.

The bundled Hornet subset comes from DCS-DTC's indication parsers and waypoint
page helpers, with a private namespace and small robustness changes. Normal
`performClickableAction` press/release follows the same right-DDI/UFC entry
method. Source-file hashes, changes and attribution are recorded in
`dcs/vendor/dcs-dtc/NOTICE.md`. The helper and waypoint Lua component are
distributed under **GPL-3.0-only**, with the full license and editable source
included in both the repository and client ZIP. This pins the helper source
instead of depending on whatever DCS-DTC version a pilot has installed.

Local UDP **44325** carries authenticated progress/results; **44326** carries
per-transfer authenticated heartbeat/cancel. They bind to loopback only. Before
every button action the companion checks the Hornet type, paired mission unit
or pilot name, unchanged export identity and live heartbeat. It releases a held button
on cancellation/error. The server
and GUI accept structured requests rather than arbitrary device commands.

Moving emitters are snapshots. They require a new explicit send. Updating a
position neither erases old waypoints nor follows the contact continuously.

Automated coverage includes the actual Lua widget workflow, range-aware paging,
mission authorization/coordinate snapshots, local upload construction, coroutine
entry, held-button cleanup, cancellation and cross-aircraft rejection. Live
Hornet display prompts, coordinate entry correctness and VR hit-testing still
need acceptance on the flight PC. The tests do not emulate Hornet avionics.
