# EA-18G · EMIT waypoint transfer · revision 21

Select **RDR ATTK main on the right** and **TAC → SA (PB13) → ESM (PB4) on the left**. Press **left PB6 R HSD** to open HSD on the right. The boxed label confirms the request. Both A/A and A/G radar main pages are supported hosts. DATA, backup and other formats do not provide the HSD entry marker.

Use **SCS Right** for continuous HSD slew and inspection. Use **SCS Left** for ESM, EMIT, ASSIGN and OPERATE. **Left PB5 OPER** opens the pod controls. Left PB16 switches EMIT and the last ESM view. Left PB15 switches ASSIGN and ESM MAIN. Right PB6 or PB18 restores radar. Left PB18 restores SA independently.

**This test changes the active Growler mission settings.** The boxes follow confirmed collection mode and analysis objective, even with the native EW panel hidden. **Left PB13 on OPERATE toggles transmission for the whole aircraft.** The original TAC menu, checklist and radar outside HSD retain their stock functions.

![Generated preview of ESM setup, EMIT inspection, ESM assignments and OPERATE alongside HSD](../screenshots/mfd/mfd-test.png)

The preview renders the actual page Lua with simulated priority. HSD frames use the native tactical module, test contacts and the cockpit bridge. Check the real display for clipping, extra SA symbols, stuck inputs or double actions.

## Install on the pilot PC

1. Close DCS. Extract the entire ZIP into a writable directory. Use Python 3.10+ and run both MFD launchers as administrator if DCS is protected.
2. Run **uninstall-mfd.bat** first if revision 20 is installed. Wait for `MFD test remove OK`. This package also recognizes revisions 1–6 and 8–19. For JAM revision 7 use its own uninstaller.
3. Run **autoinstall-mfd.bat**. Confirm the active CJS Player Module and DCS client if prompted. Look for `resolved input hook r18`, `ESM sync using existing client hook` and `MFD test install OK`. Keep the backup inside the Player Module.
4. Start with a local EA-18G desktop flight. Use A/G and your existing HOTAS and both MFD bindings. No new actions need binding. The panel and relay must be running with a compatible Growler mission for live values. Offline you can navigate, but changes are blocked.

## Revision 21 waypoint transfer

Verify left SA and the panel report r21. The radar and input components remain at r18. This test needs the existing native panel, relay and GrowlerJetExport installed. If EMIT reports JET EXPORT OFFLINE, check the export component and client relay before testing.

![EMIT waypoint buttons and confirmation](../screenshots/mfd/emit-waypoint.png)

1. Press **left PB16 EMIT** from ESM. Inspect a contact using PB4, PB3, PB2 or TDC depress. Verify the SEL name and ID. A track inspected on HSD also works if it is visible in the filtered list.
2. **PB12 WPT** cycles 51–58. Choose a slot you can overwrite. Slot 59 stays reserved. Use a located Q2 or better track no older than 15 seconds and within 100 NM.
3. Press **PB13 SEND F18**. Check SEL and the overwrite prompt. Press **PB13 CONFIRM** again within five seconds. PB14 CANCEL disarms the prompt. Changing track or slot requires a new confirmation.
4. Confirmation closes right HSD for the existing right DDI and UFC uploader. Leave those controls alone until the transfer finishes. **PB14 CANCEL** requests a stop. A stopped transfer may leave a partially entered waypoint.
5. Check the coordinates and elevation on the right WYPT page. ENTERED confirms the input sequence only. No designation occurs. Restore RDR ATTK and press left PB6 to reopen HSD.

With SCS Left, slew right from the last contact page to WPT, then right for SEND and CANCEL. The same controls follow the two filters when slewing right from the filter row. Depress TDC to activate the boxed option. During transfer, TDC depress on CANCEL requests a stop. No new bindings are needed.

## Dual display regression flight

