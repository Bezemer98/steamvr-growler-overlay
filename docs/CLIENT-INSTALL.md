# Growler native DCS client

Close DCS, then run `autoinstall.bat` from the checkout or the native
session ZIP. The installer detects DCS and its Saved Games profile. If it
finds more than one match, select the one you normally use.
Run it from a writable folder while signed in to the Windows account
you use for DCS. The relay task runs under that account with limited privileges.

The installer uses `uv` to set up the relay. If `uv` is unavailable, it
downloads Astral's 64-bit Windows archive, verifies its SHA-256, and puts
`uv.exe` in `%LOCALAPPDATA%\Growler`. Before reinstalling, autoinstall removes
the previous Growler installation managed by this checkout and recreates
the relay environment with `uv` and managed Python 3.12. It keeps the HOTAS
binding. Internet access is required on a fresh PC.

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
