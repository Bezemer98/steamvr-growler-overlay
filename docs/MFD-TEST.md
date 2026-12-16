# EA-18G left DDI test

**Revision 4 failed the client focus test.** SCS Left did not activate the HSD cursor and the mouse lock missed PB20. See the [log analysis and F-16 routing comparison](evidence/2026-12-16-mfd-routing.md). The steps below describe expected behavior for diagnosis. The underlying TAC page remains loaded and the grid has local focus only.

![Generated examples of a partial bezel lock with focus off and a successful lock with focus on](../screenshots/mfd/mfd-test.png)

The warning appears only if fewer than 19 mouse click points could be disabled. Click suppression and cursor focus are independent. Regenerate with `python docs/render_native_ui.py --mfd-test --output-dir screenshots/mfd`.

## Prepare the client

If you already installed a previous test, close DCS and run **uninstall-mfd.bat** first. The revision 4 uninstaller recognizes revisions 1–3. Export your DCS control profiles first. Changed device and command IDs can require rebinding even though the row names remain the same. If you have the standalone ZIP, extract it and run **autoinstall-mfd.bat** from the extracted folder. The generic installer is for full checkouts only.

For a Git checkout on the pilot PC, verify a baseline EA-18G slot in a test installation, then close DCS. In PowerShell from the project root, check for local changes and update the test branch. Keep any local work intact.

```powershell
git status --short
git fetch origin
git switch MFD-test
git pull --ff-only origin MFD-test
git rev-parse HEAD origin/MFD-test
```

Confirm both hashes match. Double-click **autoinstall-mfd.bat**. It reuses Python 3.10+ from the native panel or your system and searches client Saved Games profiles and detected DCS installations. Select the active **Player Module** if several are listed. If none are found, enter the full Player Module folder containing `Cockpit\Scripts` and `Input\EA-18G`. Wait for **MFD test install OK**. Running the installer again verifies the installed files.

For a specific location or a read-only check, use the commands below instead.

```powershell
git branch --show-current
$player = (Read-Host 'CJS Player Module folder').Trim('"')
.\autoinstall.bat mfd-test check "$player"
```

Continue only after `check OK`. The check requires the exact five original files from the supplied RC1 package. The folder says 2.4.6.260726.RC1 but the module declares 2.4.5.260726. A mismatch stops the patch. Do not substitute files from another build.

```powershell
.\autoinstall.bat mfd-test install "$player"
```

The optional batch mode backs up five files under `.growler-mfd-test-backup` in the Player Module, appends a device ID and device registration, extends the TAC subset and adds dedicated unassigned inputs to the G keyboard and joystick profiles. It adds `Cockpit/Scripts/GrowlerMfdTest.lua`. The shared cockpit loads the device on E/F too, with the display disabled unless the device identifies the exact EA-18G. The EA-18G input profiles route SCS Left, TDC directions, depress, both axes and the 20 left MDI buttons through the test device. It requests native dispatch when the grid is closed, except for PB2 on TAC. No user binding files are edited.

## Test on desktop first

1. Check the existing **Sensor Control Switch - Left**, **Throttle Designator Controller** buttons and axes, and **Left MDI PB** assignments in EA-18G Controls. Reassign missing entries. Avoid binding the same input to a Growler fallback. In a local test slot, verify the original display controls outside the grid. If input is missing or stuck, stop and uninstall.
2. Open left TAC and press PB2. Expect **PRESS SCS LEFT** and no box. If **BEZEL MAY STILL BE ACTIVE** appears, avoid other bezel clicks and save the log. PB2 is the exit. In a successful lock the remaining 19 mouse points should be inactive and routed left MDI buttons should be ignored.
3. Press SCS Left. Expect **HSD CURSOR ON** and a box on 05. A second press should keep focus. The supplied keyboard defaults are Right Alt + comma for SCS Left, Enter for TDC depress and / for TDC right. Check your profile first.
4. Depress TDC then move right. Expect the ring to stay on 05 and the box to move to 06. For axes, cross 60% and return below 25% before the next step. This test moves by cells. Reverse the axis in the test profile if needed.
5. Exit via PB2. Confirm original left display buttons, SCS and TDC behavior return. Check right DDI, center display, SUPT and slot changes separately. Record the screenshot and filtered logs. Desktop, VR and native dispatch need live validation.

Dedicated **Growler HSD** actions remain available to isolate routing failures. Test Toggle opens or closes the grid. Focus toggles cursor visibility, Step advances one cell, Select places a ring and Back clears the ring or closes the grid. Left, Right, Up, Down and Slew X/Y provide separate test inputs.

## Diagnostics

The launcher overwrites the latest transcript for each operation in `build\mfd-install.log`, `build\mfd-check.log` or `build\mfd-remove.log`. Look for the selected module, Python executable, file hashes, backup steps, verified writes and any rollback. If recording fails, copy the console output. These logs can include usernames and local paths. Redact them before sharing.

After a flight, run this in PowerShell to filter the active client's DCS log.

```powershell
$profileDir = (Read-Host 'Full path to the active DCS Saved Games profile').Trim('"')
Select-String -LiteralPath (Join-Path $profileDir 'Logs\dcs.log') -Pattern 'GrowlerMFD|GrowlerMfdTest|Menu_TAC|device_init'
```

| Log entry | What to check |
| --- | --- |
| `device.load revision=4`, `post_initialize`, `update started` | Expect `aircraft=EA-18G enabled=true`. The two API fields show which functions DCS exposes. |
| `page.load`, `page.ready` | Only the left TAC subset should register the added elements. Verify the actual image on the DDI separately. |
| `SetCommand` or `update PB2` | Look for a down and up pair for the binding, or a change in argument 55 for the bezel button. A read error disables PB2 observation until reload. Try the binding. |
| `checkTac` | Only `marker_found` allows PB2 to toggle. `marker_absent` or `empty` means the left TAC marker was missing. `api_unavailable`, `invalid_index` or `read_failed` means the query could not run successfully. Opening and local actions require a visible marker. Test Toggle can always close an open grid. Display contents are never logged. |
| `toggle`, `update counter`, `release` | Check the method and selected page (1 on, 0 off). The counter logs at one second and every 60 simulated seconds while open. Two consecutive missing markers at 4 Hz close the grid. `release` records device cleanup. |
| `routes loaded=true` | Check available dispatch and clickable APIs. A native dispatch request shows an attempted call. Verify the effect in DCS. |
| `bezel hidden=19/19` | All 19 hide calls completed. Check actual behavior and watch for restore errors on exit. |
| `input method=` | Look for `SCS-left`, `TDC`, `TDC-axisX` and `TDC-axisY`. The dedicated fallback actions log `button`, `axisX` or `axisY`. |

## Remove

Clear the optional bindings, close DCS and double-click **uninstall-mfd.bat** from the same project revision. Alternatively, use the same PowerShell variable as above.

```powershell
.\autoinstall.bat mfd-test remove "$player"
.\autoinstall.bat mfd-test check "$player"
```

Removal verifies the patched files and backups, restores the originals and deletes the added device. If a file changed after installation, preserve the backup folder and inspect the differences before restoring. Remove the test before updating CJS or switching project revisions. Restart and confirm stock left TAC and SUPT behavior.
