# EA-18G · SA with native EW status · revision 11

Open **left TAC → SA (PB13)**. The original CHKLST and TAC pages are untouched. Native SA still owns the cursor, priority and pushbuttons. The new read-only Lua link mirrors the existing panel's collection mode and transmit status, including while the panel is hidden. No command, target or aircraft identifier crosses this link.

![Generated preview of simulated EW states over a simplified SA background](../screenshots/mfd/mfd-test.png)

## Client test

1. Close DCS and extract the whole ZIP. Use Python 3.10+ and run the launchers as administrator if DCS is protected.
2. Run **uninstall-mfd.bat** first for revision 10, 9 or 8. Wait for removal to complete. For JAM revision 7 use its own uninstaller.
3. Ensure the normal native panel and relay are installed in the active client profile. Run **autoinstall-mfd.bat** and check for `Read-only EW display using existing client hook` and `MFD test install OK`. With no compatible installed panel the link cannot work.
4. Start your usual Growler mission and relay. In the EA-18G check stock CHKLST, then open left SA. Compare the lower status line with the native panel (Ctrl+Shift+J). Change collection mode in the panel, hide it, and confirm the new mode remains on SA. Check TX against the panel. SA cannot change these settings in this test.
5. In A/G try SCS Left, Right, Aft, Forward and Left. The EW box and plus should follow the left priority diamond. Check slew, TDC depress and STEP where available. Cursor ticks should follow the stock cursor. Check for overlap with map symbols. Right SA should remain unchanged.

**EW NO LINK** means no recent local answer. **EW WAIT** means the panel answered without current usable data. Keep `build/mfd-install.log` and the same session's `Logs/dcs.log`. Search for `GrowlerMFD`, `revision=11`, `EW panel r11`, `EW unavailable stage=`, `EW status=` and `markers`. Code 0 means no link, 1 means waiting, 2/3 are WIDE, 4/5 BALANCED and 6/7 FOCUS. Even mode codes mean TX off.

This opt-in test patches the client input loader, five CJS files and the existing profile's panel hook, adding a cockpit device. Both installed Lua scripts receive matching local link settings at install time. Keep the installed Lua files and backup private. No runtime link file is needed. Remove before updating DCS, CJS or the native panel. Multiplayer integrity checks, cockpit LuaSocket access and VR behavior need live verification.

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
