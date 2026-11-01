# F/A-18C: send an emitter position from the VR panel to a waypoint

31 October 2026. Proposal only; no code or DCS installation changes.

## Recommended approach

Add **SEND TO JET** to the existing VR panel. A small local client bridge enters the inspected emitter's coordinates and elevation into a pilot-chosen F/A-18C waypoint using normal cockpit button commands, checks the result, and reports completion in the panel.

Primary jamming controls stay in the VR panel. Sending a waypoint must not select a jammer target, change transmission, designate a weapon target or alter aircraft master modes.

Use the mechanism demonstrated by [TheWay's export script](https://github.com/aronCiucu/DCSTheWay/blob/main/dcsFiles/TheWay.lua): client-side `GetDevice(...):performClickableAction(...)` commands with timed press/release. Add page and coordinate checks before advancing. [DCSMyWay](https://github.com/paladin2005/DCSMyWay) documents this checked-entry approach for Hornet waypoints 1–59. Those projects establish feasibility; our bridge still requires validation on the flyable Hornet client. No external control API for either app is assumed.

For individual in-flight transfers, this is a better first fit than a cartridge import/load workflow. Native DTC export remains useful later for bulk plans and SA graphics, but this proposal does not depend on hot-reloading `.dtc` files.

## Pilot workflow

1. Inspect an emitter in HSD or EMITTERS. Inspection is independent of manual jammer target selection, so transfer is available in AUTO or MANUAL mode and with transmission OFF.
2. Press **SEND TO JET**. The panel shows the emitter designation, coordinates, FT MSL elevation, snapshot age and destination waypoint, for example `SA-10 → WPT 51`.
3. Choose a waypoint in a configured EW range. Proposed initial range: **51–59**, configurable because these slots may already contain mission data. They are reserved by agreement, not inherently empty in DCS.
4. For the first version, open the supported HSI waypoint-entry page on the AMPCD. The bridge verifies the expected display and UFC prompts. If it cannot recognize the required state, show a specific preparation instruction and send no button presses.
5. Press **TRANSFER** in that preview. During the sequence the panel shows **ENTERING WPT 51 — leave AMPCD/UFC controls alone**, with **CANCEL** available.
6. After coordinate and elevation readback succeeds, show **WPT 51 VERIFIED**, emitter identity and snapshot time. The pilot uses normal Hornet waypoint selection/designation afterward.

The preview's TRANSFER action is the deliberate write action. Do not add a separate permission dialog. State explicitly that the chosen slot will be replaced; even an apparently unused slot is treated as a potential overwrite. A slot outside the configured EW range is unavailable in the first version.

The proposed display-page starting condition and exact UFC entry sequence must be established on the current Hornet client before implementation is considered complete.

## Component responsibilities

| Component | Proposed responsibility |
| --- | --- |
| Existing server and mission adapter | Continue supplying only the paired pilot's eligible emitter data through the current API |
| Existing VR panel | Emitter inspection, destination selection, preview, transfer/cancel and result display |
| Existing local Python relay | Validate fresh source data, freeze a transfer snapshot, serialize requests and track results |
| New client Export.lua companion | Confirm F/A-18C and occupied aircraft, read cockpit indications, execute an allow-listed waypoint-entry sequence and verify fields |

The local path is: **VR panel → local relay → client cockpit bridge → AMPCD/UFC → Hornet waypoint**. Completion returns through the same path. The dedicated server supplies the emitter position; it does not operate the pilot's cockpit.

The companion should chain existing export callbacks so SRS, Tacview and other exporters keep working. Use a separate authenticated loopback endpoint; the current GUI-hook endpoint is not evidence that cockpit device functions are available in the GUI context. Accept structured waypoint requests, never arbitrary Lua or client-supplied device-command sequences.

DCS-BIOS is an optional future backend. Installing a full cockpit-integration package need not be a first-version dependency.

## Transfer contract and behavior

Each request contains a unique ID, current mission/aircraft session identity, destination waypoint, emitter identity, numeric latitude/longitude, elevation with explicit units, and snapshot age. Use full available numeric precision, not coordinates copied from rounded UI text.

Validate the source against the current eligible contact data and occupied slot. The existing relay regards tactical coordinates older than four seconds as stale; use that as the initial freshness limit at TRANSFER. A queued or delayed request must be checked again before any cockpit write. The frozen snapshot then remains fixed throughout entry, even if the emitter moves.

Use the representative emitter position already supplied by the mission adapter. A group waypoint is not a position for every radar in that group. Use its supplied MSL elevation and make the source explicit; do not silently replace missing elevation with zero. The first version blocks transfer when a required coordinate or elevation is unavailable.

The bridge should run a small checked state machine:

`VALIDATE → CHECK PAGE → SELECT SLOT → ENTER POSITION/ELEVATION → READ BACK → VERIFIED`

Every step needs a timeout and expected cockpit-state check. Match coordinates within the precision of the Hornet's displayed entry format and elevation within its displayed unit resolution. If readback is unavailable, report **UNVERIFIED** rather than success. The exact readable indication fields are an acceptance-test dependency.

Use one active request and no background queue initially. Deduplicate request IDs. On ambiguous timeout, read the destination to reconcile it before allowing a deliberate retry; never restart the entire write sequence automatically.

Cancel on pilot request, wrong aircraft, slot/mission change, lost bridge or an unexpected display transition. Release any button held by our sequence. Cancellation is not rollback: the waypoint may be partly written. Report the affected slot and last completed step. Do not attempt to restore old data unless it was reliably captured and a separately validated restore operation exists.

Cockpit automation temporarily uses the AMPCD/UFC. It cannot guarantee that concurrent pilot inputs are harmless. Detect observable page/prompt changes and stop; do not claim to detect every possible cockpit input. Automatic restoration of the previous display/waypoint is deferred until reliable capture and restoration are demonstrated.

## What gets stored and what remains in the panel

The jet receives a position and elevation in a normal waypoint slot. The panel retains the full designation, ALIC codes, jammer effects and `emitter → waypoint` association. Do not depend on arbitrary waypoint names being displayed throughout the Hornet avionics.

Waypoints are **snapshots**, not continuously updated tracks. A moving emitter requires another explicit transfer. Disappearing contacts do not automatically erase aircraft waypoints. Clear local associations on respawn or mission/slot change unless the bridge has reverified them in the current aircraft.

## First prototype and acceptance

Start with one emitter and one pilot-chosen slot, for example 51. Establish read-only recognition of the F/A-18C, required AMPCD page, UFC prompts and destination-coordinate readback before enabling any entry commands.

Then verify one transfer against a known position and elevation. Exercise both hemispheres, coordinate rounding/carry and elevation conversion. Confirm a sentinel waypoint outside the destination and all jammer settings are unchanged. Test cancellation halfway through entry, unexpected pages, stale coordinates, duplicate requests, reconnect and slot changes. Verify behavior in multiplayer with the actual server's export permissions, then in VR alongside the existing panel and exporters.

Only after that passes, add the remaining configured slots and explicit refresh of existing emitter associations. Bulk transfer and automatic page navigation are later enhancements.

No gameplay-model changes are required by the design. The initial prototype depends on client export access and readable Hornet indications; if either is unavailable, the panel must explain the limitation rather than report a successful transfer.
