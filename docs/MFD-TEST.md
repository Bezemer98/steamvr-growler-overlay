# EA-18G HSD · checklist HOTAS test · revision 9

Open **left SUPT → CHKLST (PB11)**. Revision 9 appends test indicators to the normal checklist on the EA-18G left display. The original TAC menu and SA page stay untouched. The stock checklist has no cursor. This test checks whether CJS allows native priority and exposes SA cursor coordinates on that format. It never simulates focus or slew.

![Simulated checklist states](../screenshots/mfd/mfd-test.png)

## Install on the client

1. Close DCS. Extract the full ZIP or update the MFD-test checkout below. Use Python 3.10+ and run both launchers as administrator if DCS is protected.
2. With revision 8 installed, run **uninstall-mfd.bat** from this package first. Wait for `MFD test remove OK`. This restores the original SA and TAC files. For JAM revision 7 use its own uninstaller. Revisions 1–6 are also recognized.
3. Run **autoinstall-mfd.bat**. Confirm the active CJS Player Module and DCS client if prompted. Wait for `MFD test install OK`. Keep the backup inside the Player Module.

This opt-in build keeps revision 8 input handling, including the shared client loader patch. It changes five CJS files and adds a passive Lua device. Use a local desktop mission first. Multiplayer integrity checks and headset behavior are unverified.

## Flight test

1. In an EA-18G in A/G, check normal left TAC and SA. The extra HSD labels, box and cursor ticks should be gone. Confirm SCS and TDC behavior on SA as a baseline.
2. Give the right DDI priority. Open left **SUPT → CHKLST**. Look for HSD TEST above the checklist.
3. Press SCS Left and pause. If CJS grants priority, expect a box around HSD TEST, TDC text and a diamond. If nothing changes or the format changes, record that result.
4. Slew both axes. Note whether two cursor bars appear and whether they move and stop correctly. A stationary cursor or priority without a cursor is a useful result. TDC depress remains native and has no custom checklist action.
5. Transfer right, aft and forward, returning left between tests. The box, TDC label, diamond and cursor should disappear on loss of priority. Recheck SA and the right checklist.

Save `build/mfd-install.log`, the flight's `Logs/dcs.log` and ideally a short recording. Search for `GrowlerMFD`, `revision=9`, `LMDI=HSD`, `+priority`, `+diamond` and `+cursor`. The latter two identify test shapes. Only a visual check confirms movement. Missing exports are inconclusive. The log also samples PB11 and the other displays during the test.

## Inputs and removal

All existing rows, modifiers and filters pass through intact. The registration hook checks the marked EA-18G layer after DCS resolves the profile. It can supply missing controls for **one** LEFT VPC Throttle MT-50CM3 with Forward 20, Aft 18, Right 17 and SCS depress 16. The candidates are Left 19, TDC depress 13 and X/Y slew with Y inverted and a 3% dead zone. These are native controls **across the entire EA-18G** while this test is installed. Existing controller assignments, reserved inputs, ambiguous layouts and unsupported checks block the corresponding additions. Saved Games input profiles stay untouched.

The unchanged input hook still reports `loader r8` when its logs are available. No rebinding is required.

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