1. For a one-pilot Syria test, use the separate AI test copy. Fly [EA-18G]1-1 with the existing AI [EA-18G]1-2 active. Check F10 → ESM TEST → Print partner slot usage and the native ESM status. With FLIGHT sharing enabled look for `TDOA partners=1 sharing=FLIGHT sim=true` in the client log. A live partner alone does not establish a timing fix. Assign a TDOA slot and check geometry separately.
2. With right HSD open, try assigning the same inspected contact to a second channel on a compatible pod. Expect DUPLICATE promptly. Try a mode or power change unavailable for that pod and expect BLOCKED. The next valid input should work without a six-second pause.
3. Check that the normal panel and both DDIs stay in sync. A `recovered request=` log entry means the current status poll recovered a missed reply. There should be only one dispatch per action.

To build a separate copy from an existing blue EA-18G player 1-1 and AI 1-2, use the project environment and a new filename.

```powershell
python scripts/build-solo-tdoa-mission.py "Syria Growler Pair TDOA.miz" "Syria Growler Pair TDOA - AI Test.miz" --existing-wingman
```

For two human pilots use two Client slots and the normal adapter without the simulated receiver helper.

## OPERATE flight check

Choose an EA-18G with at least one jammer pod and a compatible mission with per-pod controls. Inspect a contact on right HSD. Check the ID in the left SEL line, then press **left PB5 OPER**. Compare the native panel with the DDI and repeat with the panel hidden.

| Left button | OPERATE action |
| --- | --- |
| PB7 POD | Cycle installed pods. Check station, type, heat and state. |
| PB8 ROLE | Toggle ATTACK and PROTECT in DECEPTION. PROTECT channels are automatic. |
| PB9 MODE | Toggle BARRAGE and DECEPTION in ATTACK. |
| PB3 BAND | Cycle bands supported by this pod. |
| PB10 POWER | Cycle LOW, NORM and HIGH in BARRAGE. DECEPTION shows FIXED. |
| PB20 CH1 / PB17 CH2 | Assign the inspected track to an available ATTACK channel. Check the confirmed ID and status. |
| PB19 CLR | Arm clear for six seconds, then press the channel. Press CLR again to cancel. |
| PB13 TX | Toggle transmission for the whole aircraft. Check heat and lockout. |
| PB5 / PB15 / PB16 | Return to ESM / open ASSIGN / inspect on EMIT. PB16 from EMIT returns to the previous view. |

For HOTAS, use SCS Left and slew past the left edge of ESM MAIN. Center between steps. Depress TDC to activate the highlighted control. Slew past the left edge of OPERATE for ESM or past the right edge for EMIT. Use SCS Right to inspect another HSD contact, then return left to check selection and channel assignments separately. A filtered track may require changing the EMIT filters.

Wait for confirmation between changes. Verify blocked assignments, channel clear, a pod change, both priority directions and TX OFF before finishing. Save the flight log and a screenshot of both DDIs.

## HSD flight check

1. In a connected Growler mission, hide the panel. Verify the right radar buttons work before entering HSD. Open the two pages as above. Check that the radar video, cursor and native labels disappear while the HSD is open. Compare ownship and contacts at 25 NM, N UP and MIN against the panel.
2. Press SCS Right. Confirm the priority diamond, EW + and yellow bars move together. Inspect a track with TDC depress. Verify the left SEL field follows. Transfer left while slewing, center the control and try again. Only one cursor should respond. Transfer to another native format and check its controls. Repeat with the bezel and mouse. Keep HSD open for 30 seconds to capture heartbeats.
3. On the left, press PB16 to verify SEL on EMIT, then PB15 to inspect the same ID on ASSIGN. Choose a tracked emitter that passes the EMIT range and type filters. HSD inspection alone does not assign a focus slot, toggle TX, change a pod or export a waypoint. A plot-only or filtered contact may have no corresponding EMIT selection.
4. Check the views and buttons below using both mouse and hardware. Compare a bearing-only track with a located track. The B prefix indicates bearing only, > marks off-scale contacts, underlining shows active selection and a box indicates inspection. Range rings represent half and full scale. The detail line reports the inspected contact's name, track quality, grid bearing, range when known and TX or jamming state.
5. Check that the plot clears when data is unavailable. Reopen after respawn. With a second pilot, compare FLIGHT scope and peer inspection. Check VR frame time with a busy plot and after returning to stock SA. Keep both logs and a short recording.

