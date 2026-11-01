# Send emitters to F/A-18C waypoints

Implemented 1 November 2026; live Hornet/VR acceptance remains outstanding.
Jamming controls and picks stay in the native VR panel.

## Workflow

1. On **EMITTERS**, press **SEND TO JET**, directly below Clear selection.
2. Choose the first destination with **WPT 51** before selecting rows. It cycles
   51–59. These are reserved by this workflow, not guaranteed empty in a mission.
3. Select the emitters/SAM groups you want. Rows say **TO JET**; this works with
   AUTO jamming and TX OFF and does not change jammer selections.
4. Press **SEND n TO JET**. Consecutive destination slots are overwritten, ending
   no later than 59. With WPT 51, at most nine emitters may be selected. Names
   are ordered by group identity for a stable mapping.
5. Leave the **right DDI and UFC** controls alone while entry runs. The uploader
   navigates the right DDI to HSI/DATA/WYPT and enters coordinates and elevation.
   It leaves that page and the last entered waypoint selected. It does not
   designate a target or modify weapon settings.

**Cancel jet** stops the transfer. A stopped transfer may leave a partly entered
waypoint. Pause, slot changes and loss of the relay also stop it. Inspect the
affected slots before sending again. No upload is retried automatically.

The result explicitly says **ENTERED (not read-back verified)**. It confirms that
the button sequence completed, not that latitude/longitude were independently
read back from the aircraft. Check the waypoints in the jet before using them.
The full result/mapping is also available in the status-line tooltip.

## Emitter names

Names such as **SA10** and **SA6** travel in the transfer record and appear in
the progress/result mapping, for example **WPT 51 SA10**. Separate batteries of
the same type retain separate group identities and waypoint slots.

The stock Hornet cockpit-entry method does **not** provide waypoint-name entry.
DCS-DTC's [Hornet waypoint model](https://github.com/the-paid-actor/dcs-dtc/blob/main/dcs-dtc/New/Presets/V2/Aircrafts/FA18/Systems/WaypointSystem.cs)
has a Name field, but its [Hornet uploader](https://github.com/the-paid-actor/dcs-dtc/blob/main/dcs-dtc/New/Uploader/Aircrafts/FA18/Systems/Waypoints.cs)
uses sequence, latitude, longitude and elevation, and never uploads Name.
Consequently this version cannot display SA10 as the native jet waypoint name.
Native DTC GPS-point text is a different possible future route, not a feature
of this cockpit-button transfer.

## Setup

On the **VR PC**, install the client scripts from
[DCS-DTC by the-paid-actor](https://github.com/the-paid-actor/dcs-dtc) using its
documented installation. The required client runtime is `Scripts/DCSDTC.lua`,
the matching `Scripts/DCSDTC/` functions, and its normal `Export.lua` loader.
Installing only the desktop application without its client scripts is not
sufficient. The DCS-DTC application does not need to be open once those scripts
are installed. Do not run another DCS-DTC upload concurrently.

Then close DCS, pull this checkout and run:

```powershell
.\scripts\install-native-panel.ps1
```

This also copies `Growler_JetUpload.lua` into `Scripts/GrowlerNativePanel`.
Restart DCS and the native relay. Player export/cockpit access must be available
on the multiplayer server. This has not been validated against a live client
or server integrity checks.

On the **server**, update both `dcs/Growler_AEA_Hook.lua` and the mission's
embedded `dcs/Growler_AEA_Script.lua`, using the existing
[server update procedure](TACTICAL-MAP.md#server). Restart/reload as documented.
No changes to the Python TLS server, public ports or mission sandbox are needed.
This work changes source files only; nothing was installed on either PC.

## Filters and eligibility

- **FILTER: type** cycles ALL → EWR → SAM → SHORAD → SEA → OTHER → ALL.
- **RANGE** cycles 100 → 80 → 60 → 40 → 20 → 100 NM.
- Changing either resets list pagination without changing jammer picks or jet
  selections. Hidden selections remain counted. A selected emitter outside the
  current range is rejected at send time; increase the range or deselect it.
- The adapter caps UI exports at 100 NM. This does not extend the original
  gameplay scanner's detection reach. Existing LOS, emission and other
  eligibility checks still apply, including when requesting fresh coordinates.

An old server may still supply only 60 NM. Its limitations are stated in the
range-button tooltip; SEND TO JET remains disabled without `waypointExport`.

## Implementation and limits

The native panel sends group identities to its authenticated local relay.
The relay asks the existing paired mission API for a fresh, read-only `waypoint`
snapshot for each selected group. The mission rechecks current eligibility and
returns representative-emitter latitude, longitude, FT MSL elevation and aircraft
unit ID. Expired, disappeared, out-of-range or invalid contacts fail the batch.
Elevation entry currently supports 0–25,000 FT MSL; other elevations are rejected.

The relay invokes this project's coroutine through DCS-DTC's existing loopback
TCP listener **43001**. It uses DCS-DTC's Hornet page/waypoint helpers and normal
`performClickableAction` press/release, following the same right-DDI/UFC entry
method. No upstream source files are vendored or modified. The companion is
tested against the runtime interfaces inspected on 1 November 2026; upstream
changes may require adaptation.

Local UDP **44325** carries authenticated progress/results; **44326** carries
per-transfer authenticated heartbeat/cancel. They bind to loopback only. Before
every button action the companion checks the Hornet type, occupied aircraft ID
and live heartbeat. It releases a held button on cancellation/error. The server
and GUI accept structured requests rather than arbitrary device commands.

Moving emitters are snapshots. They require a new explicit send. Updating a
position neither erases old waypoints nor follows the contact continuously.

Automated coverage includes the actual Lua widget workflow, range-aware paging,
mission authorization/coordinate snapshots, local upload construction, coroutine
entry, held-button cleanup, cancellation and cross-aircraft rejection. Live
Hornet display prompts, coordinate entry correctness and VR hit-testing still
need acceptance on the flight PC. The tests do not emulate Hornet avionics.
