# EA-18G input delivery on 16 December 2026

## Client observation

The supplied DCS 2.9.33.31054 MT log shows revision 5 of the EA-18G loader, Lua device and left TAC page. The tester reported using the installer fix from `15959d0`. The embedded revision marker cannot identify a Git commit. All times below are as recorded in the log.

| Time | Observation |
| --- | --- |
| 19:44:22 | The hook matched six button actions, each with one valid combination. Both TDC axis actions had zero combinations. Device initialization reported EA-18G enabled. |
| 19:45:12 | PB2 opened the grid. The TAC marker was present and all 19 mouse hide calls completed. |
| 19:45:26 | PB2 closed and reopened the grid. The device still reported zero input events. |
| 19:46:26 | The grid had stayed open for 60 seconds with focus off, cursor at 05 and zero events. |

The tester reported repeated Left attempts and working assignments on other displays. PB2 uses a draw argument, so it can work even when no HOTAS events reach the Lua device. There was no received Left command for the focus check to reject.

## Profile comparison

The six device files contained 200 named entries. Searching the full names and command hashes found **Sensor Control Switch** Fwd, Aft, Right and Depress on the left throttle. The corresponding button numbers were 20, 18, 17 and 16. No entry specified Sensor Control Switch Left, Throttle Designator Controller depress or either TDC slew axis. No saved revision 4 equivalents were present. The files are differences from defaults. They do not establish the history of the bindings or everything DCS can receive.

In the inspected DCS input code, the per-device saved difference takes precedence over the template difference. A Lua 5.1 replay on SERVERT combined the supplied CJS profiles and six device differences using DCS command hashing, difference application and registration code with engine calls and validation mocked. With the default keyboard profile the six single combinations came from the keyboard. This reproduces the revision 5 counts, but that log did not record the source device.

## Revision 6 test

The test uses the observed hat layout to try the gap at button 19. The CJS MT-50CM3 example suggests 13 and X/Y for the TDC. In the replay the original four switch commands kept their native IDs. Injected test events and the default keyboard sequence each gave focus and left a ring on 05 and a box on 06. No user profile or client log is included in the repository.

Pending checks include the physical button numbers, axis direction, actual DCS command delivery, stock page behavior and VR. Use the [test sequence and diagnostics](../MFD-TEST.md).
