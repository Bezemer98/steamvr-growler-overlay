# Cockpit and rendering

The installer in **scripts/mfd_test.py** validates supported local CJS sources and prepares patches. Keep original CJS files and backups local. Preserve earlier uninstall paths when revising an indicator. Test installation and reversal against a disposable supported fixture.

| Change | Inspect first |
| --- | --- |
| HSI entry and bezel ownership | `dcs/mfd/device.lua` routes press and release, priority, entry hold and TDC actions. |
| Indicator geometry | `dcs/mfd/page.lua` for left HSI and `dcs/mfd/radar.lua` for right radar. Update labels and actions together. |
| Panel synchronisation | `dcs/mfd/ew_panel.lua` builds snapshots, maps local IDs and routes validated actions into the panel. |
| Plot and hit testing | `dcs/Growler_TacticalMap.lua` computes the scene. `dcs/Growler_MapRenderer.lua` renders the native map. |
| Transfer | `overlay/jet_transfer.py` and the export and upload scripts. Preserve one-waypoint and cancellation checks. |

## Review a display change

Keep cursor focus separate from an explicit binding. In **mapControl**, inspection changes the focused emitter and clears peer inspection. The panel builds the plot using copies so a hidden GUI can still supply the cockpit. Keep polling, line counts and contact IDs bounded. Clear stale selections when the aircraft or mission changes.

Regenerate the previews with the commands in [development](development.md). Check both displays, a held axis, press and release ownership, occupied PB1 and PB7, and restored native controls on exit. Validate the actual priority diamond and VR readability separately.
