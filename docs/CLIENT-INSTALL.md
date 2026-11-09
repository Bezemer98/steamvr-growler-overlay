# Growler native DCS panel: VR client

For the **experimental external DCS session package**, see
[DCS session installation and 4G acceptance](DCS-SESSION.md).
Run `autoinstall.bat` from that ZIP to detect the DCS installation and profile.
For a custom executable or profile, use the PowerShell command below with
`-Connection .\config\connection.session.json` and the actual paths.
The following steps describe the existing TLS compatibility installation.

Install 64-bit Python 3.11 or newer. In this checkout:

```powershell
python -m venv .venv-client
.\.venv-client\Scripts\python.exe -m pip install -r requirements.txt
```

Close DCS and the old overlay, then install the native panel on the VR PC:

```powershell
.\scripts\install-native-panel.ps1 -DcsExecutable 'C:\Program Files\Eagle Dynamics\DCS World\bin\DCS.exe'
```

Replace the executable path with the one used by your normal DCS shortcut.
For a non-default Saved Games profile, pass its path as `-DcsProfile`.
The relay recognizes a normal launch or an explicit `-w` for that profile.
The installer backs up this project's old mouse-disabling hook and adds the
native GUI hook and its dialog. It registers `Growler-DCS-Client` for your
Windows account. Start DCS with your usual shortcut. The task starts the relay
in the background and stops it when DCS exits.

In DCS, press **Ctrl+Shift+J** to show/hide the panel. Click with the native DCS
mouse. No capture toggle, head-aim activation, or replacement cursor is used.

Join the configured DCS server at `192.168.1.76:10308` and occupy an eligible
Growler unit. Matching uses DCS multiplayer RPC and the TLS bridge at
`192.168.1.76:44321`. It requires the current server hook and embedded mission
adapter v1.6. The multiplayer RPC path still needs live acceptance on the
installed DCS builds. See [network automation](NETWORK-AUTOMATION.md).

Keep generated pilot and native relay keys private. See [SEND TO JET](FA18-SEND-TO-JET.md)
for the bundled waypoint component, installed by the same native installer.

See [native setup and VR-PC acceptance](NATIVE-DCS-PANEL.md) in the ZIP, or
[the repository guide](docs/NATIVE-DCS-PANEL.md) in a Git checkout. VR mouse
hit-testing and cockpit click exclusion still require the actual headset check.
