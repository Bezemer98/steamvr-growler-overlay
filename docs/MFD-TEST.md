# EA-18G cockpit workflow · V2 DDI · revision 24

On the **left DDI**, select **SUPT → HSI (PB2) → EW (PB1)**. Use the HSI main menu in NAV or A/G. When ACL occupies PB1, use **PB7 EW** between POS/INS and SCL. If UPDT also appears, hold PB7 for about 0.8 seconds to open EW. A short press activates UPDT on release. The small EW marker above TCN indicates the host is loaded.

![Generated HSI entry examples](../screenshots/mfd/hsi-entry.png)

On the **right DDI**, select **RDR ATTK main** (A/A or A/G), then press **left PB6 HSD**. The box around HSD confirms the request. Radar DATA and backup pages cannot host HSD.

The native SA page stays available for Link 16 and MSI. The AMPCD retains its normal navigation formats. PB18 exits EW to left HSI without closing HSD. Right PB6 or PB18 restores radar independently.

**These controls change the live aircraft and mission settings.** Start in a test mission. Wait for confirmation between changes. After TIMEOUT, compare the refreshed state with the panel before issuing another command.

![Generated ESM, JAM and MON alongside the persistent HSD](../screenshots/mfd/mfd-test.png)

The previews use simulated state with the actual Lua indicator, cockpit device, local bridge and tactical projection. Regenerate them with `python docs/render_native_ui.py --mfd-test --output-dir screenshots/mfd`. Live DCS, physical HOTAS, multiplayer and VR checks are pending.

## Fly an engagement

1. **Inspect on HSD.** Press SCS Right, slew continuously and depress TDC on the symbol or its label. Right PB13 and PB12 step through the plot. Check the ID, name, quality and band on the left. Inspection leaves all channel assignments intact. A tracked contact outside the EMIT filters can still be inspected and assigned. Plot-only contacts without a matching target record cannot be assigned.
2. **Build on PB7 ESM.** Press SCS Left. Use PB20 to cycle WIDE, BAL and FOCUS, then PB17 to choose Q3 or Q4. PB4 / PB2 assign F1 / F2. PB12 / PB14 assign TD1 / TD2 with FLIGHT sharing. The central ladder shows current quality and marks the goal. An inspected TDOA job shows Q5. Changing slots leaves collection mode alone.
3. **Attack on PB8 JAM.** Verify the same track. PB4 cycles installed pods. On an attack pod, PB3 cycles band and PB2 cycles BARRAGE / DECEPTION. PB14 changes barrage power. PB12 switches role in DECEPTION. A protection pod shows automatic channel status. PB20 / PB17 assign CH1 / CH2 where available. Check the confirmed track ID. Press **PB13 TX** to start aircraft transmission explicitly. The existing native checks for manual targeting, loadout and lockout still apply.
4. **Maintain on PB9 MON.** A confirmed TX start from JAM opens MON. Entering EW with TX already on also opens MON. Each row shows station, channel, assigned ID or AUTO, heat and the reported effect. PB20 switches between groups of three when necessary. PB4 / PB3 / PB2 inspect the corresponding attack row. A normal REACQ window needs no action. A box marks an issue such as cooling, masking or insufficient quality. For a quality alert, **PB19 ESM** recalls the indicated track and opens ESM after confirmation. Rebuild without clearing its channel, then use PB9 to check recovery.
5. **Stop with PB13 STOP** on any active left page. Changing page or leaving EW does not stop transmission. The waypoint uploader locks inputs except cancellation during a transfer.

On ESM or JAM, **PB19 CLR** arms a six-second release. Press the intended slot or channel to clear it. Press CLR again to cancel. On MON, PB19 only recalls a degraded track.

**HOTAS** follows the native assigned-display diamond. On the left, right or down steps forward and left or up steps back through available controls. Center between deflections. TDC depress activates the option between the bars. PB7 / PB8 / PB9 always select ESM / JAM / MON on the primary pages. The bezel works without priority. A held axis must return to center after transfer. Airborne Undesignate exits the display with priority. Ground nose-wheel steering stays native.

![Generated quality alert, held channel, automatic protection and DATA](../screenshots/mfd/mfd-detail.png)

### DATA and EMIT

**PB10 DATA** groups PB4 threat plan, PB3 sector, PB2 sharing, PB12 watchlist, PB14 emitter category, PB15 list range and PB17 refresh. FLIGHT → OFF clears TDOA jobs and requires a second press within four seconds. WATCH toggles the inspected family in the custom list of up to eight. Slot and watch changes may page through native track choices and close the Events feed. Reopen Events to resume it.

