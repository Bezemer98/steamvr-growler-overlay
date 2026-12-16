# CJS EA-18G cockpit pages

**Feasibility study · 14 December 2026 · runtime revision `dbbe396fee82` · includes PoBIT F-16V 3.1 comparison**

**16 December update.** [The revision 4 client test and routing comparison](evidence/2026-12-16-mfd-routing.md) supersede the input assumptions below. TAC rendering works. Preserve stock binding identities and verify input delivery and native display ownership independently before expanding the page set.

The supplied CJS Player Module has enough Lua display code to justify a prototype. Aim for five separately selectable Growler pages inside the existing TAC menu on the left DDI, right DDI and center AMPCD. Start with **HSD on the left DDI**. Keep the native panel available on Ctrl+Shift+J until the cockpit covers every workflow.

**Revised recommendation.** Route selected bezel inputs through an EA-18G Lua device. Give each press and release to one recipient, either the Growler page or the original Hornet display. Use the existing TAC format to host the five pages. First prove that the correct display can be identified and that stock buttons still work outside TAC. The supplied files do not establish support for five additional compiled Hornet formats.

## What the pilot would see

The supplied `Menu_TAC.lua` leaves six positions unlabeled. I would use five of them and keep one spare. PB means a bezel pushbutton. Live testing must establish which inputs are free. Keep the stock EW function on PB17 and MENU on PB18.

| TAC button | Page | Cockpit interaction |
| --- | --- | --- |
| PB2 | HSD | Show the plot, range, display options and inspection readout. Step through symbols with the bezel. Start with a black background. |
| PB7 | OPERATE | Show a summary and one expanded pod card at a time. Use a paged selector and show pending changes separately from confirmed state. |
| PB14 | EMITTERS | Page through the list and inspect a row. Keep inspection separate from OPERATE and from Send to Jet selection. |
| PB15 | ESM | Retain SETUP, STATUS, TDOA, EVENTS and OPTIONS as subpages. Replace dropdowns with paged lists. |
| PB16 | CONFIGURE | Group setup and display options. Preserve the five-second reset confirmation and capability checks. |
| PB19 | Spare | Leave available while testing for conflicts and crowded labels. |

Inside a Growler page, use the same positions for BACK, PREV, NEXT, SELECT and context actions. Keep working Hornet shortcuts visible and allow normal navigation away. Clear the custom view on loss of TAC, power, valid aircraft or display identity. If too few positions are free, use one AEA entry with a page index and dedicated EA-18G bindings. Avoid replacing a working Hornet page.

Each display should remember its own page, scroll position and inspection focus. The goal is to keep HSD open on one display while using another page on a second display. Whether DCS permits the same underlying TAC format on multiple displays needs a live test. If it enforces exclusivity, support one active display first and test SUPT as a second host.

## What the supplied code establishes

The extracted folder says **2.4.6.260726.RC1**. Both Core and Player `entry.lua` declare **2.4.5.260726** and a DCS sync version of **2.9.28.26283**. The DCS client executable on the research machine reports **2.9.31.29434**. None of these identifies what the VR PC currently loads.

Paths below are relative to the Player Module's `Cockpit/Scripts/` unless stated otherwise. The local `Growler mod/` folder is untracked.

