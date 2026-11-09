# Mouse controls for the SteamVR kneeboard

> Historical legacy overlay notes. Current installs use the [native DCS session panel](DCS-SESSION.md).

**Legacy mode only.** For DCS's native mouse, use the
[native DCS panel](NATIVE-DCS-PANEL.md). The experiments below require
`--legacy-steamvr` and use a replacement cursor.

The VR panel uses the same Qt controls as the desktop app. DCS can remain the
foreground app while the mouse operates the board; no VR controllers are needed.

## Use in DCS / SteamVR

1. With DCS in the foreground and mouse buttons released, press
   **Ctrl+Shift+F10** to capture the mouse. Wait for **VR MOUSE · CAPTURED**.
   A green ring starts in the center of the panel. DCS must acknowledge the
   local mouse handoff first. Your head direction does not activate capture.
2. Move the physical mouse and left-click buttons/tabs as in the desktop panel.
3. Scroll over a list to scroll that list.
4. Hold the left mouse button on the **top title bar** and move the mouse to
   reposition the board in tracking space. Release to place it.
5. Hold and drag the **bottom-right “Drag to resize” grip** outward to enlarge
   the board or inward to shrink it. Its aspect ratio is preserved.
6. Use the wheel over the title bar or resize grip for small size adjustments.
   Wheel input over controls/lists still scrolls normally.

The panel remains fixed when you turn your head, and capture stays active even
when you look away. Press **Ctrl+Shift+F10** again to return the mouse to DCS.
Map a HOTAS button to that keyboard chord in your controller's mapping software
if you prefer a physical button; direct joystick binding is not implemented.
The shortcut is registered globally, so the overlay window need not have focus.
Do not also bind this chord to a DCS action. Layout handles never invoke jammer
commands. Alt-tabbing away from DCS/the overlay or hiding the panel releases
focus/cancels manipulation.

The cursor moves privately on the board while Windows mouse movement, buttons
and wheel are consumed. The DCS client hook also disables only DCS mouse devices
using its native `Input.setDeviceDisabled` API, covering game input that bypasses
ordinary window messages. DCS retains keyboard focus; keyboard/HOTAS devices
are untouched. The OS cursor returns to its previous position on release.

**Middle-click releases the mouse immediately**, without clicking a panel control.
Press the shortcut to capture again; looking away is not required. Alt-tabbing,
hiding the board, losing headset tracking, pausing DCS or closing the app also
releases input. After active capture is interrupted, press the shortcut again
to recapture. The DCS helper
restores devices when its 750 ms heartbeat lease expires, including after an app
crash. A paused/frozen DCS resumes restoration when its callback loop runs again.
Previously disabled devices stay disabled. Saved DCS input settings are not edited.

For the previous automatic head-direction behavior, launch with
`--vr-mouse-mode gaze`. In that optional mode, pointing your headset at the board
captures and looking away releases; after middle-click, look away before trying
again. The global capture shortcut is only registered in the default toggle mode.
If another application owns Ctrl+Shift+F10, startup reports a shortcut conflict;
close that application or use gaze mode.

## Saved layout and recovery

Placement and size save automatically on release to
`config/connection.lan.vr.local.json` (the filename follows the selected profile).
This ignored local file contains layout settings only, separate from pairing
credentials. The next launch restores the same offsets relative to your seated
pose. It does not reuse absolute room coordinates across sessions.

**Recenter VR kneeboard** places the current layout relative to your current
seated view. Face forward when recentering. **Reset VR layout** restores the
profile's default size and position if you lose the board. Both buttons are
available on the desktop panel; `Ctrl+Shift+F8` recenters while the app is focused.

Movement is along the board's captured plane; size changes about its center.
Placement and width have bounds to avoid invalid/vanishing transforms. The
default board remains 38 cm wide, below/right of the seated view. Changing
distance/tilt directly with a drag is not part of this update.

## Update your Git checkout

Close the app on the VR PC, then:

