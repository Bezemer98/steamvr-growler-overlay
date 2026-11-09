# SteamVR overlay fix — 30 October 2026

> Historical legacy overlay notes. Current installs use the [native DCS session panel](DCS-SESSION.md).

The large "could not create overlay (error 158913789974)" number was a valid
overlay handle misinterpreted as an error. pyopenvr returns the handle directly
and raises for native OpenVR errors. Its texture setter returns None on success,
and event polling accepts two arguments and returns (available, event).
Reference: [pyopenvr source](https://github.com/cmbruns/pyopenvr/blob/main/src/openvr/__init__.py).

The corrected client uses these Python binding conventions, uploads the first
texture before showing the overlay, and releases the overlay/runtime if setup
fails. Four regression tests cover the reported handle, successful texture
upload, event polling termination, and failure cleanup. They simulate the
binding API; physical headset rendering/input still requires the VR-PC test.

## Update the VR PC

1. Close the Growler overlay application on the VR PC.
2. Extract Growler-VR-overlay-fix.zip into your existing C:\GrowlerVR folder,
   replacing overlay\vr_overlay.py. If installed elsewhere, use that folder.
3. Keep SteamVR running and launch again from the client folder:

```powershell
.\.venv-client\Scripts\python.exe -m overlay.ui --config config/connection.lan.json
```

The patch contains only overlay/vr_overlay.py and this instruction file. Your
connection profile, pairing credential, and virtual environment are untouched.
No server/bridge restart or dependency reinstall is required for this fix.
The full Growler-VR-client-LAN.zip has also been rebuilt with the correction.
