# Mouse controls for the SteamVR kneeboard

The VR panel uses the same Qt controls as the desktop app. DCS can remain the
foreground app while the mouse operates the board; no VR controllers are needed.

## Use in DCS / SteamVR

1. Look at the kneeboard to activate its mouse. A green ring shows the pointer.
2. Move the physical mouse and left-click buttons/tabs as in the desktop panel.
3. Scroll over a list to scroll that list.
4. Hold the left mouse button on the **top title bar** and move the mouse to
   reposition the board in tracking space. Release to place it.
5. Hold and drag the **bottom-right “Drag to resize” grip** outward to enlarge
   the board or inward to shrink it. Its aspect ratio is preserved.
6. Use the wheel over the title bar or resize grip for small size adjustments.
   Wheel input over controls/lists still scrolls normally.

The panel remains fixed when you turn your head. During a layout drag, capture
continues if the board moves outside the center of your gaze, until you release
the button. Layout handles never invoke jammer commands. Alt-tabbing away from
DCS/the overlay or hiding the panel releases focus/cancels manipulation.

The cursor uses mouse position within the active DCS/overlay desktop window,
mapped to the board like a virtual monitor. It does not take keyboard focus from
DCS. Mouse movement itself is not suppressed; captured left clicks and wheel
events are prevented from also clicking/scrolling the cockpit.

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
.\.venv-client\Scripts\python.exe -m overlay.ui --config config/connection.lan.json
```

No server hook/mission update or new pairing is required for these client changes.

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