| Evidence | Implication |
| --- | --- |
| Player `entry.lua` lines 96–140 | E, F and G share the cockpit scripts and use the F/A-18C systems binary. Enable the addition only when a device confirms `get_aircraft_type() == "EA-18G"`. Default to disabled. |
| `devices.lua`, `device_init.lua` lines 421–480, 818–849 and 927–936 | CJS already adds Lua devices. Append a new device without renumbering existing ones. The two MDI devices and AMPCD use compiled F18 classes. Use their existing indicators and screen geometry. |
| `Multipurpose_Display_Group/Common/indicator/display_formats_IDs.lua` and `Common_init.lua` lines 296–297, 508–509, 561–566, 589–590 and 672–674 | The format IDs mirror a compiled header. Lua maps modes to page subsets. Adding an ID or a label alone provides no demonstrated route for selecting it. |
| `Common/indicator/Pages/MPD/Menu_TAC.lua`, `MPD_page_defs.lua` and `CautAdvAndMenuPage.lua` under the display group | Attach a small loader to the TAC subset. Create five parameter-controlled groups within it. Retain the base, common cautions, menu and AMPCD brightness layers. Leave the HUD and stock EW pages alone. |
| `config.lua`, `symbology_defs.lua` lines 41, 244 and 462, `CJS Addon Systems/OFP28E/OFP28E.lua` and `HUD_common.lua` lines 139–142 | CJS bakes displays to textures, provides parameter-aware drawing helpers and sends a device parameter to the HUD. Verify the same controllers on the baked DDI with a changing counter. |