**PB16 EMIT** opens the secondary list from any primary page. PB16 RTN on EMIT or DATA restores the last primary page. EMIT shares the panel filters on the first 100 supplied contacts. PB20 cycles category and PB19 cycles 100, 80, 60, 40 and 20 NM. PB7 / PB9 move by three. PB4 / PB3 / PB2 inspect a row. The box marks the inspected track and bars mark cursor position. Dashes mean the bearing or range estimate is unavailable.

## Install on the pilot PC

1. Close DCS. Extract the entire ZIP into a writable directory. Use Python 3.10+ and run both MFD launchers as administrator if DCS is protected.
2. Run **uninstall-mfd.bat** first if revision 23 is installed. Wait for `MFD test remove OK`. This package also recognizes revisions 1–6 and 8–22. For JAM revision 7 use its own uninstaller.
3. Run **autoinstall-mfd.bat**. Confirm the active CJS Player Module and DCS client if prompted. Look for `resolved input hook r18`, `ESM sync using existing client hook` and `MFD test install OK`. Keep the backup inside the Player Module.
4. Start with a local EA-18G desktop flight. Use A/G and your existing HOTAS and both MFD bindings. No new actions need binding. The panel and relay must be running with a compatible Growler mission for live values. Offline you can navigate, but changes are blocked.

## Waypoint transfer

Verify left HSI, right radar and the panel report r24. The input components remain at r18. This test needs the existing native panel, relay and GrowlerJetExport installed. If EMIT reports JET EXPORT OFFLINE, check the export component and client relay before testing.

![EMIT waypoint buttons and confirmation](../screenshots/mfd/emit-waypoint.png)

1. Press **left PB16 EMIT** from ESM. Inspect a contact using PB4, PB3, PB2 or TDC depress. Verify the name and ID in the header. A track inspected on HSD also works if it is visible in the filtered list.
2. **PB12 WPT** cycles 51–58. Choose a slot you can overwrite. Slot 59 stays reserved. Use a located Q2 or better track no older than 15 seconds and within 100 NM.
3. Press **PB15 SEND F18**. Check the inspected ID and the overwrite prompt. Press **PB15 CONFIRM** again within five seconds. PB14 CANCEL disarms the prompt. Changing track or slot requires a new confirmation.
4. Confirmation closes right HSD for the existing right DDI and UFC uploader. Leave those controls alone until the transfer finishes. **PB14 CANCEL** requests a stop. A stopped transfer may leave a partially entered waypoint.
5. Check the coordinates and elevation on the right WYPT page. ENTERED confirms the input sequence only. No designation occurs. Restore RDR ATTK and press left PB6 to reopen HSD.

With SCS Left, slew vertically through the list or up above the first row for filters. Slew right from the final contact page to WPT, then right for SEND, CANCEL and STOP when transmitting. Slew left from a contact to return. Depress TDC to activate the highlighted option. During transfer, TDC depress on CANCEL requests a stop. No new bindings are needed.

## Dual display regression flight

1. For a one-pilot Syria test, use the separate AI test copy. Fly [EA-18G]1-1 with the existing AI [EA-18G]1-2 active. Check F10 → ESM TEST → Print partner slot usage and the native ESM status. With FLIGHT sharing enabled look for `TDOA partners=1 sharing=FLIGHT sim=true` in the client log. A live partner alone does not establish a timing fix. Assign a TDOA slot and check geometry separately.
2. With right HSD open, try assigning the same inspected contact to a second channel on a compatible pod. Expect DUPLICATE promptly. Check that unavailable controls disappear on a protection pod. The next valid input should work without a six-second pause.
3. Check that the normal panel and both DDIs stay in sync. A `recovered request=` log entry means the current status poll recovered a missed reply. There should be only one dispatch per action.

To build a separate copy from an existing blue EA-18G player 1-1 and AI 1-2, use the project environment and a new filename.

```powershell
python scripts/build-solo-tdoa-mission.py "Syria Growler Pair TDOA.miz" "Syria Growler Pair TDOA - AI Test.miz" --existing-wingman
```

For two human pilots use two Client slots and the normal adapter without the simulated receiver helper.

## Left DDI flight check

