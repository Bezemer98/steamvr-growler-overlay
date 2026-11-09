# Growler native DCS client

Close DCS, then run `autoinstall.bat` from the checkout or the native
session ZIP. The installer detects DCS and its Saved Games profile. If it
finds more than one match, select the one you normally use.

In the controller binding window, press a button or POV direction on any
connected game controller, then select **Save binding**. HOTAS sticks,
throttles, gamepads and button boxes that Windows exposes as game controllers
can all be used. **Keep current / Skip** leaves your current setting in place.
Rerun autoinstall with DCS closed to change or clear it. **Ctrl+Shift+J** is
still available.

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
