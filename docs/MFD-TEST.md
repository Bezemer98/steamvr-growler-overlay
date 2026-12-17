# EA-18G HSD · native HOTAS test · revision 8

Open **left TAC → SA (PB13)**. The HSD test runs on the CJS SA format. The upper-left HSD box and plus use the same display priority controller as the native diamond. Two short outward ticks inherit the position and visibility of the SA cursor. The other displays keep their usual formats. The old PB2 grid, local focus, selection rings and bezel interception are gone.

The test covers native SCS, TDC, priority transfers and SA pushbuttons. A separate selectable HSD format and the JAM page are outside this build. The native EW panel and mission scripts are unchanged.

![Generated preview of TAC and the left SA display before and after transfer](../screenshots/mfd/mfd-test.png)

The preview uses the new Lua elements with simulated priority and simplified background symbols. Check actual spacing, colors and motion in DCS.

## Install on the pilot PC

1. Close DCS. Extract the complete ZIP to a writable folder or update the MFD-test checkout below. Use Python 3.10+ from the native panel or your system.
2. Remove an existing test first. For revisions 1–6 run **uninstall-mfd.bat** from this package. If JAM revision 7 is installed, use its own uninstaller so it can also undo the panel link. Wait for `MFD test remove OK`.
3. Run **autoinstall-mfd.bat**. Use **Run as administrator** for both launchers if the DCS folder is protected. Select the active CJS **Player Module** and DCS **client** if prompted. Wait for `MFD test install OK`. Running it again verifies the installed files.
4. Start with a local desktop mission in the EA-18G. Keep your normal HOTAS bindings. No new Growler actions need to be assigned.

This opt-in test changes six CJS files, adds a passive Lua device and patches the shared client `Scripts\Input\Loader.lua`. Keep the backup. Remove the test before DCS or CJS updates and before joining servers that require clean files. Multiplayer integrity checks and headset behavior are unverified.

## Flight test

Use the supplied *DCS F/A-18C Hornet Guide*, page 180 for SCS by master mode, page 629 for SA and page 632 for STEP. The simulator determines which formats can accept TDC priority. Start in **A/G** with a TDC-capable format on the right DDI and the AMPCD. Observe the actual native symbols at every step. Pause briefly between changes for logging.

| Action in DCS | What to check |
| --- | --- |
| 1. Check stock SCS and TDC behavior before opening SA. Set priority away from the left DDI. Open left TAC and press SA at PB13. | The regular SA page loads with HSD in the upper left. Plain HSD means no left priority. If CJS assigns the page on entry, the box must already agree with the diamond. |
| 2. Press SCS Left. Slew in both axes, diagonally and at different speeds, then center the control. | The upper-right diamond and boxed **HSD +** appear together. The native cursor and two small ticks move continuously and stop together. Check orientation and drift. |
| 3. Press and release TDC depress on a valid SA interaction. Repeat with the keyboard command if needed. | Compare with normal SA behavior in the same context. Empty space may have no effect. No local selection ring or second action should appear. |
| 4. With a track available, press STEP (PB19), then slew again. | The native STEP rectangle replaces the cursor and ticks. Slewing restores the cursor at the stepped location. |
| 5. Try SCS Right, Left, Aft, Left, Forward, Left. Slew after each change. | Look for priority on the right DDI, left DDI, AMPCD, left DDI, HUD, then left DDI. Watch for a diamond on a display or the HUD dot. The HSD box and plus must clear whenever the left diamond clears. Only the assigned display should respond. |
| 6. Transfer while slewing, center the TDC, then return left. Try a repeat Left and SCS depress. | No stuck slew, duplicate action or local toggle. Repeat and depress retain CJS behavior. |
| 7. Check A/A and NAV, change pages, return to SA and re-enter the aircraft. | CJS retains mode-specific switch behavior. A/A can select acquisition modes. The HSD cue must always agree with actual priority. Stock PBs remain available. No HSD on right SA or AMPCD. |

## Input and logging

All existing rows, modifiers and filters pass through intact. The registration hook checks the marked EA-18G layer after DCS resolves the profile. It can supply missing controls for **one** LEFT VPC Throttle MT-50CM3 with Forward 20, Aft 18, Right 17 and SCS depress 16. The candidates are Left 19, TDC depress 13 and X/Y slew with Y inverted and a 3% dead zone. These are native controls **across the entire EA-18G** while this test is installed. Existing controller assignments, reserved inputs, ambiguous layouts and unsupported checks block the corresponding additions. Saved Games input profiles stay untouched.

Keep `build/mfd-install.log`, the same flight's `Logs/dcs.log` and ideally a short recording showing all displays. Search for `GrowlerMFD` and note the master mode, page and time for each failed transfer.

| Log entry | Meaning |
| --- | --- |
| `loader r8`, `match=`, `binding added`, `binding skipped`, `bypass` | Native assignment counts and decisions. For the six supplied profiles the offline replay produced `keys passthrough=10 added=2` and `axes passthrough=2 added=2`. |
| `device.load revision=8`, `post_initialize`, `indices` | Check EA-18G enablement and the four indicator indices. |
| `markers LMDI=HSD+priority`, `RMDI=diamond`, `AMPCD=diamond`, `HUD=dot` | Names observed in exported indications. DCS may omit shapes, cursor lines or entire indications. A missing marker is inconclusive. Use the actual diamond or dot to judge priority. |
| `animation` | Optional sampled PB13, stick and throttle animations. Short taps can be missed and some models do not animate these arguments. |

The observer polls left indications at 2 Hz when idle and checks the four displays at 5 Hz while HSD is detected. It records changes and a 15-second heartbeat without recording display contents. No sampled value drives the page or sends commands.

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
