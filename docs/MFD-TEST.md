# EA-18G HSD input test · revision 6

This test checks whether **existing EA-18G HOTAS assignments** can control the grid on the left DDI. SCS Left gives the grid local cursor focus. The TAC page stays underneath. Native aircraft SOI and other HSD pages are outside this test.

**Run this on the DCS client in a local desktop mission first.** The installer changes the CJS Player Module and the client's shared `Scripts\Input\Loader.lua`. Keep the backup and remove the test before updating DCS, updating CJS or joining a server that requires clean files. Multiplayer integrity checks and VR behavior are unverified.

## Install on the pilot PC

1. Close DCS. Extract the complete test ZIP into a short, writable folder, or update your `MFD-test` checkout as described below. Use Python 3.10+ from the native panel or your system.
2. If a previous test is installed, run **uninstall-mfd.bat** first. This build recognizes revisions 1–5. Wait for `MFD test remove OK`.
3. Run **autoinstall-mfd.bat**. If the client installation is protected by Windows, run both launchers as administrator. Use the MFD launchers in the standalone ZIP. The generic client setup requires the full checkout.
4. Check the detected CJS **Player Module** and DCS **client installation**. If prompted, select the module containing `Cockpit\Scripts` and `Input\EA-18G`, then the DCS folder containing `bin` and `Scripts`. Wait for `MFD test install OK`. Running the installer again verifies the installed files.

Leave your normal control assignments and the optional **Growler HSD** actions alone. The installer does not edit Saved Games control profiles. Keep a separate copy of your working profiles before saving any changes in DCS Controls.

## What this build tries

The loader checks for a single **LEFT VPC Throttle MT-50CM3** with Sensor Control Switch Forward on 20, Aft on 18, Right on 17 and Depress on 16. With this layout it can temporarily test four otherwise unused inputs. **Button 19 for Left is inferred from the gap in the sequence.** The CJS throttle template suggests button 13 for TDC depress and X/Y for horizontal and vertical slew, with Y inverted. Physical assignments need confirmation.

An existing non-keyboard binding takes priority. An occupied input, a modifier or a UI assignment also blocks the corresponding test input. The extra actions only operate the open grid and never forward to stock pages. They do not appear in DCS Controls or restore missing native assignments.

## Test in an EA-18G slot

| Step | Expected result |
| --- | --- |
| 1. Check SCS Left and the TDC on a stock cursor page such as SA. | Compare with your baseline. Stop and uninstall if the test breaks a working control. |
| 2. Open the **left TAC** menu and click **HSD** at PB2. | **PRESS SCS LEFT** appears with no box. |
| 3. Center the TDC, then press and release **SCS Left**. | **HSD CURSOR ON** appears with a box on **05**. Another press keeps focus. |
| 4. Press and release **TDC depress**. Slew right, then center the TDC. | The ring stays on **05** and the box moves to **06**. |
| 5. Try left, up and down, centering after each movement. | Each direction moves one cell within the grid. A digital TDC press also moves one cell. |
| 6. Click **TAC** at PB2 to exit. Repeat the stock page check. | TAC labels return and normal SCS and TDC behavior resumes. |

