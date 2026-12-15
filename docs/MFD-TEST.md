# EA-18G left DDI test

This is a local cockpit display experiment for the CJS Player Module on branch `MFD-test`. It adds an HSD label beside left TAC pushbutton 2 and a switchable test pattern. The rings and elapsed simulation seconds are generated inside the cockpit. No mission script, server, relay or F-16 installation is required. The existing native panel stays available.

![Generated preview of the added elements with the pattern off and on](../screenshots/mfd/mfd-test.png)

The preview omits the stock TAC labels and bezel. Check their clearance in DCS. To regenerate with PySide6 and lupa, run `python docs/render_native_ui.py --mfd-test --output-dir screenshots/mfd`.

## Prepare the client

On the pilot PC, verify a baseline EA-18G slot in a test installation, then close DCS. In PowerShell from the project root, check for local changes and update the test branch. Keep any local work intact.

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

The optional batch mode backs up five files under `.growler-mfd-test-backup` in the Player Module, appends a device ID and device registration, extends the TAC subset and adds an unassigned action to the G keyboard and joystick profiles. It adds `Cockpit/Scripts/GrowlerMfdTest.lua`. The shared cockpit loads the device on E/F too, with the display disabled unless the device identifies the exact EA-18G. Stock clickables and existing bindings are unchanged.

## Test on desktop first

1. Start DCS. In Controls, select **E/A-18G Growler** and search for **Growler HSD Test Toggle** under Growler. Assign a spare key or joystick button. Avoid bindings that also send PB2.
2. Fly a powered EA-18G in a local mission. Use left MENU (PB18) to reach TAC. Look for **HSD** beside PB2, second from the bottom on the left edge. Check that the right DDI and center AMPCD have no added label.
3. Use the assigned action. Expect **EA-18G HSD TEST**, two rings, a center cross and a seconds counter. Let the counter advance, then toggle again. The plot should disappear. Reopening starts at zero.
4. Separately click left PB2 on TAC, holding for about a quarter second. One press should toggle once. Release and repeat to close. This experimental path samples the button at 20 Hz and requires DCS to expose the named TAC element through `list_indication`. The stock device receives its normal click. If only the binding works, record that separately. Stop if PB2 invokes an unexpected stock action.
5. Switch to SUPT. The added elements must disappear and PB2 should still open HSI. The test selection persists when TAC is hidden, so returning to TAC can show the running counter. Toggle off before slot changes. Check re-entry, power cycling, and an E/F slot for unintended labels. After desktop success, check VR readability and bezel alignment on the VR PC.
6. If anything fails, record the aircraft, CJS and DCS versions, screen, input method and a screenshot. Check the active profile's `Logs/dcs.log` for `GrowlerMfdTest`, `Menu_TAC`, `device_init` or Lua errors. A working counter proves local rendering only. Multiplayer, simultaneous pages and live Growler data remain separate tests.

## Diagnostics

If you installed the earlier probe from `14342f3`, close DCS and run `uninstall-mfd.bat` before installing this version. The uninstaller recognizes both versions.

The launcher overwrites the latest transcript for each operation in `build\mfd-install.log`, `build\mfd-check.log` or `build\mfd-remove.log`. Look for the selected module, Python executable, file hashes, backup steps, verified writes and any rollback. If recording fails, copy the console output. These logs can include usernames and local paths. Redact them before sharing.

After a flight, run this in PowerShell to filter the active client's DCS log.

```powershell
$profileDir = (Read-Host 'Full path to the active DCS Saved Games profile').Trim('"')
Select-String -LiteralPath (Join-Path $profileDir 'Logs\dcs.log') -Pattern 'GrowlerMFD|GrowlerMfdTest|Menu_TAC|device_init'
```

| Log entry | What to check |
| --- | --- |
| `device.load revision=2`, `post_initialize`, `update started` | Expect `aircraft=EA-18G enabled=true`. The two API fields show which functions DCS exposes. |
| `page.load`, `page.ready` | Only the left TAC subset should register the added elements. Verify the actual image on the DDI separately. |
| `SetCommand` or `update PB2` | Look for a down and up pair for the binding, or a change in argument 55 for the bezel button. A read error disables PB2 observation until reload. Try the binding. |
| `checkTac` | Only `marker_found` allows PB2 to toggle. `marker_absent` or `empty` means the left TAC marker was missing. `api_unavailable`, `invalid_index` or `read_failed` means the query could not run successfully. The binding can toggle in all cases. Display contents are never logged. |
| `toggle`, `update counter`, `release` | Check the method and selected page (1 on, 0 off). The counter logs at one second and every 60 simulated seconds while selected, even if TAC is hidden. `release` records device cleanup. |

## Remove

Clear the optional binding, close DCS and double-click **uninstall-mfd.bat** from the same project revision. Alternatively, use the same PowerShell variable as above.

```powershell
.\autoinstall.bat mfd-test remove "$player"
.\autoinstall.bat mfd-test check "$player"
```

Removal verifies the patched files and backups, restores the originals and deletes the added device. If a file changed after installation, preserve the backup folder and inspect the differences before restoring. Remove the test before updating CJS or switching project revisions. Restart and confirm stock left TAC and SUPT behavior.
