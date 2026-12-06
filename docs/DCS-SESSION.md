# DCS session transport

The native Growler panel can carry EW operations inside its current DCS
multiplayer session. Its local relay still binds UDP 44324 on `127.0.0.1`.
Session mode uses the server's existing DCS game listener and disables both
Growler TCP listeners. See the [4G and LAN evidence](evidence/dcs-session-2026-11-09.md).

## Read-only feasibility test

Copy `dcs/Growler_EWSessionProbe.lua` into the dedicated server's
`Saved Games\DCS.release_server\Scripts\Hooks`. On the client run `install.bat`
from the extracted repository to copy the same hook into the default DCS
profile. Use `install.bat probe "C:\path\to\profile"` for another profile.
Restart both applications. Join from the 4G hotspot with the home LAN and
VPN disconnected. Stay joined for 40 seconds. The client sends a short
Unicode/escaping sample, a 4096-byte sample and a 4096-byte escaping-heavy
sample, twice each. The log records RPC envelope sizes, payload matches,
round-trip times, timeouts and late replies. Repeat during a mission restart,
after reconnecting and on a server without the probe.

Collect the `GrowlerEWProbe` lines from both `Logs\dcs.log` files and the
installed DCS versions. Keep host addresses, player identifiers and
credentials out of published evidence. Remove the temporary probe hook
from both profiles after measuring it.

## Server migration

On ServerPC, close DCS and run `autoinstall-server.bat` from the repository.
It locates a Saved Games profile with server settings and updates the
configured startup mission. If you have multiple profiles, select the one
you use. For an explicit choice, pass
`-DcsProfile "C:\path\to\DCS.release_server" -Mission "C:\path\to\mission.miz"`.
The updater backs up the previous hook and mission. Start DCS Server normally.
EW is handled inside DCS when the updated mission runs.

For manual deployment and network verification, use the steps below.

1. Record the existing DCS profile, game port, mission, hook hashes and
   Growler task registration. Stop DCS and the project-owned manual TLS
   bridge, if one was started manually.
2. In the server checkout run:

   ```powershell
   .\scripts\update-dcs-server.ps1 -SkipPull -Transport dcs-session -Mission 'C:\path\to\test.miz'
   ```

   Pass `-DcsProfile` if the server uses a different profile. The updater backs
   up the hook and optional mission archive. The installer stops and disables
   only the server task owned by that checkout and profile. It writes the
   session marker and removes the owned task registration. DCS runs the
   hook without a server Python runtime, TLS certificate or LuaSocket.
3. Remove the old router forwarding and Windows firewall allowance for
   TCP 44321 if you previously created them. Preserve the existing DCS game
   port and independently configured integrations.
4. Launch DCS Server normally. Check `dcs.log` for
   `Experimental DCS session EW RPC handlers registered` and
   `Mission sandbox/API round trip verified`. Confirm that TCP 44321 and
   44322 have no listeners while DCS is running:

   ```powershell
   Get-NetTCPConnection -State Listen | Where-Object { $_.LocalPort -in 44321,44322 }
   ```

## Client installation

Build with `python scripts/package-vr-client.py` and extract
`dist\Growler-VR-client-Session.zip` on the client. Close DCS and
run `autoinstall.bat`. It looks for the executable in existing DCS logs,
registry entries and common installation folders. If it finds multiple
matches, select the executable or Saved Games profile you normally use.
It prepares the Python environment, installs the hooks and local cockpit
exporter, and registers the client relay. See the
[client install guide](CLIENT-INSTALL.md) for more installation options.
For a custom executable or profile, run
`install.bat native "C:\path\to\DCS.exe" "C:\path\to\Saved Games\DCS.openbeta"`.
Start DCS with your usual shortcut. If DCS normally opens the installed
profile, the relay works without a `-w` argument. When a shortcut explicitly
selects a profile with `-w`, the selection must match the installed profile.
The batch installer puts its Python environment in
`%LOCALAPPDATA%\Growler\native-venv` to leave room for Qt's nested files.
The `config/connection.session.json` profile selects session transport
without a separate EW address or pilot credential.

Join the test server and press **Ctrl+Shift+J**. Check spectator controls,
enter an eligible aircraft and confirm **READY**. Test one deliberate
non-transmitting setting change and check authoritative status. Exercise
emitters and coordinate pages, HSD, flight/global DLINK, F10 marker
visibility and SEND TO JET. Rejoin, change slots and coalitions, and restart
the mission. Verify two-player isolation with another client if available.
On an unsupported host expect **EW NOT AVAILABLE** and disabled controls.
The client attempts another capability check after 30 seconds. If a SET
reply is interrupted, inspect the refreshed STATUS before submitting again.

HSD adds MAP/DLINK reads to the serialized session queue. The client services
at most one auxiliary read per scheduling pass, then checks STATUS/SET again;
oldest-due selection keeps TARGETS/MAP/DLINK progressing. Status remains subject
to the existing four-second freshness limit. Increasing LAN bandwidth does not
remove mission/RPC processing delays. Runtime logs distinguish `EW STATUS
expired ... while transport remains connected` from a transport reconnect and
record recovery. DCS client logs separately record EW ready/unavailable changes
and stale local relay reply gaps. No timeout or command-retry policy is relaxed.

## Client uninstall

Close DCS and any manually started relay, then run `uninstall.bat` from
the checkout that installed the client. It uses the registered Saved Games
profile or searches Saved Games for installed Growler hooks. You can pass
an explicit profile path for a hook-only installation. The uninstaller removes
the owned client task, native panel and probe files, Growler's export block,
local relay credentials and logs, and the dedicated one-click Python environments.
DCS settings, other exporters, backups, TLS pilot credentials and separately
managed Python environments remain available.
The uninstaller removes Growler's private copy of `uv.exe`, if present.
Shared uv-managed Python installations and CPython installed by older
Growler builds can remain available to other environments.
