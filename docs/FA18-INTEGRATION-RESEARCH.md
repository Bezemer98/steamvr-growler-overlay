# F/A-18C EW integration research

Research date: 31 October 2026. Scope: the stock DCS F/A-18C Hornet used with this project's mission-script EW system. Documentation only; no implementation or installation changes.

## Recommendation

**Scope update, 31 October 2026:** primary jamming controls remain in the VR panel. The proposed first integration is selected-emitter waypoint transfer through a local F/A-18C cockpit bridge. See [waypoint transfer proposal](FA18-WAYPOINT-TRANSFER-PROPOSAL.md). ECM-switch control and custom DDI work below remain research options outside the current proposal.

1. Send one inspected emitter position to an explicitly chosen Hornet waypoint through checked cockpit-button automation.
2. Keep all primary jammer operation, target selection and live effect reporting in the existing VR panel.
3. Retain native DTC export as a later option for bulk planning data and SA threat graphics.

Waypoint transfer puts useful information into the aircraft without moving jammer controls. A complete live EW page on an actual DDI is a separate, unproven modding task. No supported arbitrary DDI drawing or RWR-contact injection interface was identified in this research.

## Evidence and confidence

The existing project was inspected, including the native-panel architecture, tactical-map export, HARM metadata and relay protocol. It already supplies selected emitter identities, representative positions, system designations and HARM/ALIC IDs. Its live display export is limited to eligible contacts within 60 NM. These are suitable inputs for an integration without changing the protected jamming model.

The local dedicated-server installation reports **DCS 2.9.31.29434**, build timestamp **20261027-141327**. Its Hornet DTC editor files were read directly under:

`C:\Program Files\Eagle Dynamics\DCS World Server\CoreMods\aircraft\FA-18C\DTC`

These confirm editor schema and limits in that installation. The dedicated server does not provide the full flyable Hornet cockpit here, so cockpit operation, client permissions and VR behavior remain untested. Public project capabilities below are documented by their maintainers; they were not installed or flown during this investigation.

## Feasibility matrix

| Desired integration | Available route | Assessment |
| --- | --- | --- |
| Known emitter locations and threat rings on native SA | DTC SA / MEZ THRTS | Strong candidate for snapshot export; requires import/load and cockpit validation |
| Selected emitter available as a Hornet waypoint | DTC WYPT or GPS WYPT; optionally cockpit-button automation | Established mechanisms; our mapping and transfer still need implementation |
| HARM defaults and threat classification | Native HARM DTC partition | Supported configuration; does not transfer a live emitter track or authorize a shot |
| RWR threat priorities and countermeasure settings | Native ALR67 DTC partition | Supported configuration; independent of the script's jammer state |
| Cockpit ECM switch controls script transmit request | Read switch state through a client export bridge | Plausible and supported by existing control exports; policy and live test needed |
| HOTAS EW actions | Existing panel shortcut plus future named actions | Practical; custom input bindings alone do not create new avionics functions |
| Live JAMMED / REACQ / BURNTHROUGH, heat and pods | Existing native DCS GUI panel | Already the project display path; it is a GUI window, not an aircraft display |
| Full EW page on an actual DDI/AMPCD | Custom cockpit indicator/device modification | Research prototype only; compatibility and integrity-check behavior unknown |
| Custom contacts injected into ALR-67, HARM seeker or Link 16 | No supported write interface identified | Do not make this an implementation dependency |

## Native Eagle Dynamics DTC

The Hornet's DTC has expanded beyond its initial radio and countermeasure support. Official updates describe SA graphics and settings, HARM configuration and the GPS waypoint database. These are relevant native destinations for EW planning data. See the [ED release history](https://www.digitalcombatsimulator.com/en/news/changelog/) and [SA DTC update](https://www.digitalcombatsimulator.com/en/news/changelog/kcj8acdypsh8.php).

### SA threat graphics: the best first destination

Installed `SA/MEZ_THRTS.lua` defines a maximum of **40 entries**. Each entry includes position, short text, threat type, ring radius and level. The editor limits text to **five characters** and stores the radius in **nautical miles**. Built-in threat types supply predefined radii; the Custom type permits an edited radius.

Suggested export: the pilot chooses relevant emitters, creates an EW snapshot, imports it through the DTC manager, then loads the appropriate partition in the cockpit. Short labels such as `E01` should map to full emitter identities in the EW panel or accompanying notes.

