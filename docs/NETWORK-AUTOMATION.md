# Growler network automation

For the opt-in external-client mode, see
[DCS session migration and rollback](DCS-SESSION.md). The server task and
listener details below describe the TLS compatibility path.

## Server installation

Use a local checkout and a local Python environment. Keep the existing TLS
certificate and private key under `config\private`. From elevated PowerShell
under the same Windows account that runs DCS Server, with DCS closed, run:

```powershell
.\update-dcs-server.bat -SkipPull -DcsExecutable 'C:\Program Files\Eagle Dynamics\DCS World Server\bin\DCS_server.exe' -Mission 'C:\DCS missions\Operation.miz'
```

Replace the paths with your actual executable and mission. Repeat the mission
update for every Growler mission, or reselect the staged script in Mission
Editor and save each mission. DCS should log `Mission adapter v1.6 loaded`.
For subsequent updates from the same checkout, use the updater without
`-SkipPull` and with DCS closed. The updater pauses the registered supervisor
before pulling or copying files, then starts it after a successful update.
If an update fails after pausing it, fix the issue and rerun with
`-DcsExecutable` to restore the registration.

`Growler-DCS-Server` starts at Windows boot under the DCS account through
Task Scheduler's S4U logon. It can run before interactive login. Windows must
allow that account to log on as a batch job. Its checkout, Python, certificate
and private key must be readable through a local drive by that account without
network authentication or EFS. The installer keeps existing file permissions.
The startup task supervises DCS when it starts independently.

## Client installation

Follow [client setup](CLIENT-INSTALL.md). The native installer with
`-DcsExecutable` registers `Growler-DCS-Client` at that account's login.
Start DCS through the usual shortcut and join the configured server. Open
the native panel with **Ctrl+Shift+J**.

The client profile contains two addresses. `host` and `port` are the TLS
bridge, and `dcs_endpoint` is the IPv4 address and game port reported by DCS.
For the LAN profile these are `192.168.1.76:44321` and
`192.168.1.76:10308`. Edit `dcs_endpoint` if your DCS game port or join address
differs. For a different connection file, pass `-Connection` to the native
installer. The configured endpoint must match exactly before an RPC probe is
sent. Native clients require the matching protocol. Legacy desktop clients
can still use their existing authentication flow.

## Lifecycle and diagnostics

- One registered instance per role per machine. The supervisor matches the
  installed executable path, Windows account SID, profile selector and process
  creation time. Default profiles are `DCS` and `DCS.release_server`. For
  other profiles, pass `-DcsProfile` and `-ProfileSelector` and keep the
  matching `-w <profile>` argument in your normal shortcut. Hosting with
  `DCS.exe` also requires `--server` and an explicit profile selector.
- The server bridge uses TCP 44321 and the client relay uses loopback UDP 44324.
  A conflicting listener is left running and reported as unverified. Close an
  existing manual Growler runtime yourself to let the supervisor take over.
- Logs are in `config\growler-{client,server}.local.log` and
  `config\growler-{client,server}.local.runtime.log`. The supervisor records
  process and port decisions. The runtime log records listener setup and, on
  the client, link changes. Task Scheduler's Last Run Result helps diagnose
  failures that occur before Python can open a log.
- Rerun the corresponding install command to repair the task or update its paths.
  To remove only the automation, run the following from its installed checkout.
  Use `Server` instead of `Client` on the dedicated server.

```powershell
.\scripts\install-network-automation.ps1 -Role Client -Action Uninstall
```

## Live acceptance

The checked-in implementation uses the RPC mechanism shipped with DCS. Automated
tests exercise Lua handlers, TLS and relay state. Test the following in a private
DCS multiplayer mission before using it for normal flights.

1. Confirm the server hook logs `Automatic pilot matching RPC handler registered`.
   Start DCS from the existing shortcuts and verify each supervisor starts one
   invisible runtime. For unattended operation, repeat after a server reboot
   before interactive login.
2. Join as a spectator and look for `NO GROWLER SLOT`, then occupy an eligible
   aircraft and verify `READY`. Inspect sender and other players' chat and
   history during matching. Confirm RPC works with the site's other hooks
   installed and when the mission is paused or loading.
3. Join with two pilots from the same network, preferably with duplicate
   display names. Change slots and coalition, disconnect and rejoin, and
   restart the server. Verify only the current occupied aircraft is controlled.
4. Join another server and test the configured server with the Growler hook
   absent and with the TLS bridge pointing to the wrong DCS hook. Verify
   controls stay disabled and chat remains clear.
5. Test a runtime crash, DCS exit and rapid relaunch, a pre-existing manual
   runtime, and installer repair and removal. Confirm the expected task and
   log states and that unrelated processes stay running.
