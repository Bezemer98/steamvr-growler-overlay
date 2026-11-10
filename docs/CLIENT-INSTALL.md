# Growler native DCS client

Close DCS, then run `autoinstall.bat` from the checkout or the native
session ZIP. The installer detects DCS and its Saved Games profile. If it
finds more than one match, select the one you normally use.

The installer reuses an existing Growler Python environment or uses an
installed `uv` or compatible Python. On a PC without either, it downloads
the official 64-bit CPython installer, checks its SHA-256, and installs it
for the current Windows user under `%LOCALAPPDATA%\Growler`. Internet access
is required for the download and dependencies. The bootstrap leaves PATH
and file associations as they were.

In the controller binding window, press a button or POV direction on any
connected game controller, then select **Save binding**. HOTAS sticks,
throttles, gamepads and button boxes that Windows exposes as game controllers
can all be used. **Keep current / Skip** leaves your current setting in place.
Run `configure-hotas.bat` from the installed checkout to change or clear
the binding later. **Save binding** replaces the autoinstall choice and
the relay picks up the change while DCS is running. **Ctrl+Shift+J**
is still available.

For explicit paths, run:

```powershell
.\install.bat native "C:\path\to\DCS.exe" "C:\path\to\Saved Games\DCS.openbeta"
```

Use the normal DCS shortcut, join the server and enter an eligible Growler
slot. Press **Ctrl+Shift+J** to open the native panel. **READY** indicates
that the server confirmed your occupied aircraft.

See [client and server installation](DCS-SESSION.md) for runtime setup,
uninstall and live acceptance. See [native panel controls](NATIVE-DCS-PANEL.md)
and [SEND TO JET](FA18-SEND-TO-JET.md) for cockpit use.