This is a planning snapshot. It will not automatically follow moving emitters or remove destroyed sites. A threat ring must not be presented as a live jamming footprint, burnthrough boundary or guaranteed missile envelope. In particular, the editor's `detectionRange` defaults are not measurements of the current tactical situation.

The installed schema has `SA.mirror_MEZ_THRTS`; the editor disables manual editing while mirroring is enabled. An exporter must deliberately handle that setting so mission-derived entries do not unexpectedly replace the exported snapshot. The default MEZ display level can also be NONE; loading data alone may not make it visible.

### Waypoints and GPS database

The installed WYPT editor caps the normal waypoint number at **59**. The GPS editor supports **200 database entries**, with five-character text. ED describes transferring GPS database points into mission-computer waypoints **0–59** through HSI DATA > GPS; those database entries do not expand the active mission-computer waypoint set. [ED release history](https://www.digitalcombatsimulator.com/en/news/changelog/)

Use GPS entries for a larger emitter reference library and reserve a small, explicitly chosen set of normal waypoint slots for current targets. Coordinate precision, terrain, elevation units and overwrite behavior must be verified. Do not replace the pilot's route or waypoint zero implicitly.

Our map uses DCS world X/Z horizontally; DTC editor records use map `x`/`y`. Coordinate conversion must account for those conventions. Existing panel bearings are grid bearings, so they must not be copied into a true/magnetic-bearing field without conversion.

### HARM and ALR-67 configuration

Installed `HARM/HARM_SETTINGS_defs.lua` exposes default mode, pullback, threat class, LIMIT, target code and pull-up cue. `HARM/TOO_CLASS.lua` assigns radar categories to TOO classes. These can make a mission-specific EW/SEAD preset more useful; the existing ALIC metadata can support a target-code reference.

The ALR67 RWR definitions include priority, display, friend and `aspj_xmit` settings by threat category, alongside countermeasure programs. These concern the Hornet's own avionics. They do not command the mission-script ALQ-99/ALQ-249 simulation, create new receiver detections or identify a particular battery instance.

### File and loading boundary

The installed DTC manager reads and writes **JSON** in `.dtc` files. `DTC_manager_PanelCommon.lua` exports an envelope containing `data`, `name` and `type`, and checks the aircraft type on import. Begin any future exporter with a fresh cartridge exported by the actual Hornet client; preserve unrelated partitions and unknown fields. Bundled `defaults/test*.json` examples are insufficient as a current complete schema.

The normal workflow involves selecting/importing cartridge data and loading partitions through the aircraft. ED's [quick-start instructions](https://forum.dcs.world/topic/371995-quick-start-guide-data-transfer-cartridge-dtc/) describe SUPT > MUMI and partition loading; later partitions may be on further menu levels. The guide dates from initial release and is not a complete description of today's partitions.

Writing a file does not establish that the running cockpit has loaded it. Internal GUI methods such as `setData` and `DCS.toggleDTC` exist in the installed UI, but this research did not establish a supported external live-update API. Automatic import or repeated in-flight refresh remains experimental.

## Related projects and what to learn from them

| Project | Relevant F/A-18C capability | Application here |
| --- | --- | --- |
| [DCS-DTC by the-paid-actor](https://github.com/the-paid-actor/dcs-dtc) | Hornet presets cover precise waypoints, sequences, countermeasures, radios, radar settings and weapon preplanned coordinates; installs client scripts through Export.lua | Reference for cockpit setup automation; distinguish it from ED's native cartridge format |
| [DCS-BIOS](https://github.com/DCS-Skunkworks/dcs-bios) | Hornet module exports cockpit switches and accepts cockpit inputs | Candidate adapter or reference for the optional cockpit bridge |
| [TheWay](https://github.com/aronCiucu/DCSTheWay) | F/A-18C waypoint entry; requires player exports in multiplayer | Reference for selected-emitter waypoint transfer |
| [DCSMyWay](https://github.com/paladin2005/DCSMyWay) | Maintainer describes Hornet waypoint 1–59 entry with AMPCD/UFC checks and waypoint readback | Promising reference for verified transfers; current claims need independent flight testing |
| [DCS Scratchpad](https://github.com/rkusa/dcs-scratchpad) | Movable in-game notes panel designed for VR use | Supports our current GUI approach; provides no evidence of arbitrary Hornet DDI integration |
| [Quaggles Input Command Injector](https://github.com/Quaggles/dcs-input-command-injector) and [Community Keybinds](https://github.com/Munkwolf/dcs-community-keybinds) | Additional aircraft input definitions and Hornet bindings | Optional ergonomic improvements after the bridge exists |

TheWay's [export script](https://github.com/aronCiucu/DCSTheWay/blob/main/dcsFiles/TheWay.lua) sequences `GetDevice(...):performClickableAction(...)` calls with button press/release timing. It demonstrates entry through existing controls rather than a direct navigation-database setter. A future transfer should additionally check expected pages/prompts, support cancellation and verify the entered coordinates. Stop on slot changes or lost exports.

DCSMyWay's documented checks are particularly relevant to avoiding blind entry into the wrong page. Its other-aircraft features must not be assumed to exist on the Hornet.

DCS-DTC is GPL-3.0. If implementation later copies code, review the applicable license; this research copied no project code.

## Cockpit ECM switch: a useful live integration

The maintained [DCS-BIOS Hornet module](https://github.com/DCS-Skunkworks/dcs-bios/blob/main/Scripts/DCS-BIOS/lib/modules/aircraft_modules/FA-18C_hornet.lua) exposes `ECM_MODE_SW`: device **66**, command **3001**, argument **248**, with XMIT / REC / BIT / STBY / OFF positions. It also exposes RWR controls and lights. Treat these identifiers and value mappings as version-sensitive references to validate on the client.

Proposed behavior, not implemented:

- Optional cockpit-control mode makes XMIT request script transmission ON; other positions request OFF initially. This avoids inventing script equivalents for REC or BIT.
- Use switch transitions and explicit desired states rather than toggle commands or continuous reassertion.
- On initial connection or slot change, read the switch and require deliberate synchronization before an ON request. Do not silently resume transmission after reconnect.
- Display requested switch state separately from server-confirmed transmission, heat lockout and actual jammer effects.
- Keep power, band, pod strategy and manual target selection in the EW panel initially.

The cockpit switch still has its native ASPJ function. Using it for script control may also affect native avionics; the two jammers are not automatically the same system. A future implementation needs an explicit control-ownership rule to avoid conflict between panel and switch.

## Why a complete DDI page remains uncertain

An export interface can read cockpit indications or operate existing buttons without providing a way to add a page to the mission computer. Likewise, monitor exports send existing display content outward; they are not evidence that the direction can be reversed.

Putting our HSD, target selection and live effect reports on the real DDI would require proving an aircraft indicator/device modification or another rendering route. That experiment must establish rendering, readable VR placement, bezel-button routing, page selection and survival across updates. Multiplayer integrity checks and server policies need actual testing; neither compatibility nor failure is assumed.

No verified stock-Hornet facility was found to inject our group contacts as native RWR detections, HARM seeker tracks or Link 16 messages. DTC threat graphics are an available way to represent planned threats, but do not supply those sensor behaviors.

## Proposed validation order

1. **SA snapshot:** export a genuine client cartridge; add one known emitter and an explicitly defined ring; import/load it; confirm position, five-character label, visibility settings and preservation of unrelated data. Test refresh and deletion behavior separately.
2. **Waypoint snapshot:** place the same emitter in a reserved normal waypoint and GPS database entry. Read back latitude, longitude and elevation; verify GPS-to-MC transfer and route preservation.
3. **ECM observation:** read switch positions without issuing commands. Verify all detents, export permissions and slot transitions on the actual F/A-18C client.
4. **Optional ECM control:** connect validated transitions to existing named server actions. Confirm no automatic ON after reconnect, independent pilot state and accurate server acknowledgment.
5. **Single-point cockpit transfer:** add one selected emitter through a checked button sequence if DTC loading is too disruptive. Cancel cleanly on wrong page, timeout, user interference or slot change.
6. **DDI feasibility experiment:** attempt a minimal static custom indicator before committing to a complete EW page. Keep this separate from the stable integration until rendering and multiplayer behavior are demonstrated.

All future paths should reuse the paired pilot identity, server-authoritative jammer API and existing eligible-emitter export. Do not expand the contact feed or alter the supplied jamming calculations to implement cockpit integration.

Research outcome: native SA threat snapshots, waypoint transfer and an optional ECM-switch bridge are credible next steps. A fully integrated live DDI/RWR solution remains an experimental extension requiring evidence from the flyable Hornet client.
