# Growler native DCS panel: VR client

Install 64-bit Python 3.11 or newer. In this checkout:

```powershell
python -m venv .venv-client
uv pip install --python .\.venv-client\Scripts\python.exe -r requirements.txt
```

Close DCS and the old overlay, then install the native panel on the VR PC:

```powershell
.\scripts\install-native-panel.ps1
```

For a different Saved Games profile, supply `-DcsProfile` with its actual path.
The installer backs up this project's old mouse-disabling hook and adds the
native GUI hook and its dialog. Restart DCS afterward.

Start the windowless connection relay:

```powershell
.\.venv-client\Scripts\python.exe -m overlay.native_panel --config config/connection.lan.json
```

The existing `overlay.ui --config ...` launch command also defaults to native
mode. Do not launch the old external overlay alongside the relay.

In DCS, press **Ctrl+Shift+J** to show/hide the panel. Click with the native DCS
mouse. No capture toggle, head-aim activation, or replacement cursor is used.

The server remains 192.168.1.76:44321. Existing pinned TLS and `/growler` chat
pairing are reused. Occupy an eligible Growler unit. Keep generated pilot and
native relay keys private. The new range filters and SEND TO JET require an
updated server hook and mission adapter. See [SEND TO JET](FA18-SEND-TO-JET.md)
for the bundled waypoint component, installed by the same native installer.

See [native setup and VR-PC acceptance](NATIVE-DCS-PANEL.md) in the ZIP, or
[the repository guide](docs/NATIVE-DCS-PANEL.md) in a Git checkout. VR mouse
hit-testing and cockpit click exclusion still require the actual headset check.
