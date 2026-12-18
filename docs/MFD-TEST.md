# EA-18G · fullscreen ESM · revision 13

Open **left TAC → SA (PB13) → ESM (PB4)**. PB4 is the second button down the left edge. PB18, the bottom center button, returns to SA.

**This test changes the active Growler mission settings.** The boxes follow confirmed collection mode and analysis objective, even with the native EW panel hidden. TX remains display only. The original TAC menu, checklist and right display retain their stock functions.

![Generated preview of SA entry, ESM without priority and ESM selection](../screenshots/mfd/mfd-test.png)

The preview renders the actual ESM Lua against a simplified background with simulated priority. Check the real display for clipping, extra SA symbols, stuck inputs or double actions.

## Install on the pilot PC

1. Close DCS. Extract the entire ZIP into a writable directory. Use Python 3.10+ and run both MFD launchers as administrator if DCS is protected.
2. Run **uninstall-mfd.bat** first if revision 12 is installed. Wait for `MFD test remove OK`. This package also recognizes revisions 1–6 and 8–11. For JAM revision 7 use its own uninstaller.
3. Run **autoinstall-mfd.bat**. Confirm the active CJS Player Module and DCS client if prompted. Look for `resolved input hook r12`, `ESM sync using existing client hook` and `MFD test install OK`. Keep the backup inside the Player Module.
4. Start with a local EA-18G desktop flight. Use A/G and your existing HOTAS and left MFD bindings. No new actions need binding. The panel and relay must be running with a compatible Growler mission for live values. Offline you can navigate, but changes are blocked.

## Test sequence

| Action | Expected result |
| --- | --- |
| 1. Check stock left TAC, SA and another display. Try the native cursor, STEP and a bezel press. | Stock controls work before entry. If PB13 or normal slew fails, keep the log and roll back. |
| 2. Open the main left SA page, close SA submenus, then press PB4 next to ESM. | The full ESM setup replaces SA. No compass, tracks, menu options or SA cursor remain. The native priority diamond, clock and cautions can remain. |
| 3. Press SCS Left. | The diamond, boxed EW + and two cursor bars should appear together. If SA already has priority these may be present on entry. |
| 4. Slew left/right and up/down. Center after each movement. Press and release TDC depress. | The cursor steps between six fields. One deflection past 35% moves one field. Return below 18% to rearm. Wait for PENDING to clear before the next selection. Check that the box and native panel agree. |
| 5. Try PB7 WIDE, PB8 BAL and PB9 FOCUS. Try PB20 Q3, PB19 Q4 and PB17 SYNC. | PBs select directly. SYNC only refreshes. If TIMEOUT appears, check both settings before making another selection. |
| 6. Try an unused button such as PB6 while ESM is open. Transfer SCS Right, Aft, Forward, then Left. | Unused PBs are consumed. The ESM cursor disappears with left priority. Slew and depress follow the assigned display. Check return to left both centered and during a held input. |
| 7. Press PB18. Repeat with the mouse and physical MFD separately. | First PB18 restores SA. Verify stock MAP, scale, STEP, TDC and menu functions. Check for any underlying changes. With left priority and confirmed airborne state, Undesignate also exits. Nose-wheel steering stays native on the ground. |
| 8. Reopen ESM, change the panel's collection mode and objective and hide the panel. | Both boxes follow automatically. Test a TDC change with the panel hidden, then reopen it and verify. Check right SA and CHKLST. |

The SCS stays on CJS. The custom cursor uses field-to-field movement inside ESM. Native SA motion is continuous outside it. ESM uses the native assigned-display indicator exported by the left display. Loss of the host closes ESM after two missed reads. The pilot can operate the bezel without TDC priority. The FRND identification option takes precedence over ESM at PB4.

## Diagnostics

Save `build/mfd-install.log`, `Logs/dcs.log` from the same flight and a screenshot or brief recording. Search for `GrowlerMFD`.

| Log marker | What to check |
| --- | --- |
| `loader r12`, `left_PBs=20`, `routed_hotas`, `bypass` | Check the keys and axes groups separately. Counts include unbound rows. SCS stays native. |
| `clickable r12`, `source=mouse`, `source=binding` | The cockpit click path requires the EA-18G identity in clickabledata. If it reports stock, use the physical MFD for testing. Mouse clicks may still perform native actions. |
| `ESM PB4`, `ESM enter`, `+fullscreen`, `+stock_visible` | Check the entry marker and potential SA bleed-through. Symbol exports can be incomplete. Verify visually. |
| `ESM priority`, `axis`, `ESM slew`, `ESM select`, `ESM blocked` | Input ownership, field movement, confirmed mode/goal and suppressed PBs. Fields 1–3 are WIDE/BAL/FOCUS, 4–6 are Q3/Q4/SYNC. |
| `down`, `up`, `forward`, `ESM exit` | Binding codes 3201–3220 correspond to PB1–20. A forward request records the Lua call. Confirm actual response in DCS. |
| `EW panel r13`, `EW status=` | Check device.load revision=13. The loader and clickable routes remain r12. NO LINK means no recent reply. WAIT means no usable state. Mode codes 2/3 are WIDE, 4/5 BALANCED and 6/7 FOCUS, with odd mode codes indicating TX on. |
| `ESM requested`, `ESM bridge`, `ESM feedback` | 0 linked, 1 pending, 2 blocked, 3 timeout, 4 confirmed, 5 read only, 6 no link. Goal codes 4 and 5 mean Q3 and Q4. |

## Scope and input routing

The installer patches seven CJS files plus the shared client loader, adds a cockpit device and attaches to the existing native panel hook when present. Keep the installed Lua files and backup private. Remove before updating DCS, CJS or the native panel. Multiplayer integrity checks, physical inputs and VR behavior need live verification.

The marked EA-18G profile temporarily routes left PBs, TDC and Undesignate through Lua after DCS resolves the profile. Original bindings, filters and modifiers remain in the profile. CJS receives the original input outside ESM. The previous fallback for a unique LEFT VPC Throttle MT-50CM3 with Forward 20, Aft 18, Right 17 and SCS depress 16 is retained. It can supply unassigned Left 19, TDC depress 13 and X/Y slew with Y inverted and a 3% dead zone. Existing controller bindings, reserved inputs, ambiguous layouts and unsupported checks block the corresponding additions. Saved Games input profiles stay untouched.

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