1. Check native left SA, Link 16 / MSI, HSI, MODE, VEC, ACL, ILS, right HSI and center navigation. Verify that only left HSI main offers EW. On entry, check for compass or waypoint bleed-through. The native clock, priority diamond and cautions can remain.
2. Repeat the engagement with the panel hidden, then compare the settings and assignments in the panel. Inspect a second emitter on the right while transmitting. Verify the first channel keeps its original ID, the new track appears in the header and TX stays on.
3. Test an occupied focus slot, duplicate assignments, stale tracks, TDOA with and without sharing, and a track outside the first four native choices. Check that clearing affects just the requested slot. Check mode, band, power, protection and lockout with a compatible loadout.
4. Compare JAMMED, REACQ and a real quality loss against the panel. Verify the rebuild shortcut, a missing track, an additional MON page and STOP from each format. Check PB18 and native HSI controls after exit. Repeat using mouse and hardware, after respawn and with two pilots for isolation.

## HSD flight check

Check both NAV and A/G. Right PB3 IN sits above PB2 OUT. Right PB12 NEXT sits above PB13 PREV. PB20 cycles FLIGHT, GLOBAL and OFF. With two connected friendly Growlers, verify the heading triangle and underlined F/ callsign at MIN declutter, then change scope and disconnect the peer. PB4 INFO cycles peer status. The mission supplies up to four same-coalition Growler peers. Use native SA for the full Link 16 picture.

Yellow strokes mark cockpit cursor focus, MON warnings and friendly callsigns where the CJS colour controllers are supported. Verify in the aircraft. Boxes, labels and underlines remain usable in monochrome.

1. In a connected Growler mission, hide the panel. Verify the right radar buttons work before entering HSD. Open the two pages as above. Check that the radar video, cursor and native labels disappear while the HSD is open. Compare ownship and contacts at 25 NM, N UP and MIN against the panel.
2. Press SCS Right. Confirm the priority diamond, EW + and yellow bars move together. Inspect a track with TDC depress. Verify the left header follows. Transfer left while slewing, center the control and try again. Only one cursor should respond. Transfer to another native format and check its controls. Repeat with the bezel and mouse. Keep HSD open for 30 seconds to capture heartbeats.
3. Switch between PB7, PB8 and PB9. The right plot and selection should persist through all three phases. Check that a filtered track can still be inspected from HSD. Verify that SEND F18 remains subject to EMIT filters.
4. Check the views and buttons below using both mouse and hardware. Compare a bearing-only track with a located track. The B prefix indicates bearing only, > marks off-scale contacts, underlining shows active selection and a box indicates inspection. Range rings represent half and full scale. The detail line reports the inspected contact's name, track quality, grid bearing, range when known and TX or jamming state.
5. Check that the plot clears when data is unavailable. Reopen after respawn. With a second pilot, compare FLIGHT scope and peer inspection. Check VR frame time with a busy plot and after returning to stock HSI. Keep both logs and a short recording.

| Right HSD buttons | Action |
|---|---|
| PB3 / PB2 | Zoom in / out through 5, 10, 25, 50, 100 and 200 NM |
| PB7 / PB8 | Fit selected contacts / toggle 4× expand on the inspected located emitter |
| PB9 / PB10 | North-up or offset heading-up / cycle declutter |
| PB13 / PB12 | Inspect previous / next plotted contact |
| PB20 / PB4 | Cycle FLIGHT, GLOBAL and OFF / cycle peer info |
| PB19 / PB17 | Toggle native ESM guide / refresh |
| PB6 or PB18 | Return to RDR ATTK. Left PB6 can also close HSD. |

The Hornet guide SA examples on pages 629–634 informed the larger compass and peripheral labels. The centered ring diameter increases by 39%. Full horizontal deflection moves 90 display units per 100 ms, about 0.9 seconds edge to edge. Compare with native SA on the same axis settings. This is a trial rate because the guide gives no numeric speed.

The cockpit uses the native HSD projection and shared display settings. Terrain imagery, map appearance controls and the full panel legends stay in the native window. The DDI uses monochrome strokes and bounded drawing pools. Dense plots can omit lower priority lines and labels. Test the DCS parameter scale, rotation, symbol overlap and performance in flight.

## Diagnostics

Save `build/mfd-install.log`, `Logs/dcs.log` from the same flight and a screenshot or brief recording. Search for `GrowlerMFD`.