**If the grid stays on PRESS SCS LEFT**, try **Right Alt + comma** while the grid is open. If a box appears, press **Enter**, then **/**. These are the CJS default keyboard commands for focus, select and right. Note which inputs worked and which did not. Keep the same session log for both attempts.

The grid uses the axis value after DCS applies your tuning. Move to at least 35% and return below 18% to arm another step. If a direction is reversed, record the direction and keep your profile unchanged for diagnosis.

PB2 remains available as the exit. The test tries to hide the other 19 left bezel mouse points. **BEZEL MAY STILL BE ACTIVE** means at least one hide call failed. Hardware MDI buttons keep their stock actions, so avoid other bezel buttons while testing. A successful hide log alone cannot prove mouse isolation in DCS.

![Generated preview of the waiting state with a bezel warning and the expected selection on 05 with cursor on 06](../screenshots/mfd/mfd-test.png)

The preview is generated with `python docs/render_native_ui.py --mfd-test --output-dir screenshots/mfd`. It illustrates the expected states, without a live client capture.

## Collect diagnostics

Save **build\mfd-install.log** from the extracted folder and **Logs\dcs.log** from the active Saved Games profile before restarting DCS. Include a left DDI screenshot, the attempted sequence and whether the stock page worked before and after the test. The launcher overwrites `build\mfd-<operation>.log` on the next run of the same operation. Redact personal paths before sharing.

```powershell
$profileDir = (Read-Host 'Full path to the active DCS Saved Games profile').Trim('"')
Select-String -LiteralPath (Join-Path $profileDir 'Logs\dcs.log') -Pattern 'GrowlerMFD|GrowlerMfdTest|Menu_TAC|device_init|Input[\\/]Loader\.lua'
```

| Look for | What it tells you |
| --- | --- |
| `loader r6` with `keys routed=6` and `axes routed=2` | DCS reached the hook and matched the expected command rows. These totals count actions, including unbound ones. |
| `match=SCS-left`, `match=TDC-depress`, `match=TDC-X` and `match=TDC-Y` | Check `keyboard=` and `nonkeyboard=` for separate counts of valid assignments. `bypass reason=` means that group stayed native. |
| `probe candidate`, `probe skipped` and `probes=` | The loader reports which extra inputs it offered to DCS and why any were skipped. A candidate still needs a matching receive event. |
| `rx code=3111`, `3116`, `3117`, `3118` | The grid device received temporary VPC Left, TDC depress, X or Y respectively. Look for `method=probe-SCS-left HSD focus=1` after the press. Centered axes can increase the overall receive count even without a switch press. |
| `device.load revision=6`, `routes loaded=true`, `aircraft=EA-18G enabled=true`, `page.ready` | The device initialized and the left TAC elements registered. |
| `update PB2`, `marker_found`, `bezel hidden=19/19`, `toggle method=PB2 page=1` | PB2 reached the page and the device attempted mouse isolation. A failed hide names the button and connector. |
| `rx code=3101` and `input method=SCS-left HSD focus=1 cursor=5` | The switch reached the device and focus was granted. The first receive line records focus **before** processing the command. |
| `rx code=3106`, `3107`, `3108` or `3102` through `3105` | TDC depress, X, Y or digital directions reached the device. Look for `cursor=6 selected=5` after moving right. Axis logs record threshold transitions to avoid logging every frame. |
| `input ignored focus=0`, `marker_absent`, `watch left TAC marker lost` | A command arrived before focus, the display check failed, or the grid closed. The periodic `update counter` includes focus, cursor, selection and received event count. |
| `native dispatch requested` or `route failed` | DCS was asked to forward a control while the grid was closed, or the call failed. Confirm the result on a stock page. |

## Remove or recover

Close DCS and run **uninstall-mfd.bat**. The backup lives in `.growler-mfd-test-backup` inside the Player Module. Removal verifies the saved originals and installed files, restores the shared loader first, restores five CJS files and removes the added device. If a DCS repair already removed the hook, removal preserves the repaired loader. If verification fails, keep the backup and the removal log for inspection. Confirm stock controls after restarting.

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

## Test evidence

Revision 4 replaced command IDs in the default profiles too early. Revision 5 uses the PoBIT approach of routing **after** DCS resolves the pilot's bindings. It changes temporary registration rows only for a marked EA-18G profile. The original control IDs, modifiers and axis filters remain available to the profile system. The other aircraft layers pass through. The test includes no PoBIT binaries or third-party loader files.

With the six supplied client profiles the offline replay reproduced the revision 5 counts, then revision 6 accepted simulated events for the four candidate inputs. SCS Left focused the grid, TDC depress selected 05 and horizontal slew moved the box to 06. The same sequence worked via the CJS keyboard defaults. Delivery from a physical HOTAS and native forwarding still need a live DCS check.