```powershell
cd C:\GrowlerVR-Git
git pull --ff-only
uv pip install --python .\.venv-client\Scripts\python.exe -r requirements.txt
.\scripts\install-vr-mouse-gate.ps1
```

Run the installer **on the VR PC**, with DCS closed. It defaults to
`$env:USERPROFILE\Saved Games\DCS`. For a different profile, supply its actual path:

```powershell
.\scripts\install-vr-mouse-gate.ps1 -DcsProfile "$env:USERPROFILE\Saved Games\DCS.openbeta"
```

Restart DCS after installing/updating the hook, then launch the overlay:

```powershell
.\.venv-client\Scripts\python.exe -m overlay.ui --config config/connection.lan.json
```

The installer places `Growler_VR_MouseGate.lua` in that client's `Scripts\Hooks`,
a private key in `Scripts\Growler_VR_MouseGate.key`, and a matching ignored
`config/input-gate.local.json` in this checkout. These local credentials stay on
the VR PC; do not commit/share them. Re-run the installer if moving the checkout.
It listens only on `127.0.0.1:44323`, checks the random token, and accepts capture
or release only. No firewall opening, server hook/mission update or new pairing
is required. To uninstall, close the overlay/DCS and remove this one client hook.

`INSTALL DCS HELPER` means the local config is missing. `WAITING FOR DCS` means
the helper has not replied: check its installation profile, restart DCS, start a
mission, and inspect the VR PC's `Logs\dcs.log` for `GrowlerMouseGate`. `PAUSED`
means DCS is paused or not running a mission. `NOT READY` means its input API or
saved disabled-device configuration could not be read. Physical VR mouse capture
stays off until DCS acknowledges; the desktop mode remains usable without a hook.

If the cockpit cursor disappears behind the board but still operates cockpit
controls, the board is rendering without owning the physical mouse. With
`INSTALL DCS HELPER`, close DCS and the overlay, run the installer above **from
the same checkout you launch**, then restart both. The installer writes
`config/input-gate.local.json`; the overlay reads that file at startup, so an
already-running overlay must be restarted too. In the default button mode, press
Ctrl+Shift+F10 after restarting. The green ring is the overlay's own cursor after
capture. `FOCUS DCS WINDOW` means the foreground app is not DCS/the overlay;
`RELEASE MOUSE BUTTONS` means an existing mouse press is delaying handoff.

The pre-helper client ZIPs do not contain this installer or the native input
handoff. Use an updated Git checkout or the rebuilt `Growler-VR-client-LAN.zip`.
Maintainers can rebuild it with `python scripts/package-vr-client.py`.

NumPy is now a declared dependency alongside PyOpenGL; installing the requirements
above addresses the `OpenGL.arrays.numpymodule.NumpyHandler` warning.

## VR-PC acceptance check

With DCS in the foreground, press Ctrl+Shift+F10 once and wait for **CAPTURED**. Click a
tab and scroll a list; confirm the cockpit does not also react or move. Drag the
title bar and resize grip. Look away and verify capture continues. Press the
shortcut again or middle-click and confirm the cockpit mouse works again.
Repeat after pausing/resuming DCS and closing the overlay. Finally,
stop the overlay process while captured and verify DCS mouse input returns after
the short watchdog lease. These checks require the actual VR client/headset.

## Validation and reference

Regression checks cover click-event positions, dragging without control clicks,
release outside gaze, uniform bounded scaling, saved layout restore/reset,
world anchoring, and input release when hidden. The offscreen Qt/OpenGL smoke
test exercises real widget hit-testing, button clicks, list scrolling, title-bar
movement, corner resizing, layout persistence and GPU texture reuse. Physical
DCS/SteamVR/headset interaction still requires the VR-PC acceptance test.

Interaction inspiration: [OpenKneeboard views](https://openkneeboard.com/features/multiple-views/)
and [Blue Mouse](https://github.com/bluexone116/BlueMouse), which describe gaze
selection and mouse control while DCS retains foreground focus. This client
implements its own Qt/OpenVR input path and does not require either application.
