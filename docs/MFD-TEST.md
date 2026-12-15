# EA-18G left DDI test

Revision 3 tests a fullscreen input grid inside the CJS left TAC subset. It hides the stock TAC menu labels locally while open. The underlying aircraft page and stock bezel actions are still active. Use only PB2 and the dedicated Growler bindings during the test. The mission, server, native panel and aircraft systems are unchanged.

![Generated preview of the added elements with the pattern off and on](../screenshots/mfd/mfd-test.png)

The preview omits the stock TAC labels and bezel. Check their clearance in DCS. To regenerate with PySide6 and lupa, run `python docs/render_native_ui.py --mfd-test --output-dir screenshots/mfd`.

## Prepare the client

If you already installed a previous test, close DCS and run **uninstall-mfd.bat** first. The revision 3 uninstaller recognizes both earlier builds. If you have the standalone ZIP, extract it and run **autoinstall-mfd.bat** from the extracted folder. The generic installer is for full checkouts only.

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

The optional batch mode backs up five files under `.growler-mfd-test-backup` in the Player Module, appends a device ID and device registration, extends the TAC subset and adds dedicated unassigned inputs to the G keyboard and joystick profiles. It adds `Cockpit/Scripts/GrowlerMfdTest.lua`. The shared cockpit loads the device on E/F too, with the display disabled unless the device identifies the exact EA-18G. Stock clickables and existing bindings are unchanged.

## Test on desktop first

In DCS Controls select **E/A-18G Growler**. Search for **Growler HSD**. Bind spare controls without duplicate stock actions. These actions are local to the test device. They do not redirect the stock TDC or sensor switch.

| Growler HSD action | Test |
|---|---|
| Test Toggle | Open from left TAC or exit the grid. PB2 also works. |
| Step | Advance once, wrapping from 09 to 01. |
| Select | Ring the current cell. Moving the box leaves the ring in place. |
| Back | Clear a ring. With no ring, return to TAC. |
| Focus | Toggle movement and selection. Back and exit remain available. |
| Left, Right, Up, Down | Move one cell per hat press. |
| Slew X, Slew Y | Optional joystick axes under Axis Commands. Move past 60% then center below 25% before moving again. Positive X goes right, positive Y goes up. Invert in DCS if necessary. |

1. Enter a powered EA-18G in a local test flight. Open left TAC and check the HSD label at PB2. Check that the right display and AMPCD remain unchanged.
2. Press PB2. Expect **HSD / HOTAS TEST**, **FOCUS ON**, a box on 05 and no stock TAC menu labels. Record any common symbols still visible. If the grid immediately closes, check the marker logs below.
3. Press Select then Step. Expect a ring on 05 and a box on 06, as in the preview. Holding Step should only advance once. Test each hat direction and both axes separately.
4. Toggle Focus off. Movement and Select should have no effect. Turn it back on. Press Back twice to clear selection and restore the stock menu. Check PB2 and the dedicated toggle independently.
5. Check normal TAC and SUPT behavior after exit. Verify no HSD appears in E/F slots. Record DCS and CJS versions, screenshot, bindings tested and filtered log lines. VR readability and physical HOTAS routing require client testing.

## Diagnostics

The launcher overwrites the latest transcript for each operation in `build\mfd-install.log`, `build\mfd-check.log` or `build\mfd-remove.log`. Look for the selected module, Python executable, file hashes, backup steps, verified writes and any rollback. If recording fails, copy the console output. These logs can include usernames and local paths. Redact them before sharing.

After a flight, run this in PowerShell to filter the active client's DCS log.

```powershell
$profileDir = (Read-Host 'Full path to the active DCS Saved Games profile').Trim('"')
Select-String -LiteralPath (Join-Path $profileDir 'Logs\dcs.log') -Pattern 'GrowlerMFD|GrowlerMfdTest|Menu_TAC|device_init'
```

| Log entry | What to check |
| --- | --- |
| `device.load revision=3`, `post_initialize`, `update started` | Expect `aircraft=EA-18G enabled=true`. The two API fields show which functions DCS exposes. |
| `page.load`, `page.ready` | Only the left TAC subset should register the added elements. Verify the actual image on the DDI separately. |
| `SetCommand` or `update PB2` | Look for a down and up pair for the binding, or a change in argument 55 for the bezel button. A read error disables PB2 observation until reload. Try the binding. |
| `checkTac` | Only `marker_found` allows PB2 to toggle. `marker_absent` or `empty` means the left TAC marker was missing. `api_unavailable`, `invalid_index` or `read_failed` means the query could not run successfully. Opening and local actions require a visible marker. Test Toggle can always close an open grid. Display contents are never logged. |
| `toggle`, `update counter`, `release` | Check the method and selected page (1 on, 0 off). The counter logs at one second and every 60 simulated seconds while open. Two consecutive missing markers at 4 Hz close the grid. `release` records device cleanup. |
| `input method=` | Look for `button`, `axisX` or `axisY`, the action, focus, cursor and selection. Zero selection means no ring. |

## Remove

Clear the optional bindings, close DCS and double-click **uninstall-mfd.bat** from the same project revision. Alternatively, use the same PowerShell variable as above.

```powershell
.\autoinstall.bat mfd-test remove "$player"
.\autoinstall.bat mfd-test check "$player"
```

Removal verifies the patched files and backups, restores the originals and deletes the added device. If a file changed after installation, preserve the backup folder and inspect the differences before restoring. Remove the test before updating CJS or switching project revisions. Restart and confirm stock left TAC and SUPT behavior.