Cockpit devices run in separate Lua environments. Use named parameters for display state, with a different prefix per screen. CJS already selects display-specific materials through `MDG_init_specifics`. Resolve the display at page construction and test that each screen responds only to its own prefix. See the community references for [Lua device lifecycle](https://modding.caffeinesimulations.com/Aircraft/Lua/Devices/avLuaDevice/) and [shared parameters](https://modding.caffeinesimulations.com/Aircraft/Lua/BasicPrinciples/).

## What changed after inspecting PoBIT F-16V 3.1

The useful example is how PoBIT handles the **two existing side displays**. Its optional center display also has a custom model and its own controls. The Growler already has a center AMPCD. There is no reason to add another cockpit model for this project.

The following paths refer to the supplied PoBIT `Repository/F16V_CORE_3.1/files/` tree. Cockpit paths start under `Mods/aircraft/F-16C/Cockpit/Scripts/`.

| PoBIT evidence | Decision for the EA-18G |
| --- | --- |
| `F16V_Core/Input/navpod_ddi.lua` lines 3–181, 565–629 and 762–841 | Validate connector, device, command and argument before redirecting a button. Remember who handled the press until release, ignore duplicate downs and clean up held buttons on unload. This is stronger than observing button animations. |
| The same file, lines 210–310, 338–451 and 718–752 | PoBIT tracks display selections separately and checks the resulting native slot before accepting a page change. CJS labels `PAGE_NONE` as display off and provides no equivalent selectable blank slot in the supplied menus. Keep TAC as the host and verify it independently on each screen. |
| `Displays/MFD/indicator/MFD_left_init.lua` lines 50–55 and `MFD_right_init.lua` lines 51–56 | Each side calls an adapter with its own identity. Give each CJS display its own page state and parameter prefix. Keep the existing cautions, brightness and power behavior. |
| `Scripts/Input/Loader.lua` lines 59–76 and cockpit `F16V_Core/Input/router_config.lua` | PoBIT processes resolved bindings before registering them with DCS. Avoid changing the global input loader. Provide opt-in Growler bindings only under the Player Module's `Input/EA-18G/`. |

PoBIT ships a native DLL, a separate connector and protected Lua loaders, including the display adapter. The readable routing code takes a display snapshot and callbacks as inputs. It does not show how to obtain equivalent Hornet state. The proposed EA-18G implementation would use original Lua and the existing Growler transport. It would have no PoBIT dependency.

### EA-18G input and display ownership

The left, right and center devices are 35, 36 and 37 in this copy. All three use commands 3011–3030. A command number by itself cannot identify the display. The corresponding PB2 draw arguments are 55, 80 and 184. Obtain the actual mapping from `clickabledata.lua` and `command_defs.lua`. Some draw argument sequences skip numbers. Keyboard and joystick profiles in the Player Module’s `Input/EA-18G/` also address the original devices directly.

1. **Identify the aircraft.** Check the exact aircraft type in the running device. Verify whether the earlier clickable setup also has a reliable G-only identifier. If it cannot distinguish the G, leave shared clickables untouched and start with EA-18G-only bindings. Never redirect E/F inputs based on the shared cockpit path.
2. **Confirm the active format.** Probe a named TAC-only element with `list_indication` using the indicator indices published by `device_init.lua`. These differ from device IDs. Compare with `get_page_by_mode` during page and power changes to determine whether that callback reflects the current screen or just initialization. A pressed button alone cannot establish the active format. See the [device API reference](https://modding.caffeinesimulations.com/Aircraft/Lua/Stubs/DeviceStubs/).
3. **Prove one button.** Left PB2 uses `pnt_55`, device 35, command 3012 and argument 55. Validate both `action` and `stop_action` before assigning the clickable to the Growler controller. On confirmed left TAC, consume the input locally and show a test page. For stock formats, forward the original down and up once to the original device. Test that forwarding still works after reassignment without recursion, repeated clicks or lost animation. If it fails, restore the stock definition before expanding the test.
4. **Preserve hardware profiles.** Five bundled EA-18G joystick profiles contain 99 entries keyed to original display device/command pairs. Replacing the default command IDs can strand saved bindings. Keep the stock actions available and add separate Growler-aware bindings. Existing direct hardware or export calls may bypass the router. Verify each supported input path and prevent a single physical key from invoking both routes.
5. **Expand gradually.** Test the six proposed positions on one screen, then the right DDI and AMPCD. Leave PB17 and PB18 with the Hornet. On loss of confirmed ownership, stop accepting new Growler actions and release held inputs to their original recipient. A page switch during a press must never turn a local release into a stock command.

## Keep one client session

The cockpit can replace the pilot-facing window while the client hook and Python relay continue to run. Moving all gameplay into the airframe would lose the shared server state that makes multiplayer work.

```text
Native panel  ─────────────────┐
                               ├─ Client hook ⇄ Loopback relay and worker
EA-18G displays ⇄ Lua device ──┘       ⇅
                                Existing DCS session
                                       ⇅
                                Server hook ⇄ Mission API
```

The line between the Lua device and client hook is the proposed connection. The rest of the transport already exists.

1. **Share the client logic.** [Growler_NativePanel.lua](../dcs/Growler_NativePanel.lua) currently combines GUI creation, polling, session RPC, state, actions and rendering. Extract the state and action checks from `command()` and `onSimulationFrame()` into a client controller that can run with the dialog hidden. Let both interfaces submit actions to that controller. Keep the [server hook](../dcs/Growler_AEA_Hook.lua), [mission adapter](../dcs/Growler_AEA_Script.lua) and [session protocol](protocol.md) authoritative and unchanged.
2. **Bridge the cockpit locally.** First test a synthetic counter from the hook to the cockpit and a local page-selection event in return. Probe whether the hook can actually access the same named parameters. The installed `API/Sim_ControlAPI.md` describes the hook's `Export` namespace, but `Scripts/Export.lua` lines 1264–1271 and 1314–1324 scope the relevant trigger helpers to cockpit contexts. Do not rely on cross-context access without that test. If unavailable, test a separate authenticated, nonblocking loopback exchange between the cockpit device and hook, contingent on [socket support](https://modding.caffeinesimulations.com/Aircraft/Lua/Modules/socket/) and access to a private per-install key. Use bounded, versioned data, expiry, sequence checks and an allowlist of UI events. Keep keys out of display parameters and source. If neither route works, retain the native panel.
3. **Preserve the current relay owner.** The hook remains the sole session peer on `127.0.0.1:44324`. [SessionChannel.observe](../overlay/session_transport.py) retires the previous address/session when a different peer is accepted. A second cockpit client on that port would displace the panel. Keep one outstanding mission request per player. After a dispatched SET times out, refresh authoritative state before accepting another change. Never resend it automatically.
4. **Combine visible data requests.** The hook currently derives `map_visible`, `map_page` and `dlink_scope` from the dialog. Combine demand from all visible screens and the panel. [The relay](../overlay/native_panel.py) and [worker](../overlay/worker.py) currently select one MAP request at a time. Schedule the HSD snapshot and paged EMITTERS locations fairly, cache by context and query, and keep status and actions responsive. Clear stale values and pending selections on disconnect, seat change or mission reload.
5. **Replace the presentation.** [Growler_TacticalMap.scene](../dcs/Growler_TacticalMap.lua) already produces lines, labels and markers. Fit its 620 × 462 plot into the square display with a uniform scale and invert the vertical axis. Use bounded symbol pools. The current [GUI map background](../dcs/Growler_MapBackground.lua) and mouse widgets require a separate cockpit implementation. Test terrain, cursor control and hover replacements after the basic plot works.
6. **Protect Send to Jet.** [Growler_JetUpload.lua](../dcs/Growler_JetUpload.lua) drives the right DDI and UFC. Keep the transfer in the native panel initially. Before offering it in the cockpit, release the right display to the stock format, suppress interpretation of automation as pilot input, and keep progress and cancel available elsewhere. Retain the [current transfer restrictions](FA18-SEND-TO-JET.md), including one waypoint per transfer.

## Evidence and next decision

The follow-up Lua 5.1 check loaded the readable PoBIT input helpers with a temporary mapping built from the CJS clickable definitions and EA-18G input profiles. All 60 clickables and 120 default keyboard/joystick entries mapped to distinct buttons with paired down/up events. An intentionally mismatched argument rejected the clickable set before any changes. A separate simulation with synthetic F-16 display state checked menu handoff, duplicate presses, independent right-side forwarding, release across a page change and cleanup. No PoBIT executable, DLL or protected module was run.

With the CJS page tables in memory, a mock aircraft check selected five placeholder views for each of the three G screens, preserved the common layers and excluded E, F and unknown types. The test supplied the aircraft identity. It cannot establish when DCS exposes that identity, whether native forwarding works or whether a physical binding reaches the controller.

Offline checks used Lua 5.1 with stubbed DCS functions. Both DDI and AMPCD configurations resolved TAC and SUPT with their expected layers. The TAC label check found the six positions above. SUPT lacked labels at PB4, 5, 7, 9, 13, 14 and 17 after reserving MENU. Source checks matched all 60 clickable buttons and 120 keyboard/joystick routes. A separate stub test checked parameter and parent metadata for 45 placeholder, text and circle elements across five groups and three screen prefixes. A two-peer in-memory test reproduced session retirement. **Live rendering, input handling and multiplayer compatibility remain unverified.**

All 182 tests in the following suites passed against the current implementation. They establish the baseline for future cockpit work.

```powershell
python -m unittest tests.test_native_panel_lua tests.test_tactical_map tests.test_local_frames tests.test_dcs_session tests.test_jet_export_lua tests.test_native_panel
```

| Live test, in order | Pass condition |
| --- | --- |
| 1. Desktop on the VR PC, isolated test installation | Confirm loaded versions and baseline CJS behavior. Show one changing test value on left TAC only. Test PB2 with mouse and bindings, including its stock HSI function on SUPT. Test release after a page switch, BACK, MENU, rapid input and power cycles. No stock side effects or E/F changes. |
| 2. Read-only data | Confirm the round trip, then HSD with the dialog closed. Verify correct display identity, two simultaneous pages, loss of feed and clean recovery. |
| 3. Interaction and multiplayer | Add the other four pages and enable actions incrementally. Verify one press produces at most one action. Test late replies, transfers, slot changes, reconnects and mission restarts. Use both clients for pilot isolation. Compare multiplayer integrity results to unmodified CJS under the same server settings. |
| 4. VR and rollback | Inspect both eyes, day/night, bezel reach, caution overlap, display exports and frame time with one and multiple pages. Save previews and live evidence separately. Restore the original files and verify normal CJS and panel behavior. |

The supplied Core Module includes `CJS_DO_NOT_REDISTRIBUTE.txt`. Keep CJS files local. Distribute only original Growler code and local integration tooling. Check exact file hashes before applying changes, back up touched files and refuse unknown versions. Coordinate the integration with CJS before wider distribution.
