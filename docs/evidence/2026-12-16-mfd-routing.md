# EA-18G HSD input reassessment

16 December 2026 · MFD-test `c763f12` · revision 4 · DCS 2.9.33.31054 MT · EA-18G · left indicator 2

**Decision.** Stop expanding the revision 4 default-profile router. Keep TAC as a drawing test. Prove delivery of one assigned control separately from native display focus and mouse click ownership. No shared DCS input files or pilot profiles were modified for this review.

## What happened on the client

The pilot reported that other display pages responded. The supplied screenshot shows the HSD grid waiting for SCS Left, the bezel warning and stock readouts at the bottom. The supplied log covers four entries through PB2. On each, the left TAC marker was present. The counter reached 60 seconds twice.

| Log evidence | Interpretation |
| --- | --- |
| `routes loaded=true` | The Lua device built its lookup table. This says nothing about which device received a physical switch event. |
| 15 successful `checkTac method=button` checks, 12 `input ignored focus=0 method=button` and 3 successful Back exits | The dedicated button path was live. The [focus check](../../dcs/mfd/device.lua#L165) stopped the 12 inputs before the action name was logged. They cannot be identified individually. |
| No `SCS-left`, routed TDC, dedicated Focus or native dispatch request | No evidence of SCS Left entering the router. No transition to focused state occurred. Other pages working cannot establish that the router forwarded anything. |
| `bezel hidden=18/19` on all four entries | A separate, reproducible connector mapping error. It does not explain the missing focus event. |

The pilot's saved control files and the final DCS binding table were unavailable. The input log lists connected devices, not their resolved assignments.

## What the F-16 mod does differently

Paths below are relative to the supplied PoBIT 3.1 core package under `Repository/F16V_CORE_3.1/files`. Cockpit paths start at `Mods/aircraft/F-16C/Cockpit/Scripts`.

| Stage | PoBIT source | Consequence for CJS |
| --- | --- | --- |
| Resolve input | `Scripts/Input/Loader.lua` lines 59–100 receives commands with device combos, then runs the routing hooks before DCS registers each combo. `F16V_Core/Input/dms_route.lua` checks the layer, controller and action. The axis path depends on a configured callback. | Our [installer](../../scripts/mfd_test.py#L27) changes default action identities before the pilot's device assignments are available. Keeping the visible names does not preserve those identities. |
| Own bezel events | `F16V_Core/Input/navpod_ddi.lua` lines 97–181 validates connector, device, command and argument, pairs both press and stop, and copies matched key rows. Lines 599–629 and 762–841 track who owns a press through release and cleanup. | Hiding a mouse point, observing a draw argument and owning a hardware action are three separate operations. Test each independently. |
| Confirm the page | `navpod_ddi.lua` lines 718–752 tracks pending selections against display snapshots. `F16V_Core/Input/dms_actions.lua` and `native_commands.lua` call a session-aware native backend. The left indicator invokes `F16V_Core/NavPod/adapt_ddi.lua` for its own side. | The protected adapter and F-16 native backend do not establish an equivalent Hornet API. No protected loader or DLL ran in this assessment. |

The CJS Player Module registers compiled HOTAS and left MDI devices in `Cockpit/Scripts/device_init.lua` lines 209–219 and 421 onward. In `Multipurpose_Display_Group/Common/indicator/Common_init.lua`, lines 509 and 526 compose TAC and SA from different subsets. `Pages/MPD/SA/SA.lua` lines 274–282 draws the cursor using the aircraft's `TDC_assignedDisplay` and `MPD_SA_TDCPosition` controllers. Our child of `Menu_TAC.lua` has only local focus. Rendering a box or a priority diamond does not give the grid native SOI.

## Offline comparison on SERVERT

The five source hashes matched the supported CJS Player Module. A Lua 5.1 harness ran the original and revision 4 keyboard and joystick profiles with DCS helpers stubbed. Both changed 26 key rows. The joystick also changed two axes.

| Action | Original device / command | Revision 4 device / command |
| --- | --- | --- |
| SCS Left | 13 / 3007 | 83 / 3101 |
| TDC depress | 13 / 3023 | 83 / 3106 |
| TDC horizontal and vertical | 13 / 3044 and 3043 | 83 / 3107 and 3108 |
| Left PB2 | 35 / 3012 | 83 / 3202 |

Across 19 bundled joystick profiles, 75 entries reference the affected original IDs. For a smaller comparison, the harness used the supplied RIGHT VPC Stick WarBRD, VPC Throttle MT-50CM3 and F16 MFD 1 examples. It matched added bindings by the exact key or axis identifier, including the cockpit device. All 25 affected assignments matched the original rows. Zero matched after revision 4 changed the defaults. Applying the same routing to rows with the assignments already attached retained all 25. This models exact identifier matching only. It cannot prove how DCS reconciled this pilot's settings.

Directly injecting the routed switch, depress and horizontal axis into the device produced focus, a ring on 05 and a box on 06. Dedicated Step failed with focus off, then worked after dedicated Focus. These checks isolate the Lua grid from physical input delivery.

The CJS `clickabledata.lua` lines 278–297 define PB1–17 on points 54–70 and PB18–20 on **72, 73, 75**. The [revision 4 loop](../../dcs/mfd/device.lua#L63) requests 71 and never requests 75. Replaying the actual connectors reproduced 18/19, leaving PB20 unaddressed alongside the intentional PB2 exit. The readable PoBIT key and clickable helpers in an isolated Lua environment accepted an explicit CJS map, preserved a sample resolved combo and paired all 20 actions and stops. A deliberate PB20 mismatch rejected the set before changing it. The comparison used temporary tables only.

## Next test and stop conditions

1. On the existing build, compare **Growler HSD Focus** then **Growler HSD Step** with standard SCS Left then TDC right, starting each run at PB2. A box moving from 05 to 06 only on the first run isolates the problem to the standard input path. Neither run proves aircraft SOI.
2. Keep the original EA-18G profile IDs in the next prototype. Start with a read-only comparison of the active profile and resolved SCS Left assignment. Log command ID and source before the focus check. Prove one press and release on HSD and stock pages before routing more controls. Do not install PoBIT's global loader or F-16 DLL into CJS.
3. Use a validated per-button connector map and log each failed point. Prove one G-only clickable route, including stock restoration, before extending to the whole bezel. If the shared cockpit cannot distinguish E/F/G at registration time, leave the shared clickables unchanged.
4. Verify native priority separately on a stock, cursor-capable display using its existing indication. Until native ownership can be observed and restored, describe the TAC grid as a local cursor test. Defer additional pages.