| Log marker | What to check |
| --- | --- |
| `loader r18`, `left_PBs=20`, `right_PBs=20`, `routed_hotas`, `bypass` | Check the keys and axes groups separately. Counts include unbound rows. SCS stays native. |
| `clickable r18`, `source=mouse`, `source=binding` | The cockpit click path requires the EA-18G identity in clickabledata. If it reports stock, use the physical MFD for testing. Mouse clicks may still perform native actions. |
| `ESM PB1`, `ESM enter`, `+fullscreen`, `+stock_visible` | Check the entry marker and potential HSI bleed-through. Symbol exports can be incomplete. Verify visually. |
| `TDC owner=`, `axis`, `ESM slew`, `ESM select`, `ESM blocked` | Input ownership, field movement, confirmed mode/goal and suppressed PBs. Slew logs use button numbers. Request logs use [bridge fields](protocol.md#optional-dual-ddi-test-r22). |
| `down`, `up`, `forward`, `ESM exit` | Binding codes 3201–3220 correspond to PB1–20. A forward request records the Lua call. Confirm actual response in DCS. |
| `page.load revision=24 left=HSI`, `revision=24 right=RDR`, `motion_scale=`, `HSD marker=`, `ESM heartbeat` | Check the active indicator scale and plotted DDI positions. The RMDI markers can include +tracks, +labels and +strokes when DCS exports their names. Check visually even if names are present. |
| `HSD feed`, `HSD scene`, `HSD display`, `HSD command`, `HSD inspect` | Compare contact and stroke counts with what is drawn. Check that the feed releases on exit. |
| `EW panel r24`, `EW status=` | Check device.load revision=24. Search for `JAM pod=`, `OPER blocked` and `ESM bridge pod_`. Loader and clickable routes report r18. NO LINK means no recent reply. WAIT means no usable state. Mode codes 2/3 are WIDE, 4/5 BALANCED and 6/7 FOCUS, with odd mode codes indicating TX on. |
| `EMIT jet`, `JET dispatch`, `JET result` | Check eligibility, track ID, destination, stop request and completion. |
| `format=`, `EMIT count`, `EMIT scroll`, `EMIT inspect`, `ESM bridge inspect` | Compare the requested ID with the panel inspection and subsequent selected ID. IDs are local to the link. |
| `ESM requested`, `ESM bridge`, `ESM feedback` | 0 linked, 1 pending, 2 blocked, 3 timeout, 4 confirmed, 5 read only, 6 no link, 7 enable FLIGHT, 8 select a tracked contact, 9 duplicate, 10 confirm sharing OFF, 11 band mismatch, 12 stale track, 13 insufficient quality. Goal codes 4 and 5 mean Q3 and Q4. |

Look for `ESM setup=` followed by focus IDs, TDOA IDs, plan, sector, sharing, filter, range and watch count. Compare `ESM bridge esm_focus1=` or `esm_focus2=` with the confirmed track IDs. Save the same flight's log and a screenshot of each format.

## Scope and input routing

The installer patches the CJS files for HSI main and its common symbols, both bezels, EA-18G input, device registration and nine radar subsets plus the shared client loader, adds a cockpit device and attaches to the existing native panel hook when present. Keep the installed Lua files and backup private. Remove before updating DCS, CJS or the native panel. Multiplayer integrity checks, physical inputs and VR behavior need live verification.

The marked EA-18G profile temporarily routes both DDIs’ PBs, TDC and Undesignate through Lua after DCS resolves the profile. Original bindings, filters and modifiers remain in the profile. CJS receives the original input outside the relevant custom format. The previous fallback for a unique LEFT VPC Throttle MT-50CM3 with Forward 20, Aft 18, Right 17 and SCS depress 16 is retained. It can supply unassigned Left 19, TDC depress 13 and X/Y slew with Y inverted and a 3% dead zone. Existing controller bindings, reserved inputs, ambiguous layouts and unsupported checks block the corresponding additions. Saved Games input profiles stay untouched.

## Rollback

Close DCS and run **uninstall-mfd.bat**. The backup lives in `.growler-mfd-test-backup` inside the Player Module. Removal verifies the saved originals and installed files, restores the shared loader first, restores CJS and removes the added device. If a DCS repair removed the hook, removal preserves the repaired loader. Keep the backup and removal log if verification fails. Confirm normal controls on restart.

## Checkout and explicit paths

For a Git checkout, first preserve any local work. Run these commands on the pilot PC from the project root and confirm both hashes match.

```powershell
git status --short
git fetch origin
git switch V2-DDI
git pull --ff-only origin V2-DDI
git rev-parse HEAD origin/V2-DDI
```

To check explicit paths without writing any cockpit or loader files, use the following command. Replace `check` with `install` or `remove` for those operations.

```powershell
$player = (Read-Host 'CJS Player Module folder').Trim('"')
$client = (Read-Host 'DCS client installation folder').Trim('"')
.\autoinstall.bat mfd-test check "$player" "$client"
```

The supported Player Module folder is marked 2.4.6.260726.RC1 and declares 2.4.5.260726. The installer checks the original files, command definitions, clickable definitions and both input registration locations. A mismatch stops installation.