| Right HSD buttons | Action |
|---|---|
| PB3 / PB13 | Zoom in / out through 5, 10, 25, 50, 100 and 200 NM |
| PB7 / PB8 | Fit selected contacts / toggle 4× expand on the inspected located emitter |
| PB9 / PB10 | North-up or offset heading-up / cycle declutter |
| PB2 / PB12 | Inspect previous / next plotted contact |
| PB20 / PB4 | Cycle FLIGHT, GLOBAL and OFF / cycle peer info |
| PB19 / PB17 | Toggle native ESM guide / refresh |
| PB6 or PB18 | Return to RDR ATTK. Left PB6 can also close HSD. |

The Hornet guide SA examples on pages 629–634 informed the larger compass and peripheral labels. The centered ring diameter increases by 39%. Full horizontal deflection moves 90 display units per 100 ms, about 0.9 seconds edge to edge. Compare with native SA on the same axis settings. This is a trial rate because the guide gives no numeric speed.

The cockpit uses the native HSD projection and shared display settings. Terrain imagery, map appearance controls and the full panel legends stay in the native window. The DDI uses monochrome strokes and bounded drawing pools. Dense plots can omit lower priority lines and labels. Test the DCS parameter scale, rotation, symbol overlap and performance in flight.

## ESM assignment flight check

1. Use a test mission with two tracked emitters and the existing Growler panel and relay. Choose FOCUS and Q4 on ESM MAIN. Changing a focus slot leaves the collection mode alone.
2. Open EMIT with PB16. Use PB4, PB3 or PB2 to inspect an emitter. Wait for SEL to show a track ID. A bearing without a track ID cannot be assigned.
3. Press **PB15 ASGN → PB7 F1**. Confirm the same ID under FOCUS 1 and in native ESM Setup. PB16 returns to EMIT. Select a different track and repeat with **PB15 → PB8 F2**. Change one slot from the panel and check that the MFD follows. Repeat with the panel hidden.
4. For HOTAS only, use SCS Left, slew right past FOCUS or SYNC, slew vertically and depress TDC on the contact. Slew left to return to ESM. From MAIN slew down past the lower row to ASSIGN. Slew to the desired cell and depress TDC. Center between movements. Slewing above the top row returns to MAIN, and right past the last column goes to EMIT.
5. Check duplicate prevention, changing an occupied slot, a disappearing contact and a contact outside the first four native choices. Confirm CLR clears only the intended slot. Transfer priority during a selection and verify other displays retain native input. Repeat after changing slots in DCS. Test pilot isolation and TDOA with two clients.

| ESM ASSIGN button | Function |
| --- | --- |
| PB7 / PB8 | Assign SEL to focus slot 1 / 2. Selecting a different track replaces the old one. |
| PB3 / PB13 | Assign SEL to TDOA slot 1 / 2. Requires FLIGHT sharing and a fresh observation. |
| PB9 CLR | Arm release for six seconds, then press the desired focus or TDOA slot. Press CLR again to cancel. |
| PB10 WATCH | Toggle the selected emitter family in the custom watchlist. Applies CUSTOM and shows the count out of eight. |
| PB20 TYPE | Cycle ALL, EWR, SAM, SHORAD, SEA, OTHER and CUSTOM collection plans. |
| PB19 SECT | Cycle ALL, FORWARD and SELECTED. SELECTED uses the configured heading. |
| PB17 SHR | Enable FLIGHT sharing. Switching OFF clears TDOA jobs and requires a second press within four seconds. |

Wait for confirmed slot IDs before the next change. The bridge looks through the native four-track choice pages when necessary. This can change the panel dropdown page and close the Events data feed. Reopen Events to resume it. A timeout does not retry the command. Verify current state before trying again. This revision covers ESM Setup and EMIT. Status, job management, Events and Options remain on the existing panel.

## EMIT flight check

