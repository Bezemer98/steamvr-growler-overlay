# Growler VR client: 192.168.1.75

Extract this package to C:\GrowlerVR. Install a working 64-bit Python 3.11 or newer.
Open PowerShell in C:\GrowlerVR and run once:

```powershell
python -m venv .venv-client
uv pip install --python .\.venv-client\Scripts\python.exe -r requirements.txt
```

The server at 192.168.1.76 must run DCS with the Growler hook/adapted mission,
and its Python TLS bridge on TCP 44321.

First test the desktop panel:

```powershell
Test-NetConnection 192.168.1.76 -Port 44321
.\.venv-client\Scripts\python.exe -m overlay.ui --config config/connection.lan.json --desktop
```

Join DCS multiplayer and occupy a unit whose name starts with [EA-18G].
Keep the overlay connecting and enter its displayed /growler <code> command in
DCS chat. Pair again after the DCS server restarts. No manual UCID entry is needed.

For VR mouse input, close DCS on the VR PC and install its local input helper:

```powershell
.\scripts\install-vr-mouse-gate.ps1
```

Supply `-DcsProfile "$env:USERPROFILE\Saved Games\DCS.openbeta"` if that is your
actual profile. Restart DCS after hook changes. This helper belongs on the VR PC;
the dedicated server does not need it. See [mouse setup](VR-MOUSE-CONTROLS.md).

Then close the desktop panel, start SteamVR, run DCS using SteamVR, and launch:

```powershell
.\.venv-client\Scripts\python.exe -m overlay.ui --config config/connection.lan.json
```

No CRT installation is needed. Certificate verification is automatic using the
fingerprint in the supplied profile. Keep the generated
config\connection.lan.pilot.local.json private; do not share it with other pilots.

This is a development build; live DCS/SteamVR validation is still required.

The current client uses a small tracking-space kneeboard with a persistent GPU
texture and physical mouse support. Look down/right to find it. Press
**Ctrl+Shift+F10** and wait for **VR MOUSE · CAPTURED** before clicking/scrolling.
Press the shortcut again or middle-click to return the mouse to DCS. You can
map a HOTAS button to that keyboard chord. Head direction does not control
capture in the default mode. See VR-KNEEBOARD-UPDATE.md in the package for
placement, recentering and update instructions.
