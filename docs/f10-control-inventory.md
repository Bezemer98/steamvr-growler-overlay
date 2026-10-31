# F10 control inventory for the VR panel

This is the feature checklist for UI parity with `buildMenusForUnit()` in the supplied v2.0 script. It is exhaustive for the existing F10 menu tree. The panel may organize controls differently, but every action must remain available.

## Main panel

- Transmission: OFF and ON (displayed as OFF / STANDBY / TRANSMIT states where possible).
- Power: LOW, NORM, HIGH.
- Live jammer status: XMIT, heat/cooldown, loadout, pod allocation, targeting mode, and connected/occupied slot state.
- Known emitters: live script-provided entries and status; select/unselect manual targets when MANUAL mode is active.
- AUTO TARGET and CLEAR SELECTED TARGETS.

## Targeting

- AUTO.
- MANUAL.
- Dynamic manual target list from the script, including each emitter group's current selected state.
- Clear selected targets.

## Jammer preset

- ALL OFFENSIVE.
- BALANCED.
- ALL DEFENSIVE.

## RWR / HTS

- ON and OFF.
- NORMAL and STICKY modes.
- CLEAR MARKERS.

## Advanced: status and display

- COMPACT and FULL display modes.

## Advanced: loadout

- 1x ALQ-99.
- 2x ALQ-99.
- 3x ALQ-99.
- 2x ALQ-249.
- 2x ALQ-249 plus 1x ALQ-99.

## Advanced: jammer configuration

- Power: LOW, NORM, HIGH.
- Band: BOTH, S-BAND, X-BAND.
- Offensive bias: AUTO, FORWARD, LEFT, RIGHT, AFT.
- Defensive sector: ANY, FORWARD, LEFT, RIGHT, AFT.
- Message level: LOW, NORM, DEBUG.
- RESET DEFAULTS.

## Live-data rules

- Do not display example/illustrative emitter contacts in the functioning panel.
- Keep the provided script's emitter scan, statuses, and state authoritative.
- If a feature is not available because the pilot is not in a Growler slot or the server link is down, show that state and disable the relevant controls.

## Native-panel visibility update

The native panel replaces RWR/HTS, NORMAL/STICKY and marker cleanup controls with
one `f10_markers` ON/OFF action in EMITTERS. It controls current group-visible
transmitter marks independently from the RWR message feed. The legacy radio-menu
inventory above remains the unchanged original script fallback. Band selection
is in OPERATE; EMITTERS rows include degrees-and-decimal-minutes coordinates.