1. Set a collection mode and objective in ESM. Wait for confirmation. Press PB16 or slew right from FOCUS or SYNC with left priority. Center between deflections.
2. On EMIT, check three contacts per page against the native EMITTERS list with filter ALL and maximum range. The MFD shares the native category and range filters on the first 100 supplied contacts. PB20 cycles category and PB19 cycles 100, 80, 60, 40 and 20 NM. Slew up above the first contact to select the filter controls, left/right to switch, depress to cycle, then slew down to return. Each row shows name, track ID, quality, bearing and estimated NM. Missing estimates show dashes.
3. Slew up/down across rows and page boundaries. Right advances three contacts. PB7 and PB9 step back and forward by three. TDC depress or PB4 / PB3 / PB2 inspects the top / middle / bottom row. The yellow bars indicate the cursor. The box and SEL header show the panel's inspected emitter. Try another contact from the native panel too.
4. Slew left or press PB16 to return to ESM. Check the same SEL header, mode and objective. Return to EMIT and verify the cursor and selection separately. Repeat with the panel hidden. Watch for blank dynamic lines or overlap on the actual DDI.
5. Check list changes, priority transfer and PB18 exit. When a contact disappears its box should clear, never jump to another emitter. In a two-client test verify each pilot sees their own inspection. Inspection does not assign a focus slot, change a pod, toggle TX or export a waypoint.

## ESM and native controls

| Action | Expected result |
| --- | --- |
| 1. Check stock left TAC, SA and another display. Try the native cursor, STEP and a bezel press. | Stock controls work before entry. If PB13 or normal slew fails, keep the log and roll back. |
| 2. Open the main left SA page, close SA submenus, then press PB4 next to ESM. | The full ESM setup replaces SA. No compass, tracks, menu options or SA cursor remain. The native priority diamond, clock and cautions can remain. |
| 3. Press SCS Left. | The diamond, boxed EW + and two cursor bars should appear together. If SA already has priority these may be present on entry. |
| 4. Slew left/right and up/down. Center after each movement. Press and release TDC depress. | The cursor steps between six fields. One deflection past 35% moves one field. Return below 18% to rearm. Wait for PENDING to clear before the next selection. Check that the box and native panel agree. |
| 5. Try PB7 WIDE, PB8 BAL and PB9 FOCUS. Try PB20 Q3, PB19 Q4 and PB17 SYNC. | PBs select directly. SYNC only refreshes. If TIMEOUT appears, check both settings before making another selection. |
| 6. Try an unused button such as PB11 while ESM is open. Transfer SCS Right, Aft, Forward, then Left. | Unused PBs are consumed. The ESM cursor disappears with left priority. Slew and depress follow the assigned display. Check return to left both centered and during a held input. |
| 7. Press PB18. Repeat with the mouse and physical MFD separately. | First PB18 restores SA. Verify stock MAP, scale, STEP, TDC and menu functions. Check for any underlying changes. With left priority and confirmed airborne state, Undesignate also exits. Nose-wheel steering stays native on the ground. |
| 8. Reopen ESM, change the panel's collection mode and objective and hide the panel. | Both boxes follow automatically. Test a TDC change with the panel hidden, then reopen it and verify. Check right SA and CHKLST. |

The SCS stays on CJS. The custom cursor uses field-to-field movement inside ESM. Native SA motion is continuous outside it. ESM uses the native assigned-display indicator exported by the left display. Loss of the host closes ESM after two missed reads. The pilot can operate the bezel without TDC priority. The FRND identification option takes precedence over ESM at PB4.

## Diagnostics

Save `build/mfd-install.log`, `Logs/dcs.log` from the same flight and a screenshot or brief recording. Search for `GrowlerMFD`.

