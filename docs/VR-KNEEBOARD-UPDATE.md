# Stable VR kneeboard and physical mouse update

> Historical legacy overlay notes. Current installs use the [native DCS session panel](DCS-SESSION.md).

**Historical external-overlay guide.** Use [the native DCS panel](NATIVE-DCS-PANEL.md)
for DCS mouse support. The version below requires `--legacy-steamvr`.

The current Git version adds mouse title-bar dragging, a corner resize grip,
wheel scaling over the handles, and automatically saved local layouts. See
[VR mouse controls](VR-MOUSE-CONTROLS.md) for the current interaction and Git
update steps. The ZIP instructions below describe the initial kneeboard release.

## Install on the VR PC

1. Close the Growler application.
2. Extract `Growler-VR-kneeboard-update.zip` into the existing `C:\GrowlerVR`
   folder, replacing the supplied files. The archive contains client code and
   requirements only; it does not replace connection profiles or pilot tokens.
3. Open PowerShell in that folder and install the added GPU-rendering dependency:

```powershell
.\.venv-client\Scripts\python.exe -m pip install -r requirements.txt
```

4. Sit in your normal flying position, wear the headset and look forward.
   With SteamVR running, launch the overlay:

```powershell
.\.venv-client\Scripts\python.exe -m overlay.ui --config config/connection.lan.json
```

No server, hook, mission, certificate, or pairing change is required.

## Placement

The board is 38 cm wide and starts below/right of the captured seated view:
25 cm right, 40 cm down, and 62 cm forward. It is tilted toward the viewer.
It stays fixed in SteamVR tracking space when you move or turn your head.
It is no longer attached to the headset. Look down toward your right knee.

If needed, face forward and use the desktop panel's **Recenter VR kneeboard**
button. `Ctrl+Shift+F8` also recenters while the overlay app has keyboard focus.
The app waits for valid headset tracking before showing the board. After a
DCS/SteamVR recenter, place the board again if its position no longer fits.
This is a tracking-space anchor near your seat, not a DCS aircraft-model attachment.

Optional placement settings can be added to the existing connection JSON:

```json
"vr": {
  "width_m": 0.38,
  "right_m": 0.25,
  "down_m": 0.40,
  "distance_m": 0.62
}
```

Add a comma between this property and the existing properties. A negative
right_m places it on the left. Restart the client to apply changes. Keep the
existing host, port and certificate fingerprint values.

## Physical mouse

Press **Ctrl+Shift+F10** while DCS has focus to capture the physical mouse.
After DCS acknowledges the local helper handoff, a green ring starts in the
panel's center. Left click operates controls and the wheel scrolls lists.
Press the shortcut again or middle-click to return input to DCS. A HOTAS button
can be mapped to this keyboard chord; direct joystick binding is not implemented.

Capture no longer depends on where you point your head. Movement, clicks and
scroll are consumed while captured. Alt-tabbing to another application releases
capture. The hook records no input and is removed when the overlay closes.
See [VR mouse controls](VR-MOUSE-CONTROLS.md) for the required client helper,
recovery behavior, and optional `--vr-mouse-mode gaze` compatibility mode.

## Rendering and verification

The old renderer wrote and reloaded a PNG four times a second. This renderer
keeps a GPU texture alive, updates its pixels in place, and submits it to SteamVR
at about 15 UI updates per second. SteamVR continues compositing the stationary
texture at the headset's own rate between updates.

Automated checks cover fixed placement through head motion, explicit recenter,
tracking loss at startup, mouse passthrough/capture and event polling. A real
offscreen Qt/OpenGL smoke test verified texture reuse and pixel readback. It also
verified Windows mouse-hook installation/removal, Qt button clicks and scrolling.
The actual VR-PC/headset test must still confirm flicker reduction, placement,
orientation, and physical mouse behavior with DCS focused.