| Log marker | What to check |
| --- | --- |
| `loader r18`, `left_PBs=20`, `right_PBs=20`, `routed_hotas`, `bypass` | Check the keys and axes groups separately. Counts include unbound rows. SCS stays native. |
| `clickable r18`, `source=mouse`, `source=binding` | The cockpit click path requires the EA-18G identity in clickabledata. If it reports stock, use the physical MFD for testing. Mouse clicks may still perform native actions. |
| `ESM PB4`, `ESM enter`, `+fullscreen`, `+stock_visible` | Check the entry marker and potential SA bleed-through. Symbol exports can be incomplete. Verify visually. |
| `TDC owner=`, `axis`, `ESM slew`, `ESM select`, `ESM blocked` | Input ownership, field movement, confirmed mode/goal and suppressed PBs. Fields 1–3 are WIDE/BAL/FOCUS, 4–6 are Q3/Q4/SYNC. |
| `down`, `up`, `forward`, `ESM exit` | Binding codes 3201–3220 correspond to PB1–20. A forward request records the Lua call. Confirm actual response in DCS. |
| `page.load revision=21 left=SA`, `revision=18 right=RDR`, `motion_scale=`, `HSD marker=`, `ESM heartbeat` | Check the active indicator scale and plotted DDI positions. The RMDI markers can include +tracks, +labels and +strokes when DCS exports their names. Check visually even if names are present. |
| `HSD feed`, `HSD scene`, `HSD display`, `HSD command`, `HSD inspect` | Compare contact and stroke counts with what is drawn. Check that the feed releases on exit. |
| `EW panel r21`, `EW status=` | Check device.load revision=21. Search for `OPER pod=`, `OPER blocked` and `ESM bridge pod_`. Loader and clickable routes report r18. NO LINK means no recent reply. WAIT means no usable state. Mode codes 2/3 are WIDE, 4/5 BALANCED and 6/7 FOCUS, with odd mode codes indicating TX on. |
| `EMIT jet`, `JET dispatch`, `JET result` | Check eligibility, track ID, destination, stop request and completion. |
| `format=`, `EMIT count`, `EMIT scroll`, `EMIT inspect`, `ESM bridge inspect` | Compare the requested ID with the panel inspection and subsequent selected ID. IDs are local to the link. |
| `ESM requested`, `ESM bridge`, `ESM feedback` | 0 linked, 1 pending, 2 blocked, 3 timeout, 4 confirmed, 5 read only, 6 no link, 7 enable FLIGHT, 8 select a tracked contact, 9 duplicate, 10 confirm sharing OFF, 11 band mismatch, 12 stale track, 13 insufficient quality. Goal codes 4 and 5 mean Q3 and Q4. |

Look for `ESM setup=` followed by focus IDs, TDOA IDs, plan, sector, sharing, filter, range and watch count. Compare `ESM bridge esm_focus1=` or `esm_focus2=` with the confirmed track IDs. Save the same flight's log and a screenshot of each format.

## Scope and input routing

The installer patches the CJS files for SA, both bezels, EA-18G input, device registration and nine radar subsets plus the shared client loader, adds a cockpit device and attaches to the existing native panel hook when present. Keep the installed Lua files and backup private. Remove before updating DCS, CJS or the native panel. Multiplayer integrity checks, physical inputs and VR behavior need live verification.

The marked EA-18G profile temporarily routes both DDIs’ PBs, TDC and Undesignate through Lua after DCS resolves the profile. Original bindings, filters and modifiers remain in the profile. CJS receives the original input outside the relevant custom format. The previous fallback for a unique LEFT VPC Throttle MT-50CM3 with Forward 20, Aft 18, Right 17 and SCS depress 16 is retained. It can supply unassigned Left 19, TDC depress 13 and X/Y slew with Y inverted and a 3% dead zone. Existing controller bindings, reserved inputs, ambiguous layouts and unsupported checks block the corresponding additions. Saved Games input profiles stay untouched.

## Rollback

Close DCS and run **uninstall-mfd.bat**. The backup lives in `.growler-mfd-test-backup` inside the Player Module. Removal verifies the saved originals and installed files, restores the shared loader first, restores CJS and removes the added device. If a DCS repair removed the hook, removal preserves the repaired loader. Keep the backup and removal log if verification fails. Confirm normal controls on restart.

## Checkout and explicit paths

For a Git checkout, first preserve any local work. Run these commands on the pilot PC from the project root and confirm both hashes match.

```powershell
git status --short
git fetch origin
git switch MFD-test
git pull --ff-only origin MFD-test
git rev-parse HEAD origin/MFD-test
```

To check explicit paths without writing any cockpit or loader files, use the following command. Replace `check` with `install` or `remove` for those operations.

```powershell
$player = (Read-Host 'CJS Player Module folder').Trim('"')
$client = (Read-Host 'DCS client installation folder').Trim('"')
.\autoinstall.bat mfd-test check "$player" "$client"
```

The supported Player Module folder is marked 2.4.6.260726.RC1 and declares 2.4.5.260726. The installer checks the original files, command definitions, clickable definitions and both input registration locations. A mismatch stops installation.
