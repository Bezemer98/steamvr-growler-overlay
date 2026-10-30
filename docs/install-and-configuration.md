# Installation: server and VR PC

For the current VR client, use [native DCS panel setup](NATIVE-DCS-PANEL.md).
It replaces external-overlay capture with a DCS GUI hook and windowless relay.
The server setup below remains applicable.

This is a development build. Review on 30 October confirmed that the hook and
diagnostic hook are installed and that the test mission registered its VR API.
The 30 October implementation now sends commands through the mission wrapper
and receives replies through DCS user events, bypassing empty Lua return values.
The real DCS mission/API status round trip passed on 30 October after the
request-ID correction. Paired-pilot controls and SteamVR verification remain
outstanding. The current
firewall state was not audited. See [review and evidence](review-2026-10-30.md)
and the [overview image](growler-vr-overview-2026-10-30.png). The steps below
describe installation and testing, rather than a claim that each step succeeded.

## What runs where

| PC | Required components |
| --- | --- |
| Server: 192.168.1.76 | DCS dedicated server, mission script, Growler server hook, Python TLS bridge, server certificate and private key |
| VR PC: 192.168.1.75 | DCS client, SteamVR, Python overlay, LAN connection profile |

The VR overlay connects to 192.168.1.76:44321 over TCP. The bridge connects to
the DCS hook on 127.0.0.1:44322 inside the server PC. Keep both server processes
running during play: DCS dedicated server and the Python bridge.

## 1. Server: prepare Python

Work in this project folder:

C:\Users\koenb\Documents\ChatGPT\SteamVR growler overlay

The commands below assume a working 64-bit Python 3.11 or newer is installed
and available as python. Check it with `python --version`. The previously
attempted `.venv` was incomplete; these steps use a separate `.venv-server`.

Open PowerShell in this project folder and run once:

```powershell
python -m venv .venv-server
.\.venv-server\Scripts\python.exe -m pip install -r requirements-server.txt
```

Only the server requirements are needed here. The server does not need SteamVR,
PySide6, or OpenVR for the bridge.

The server certificate and key already exist in config/private. Preserve them.
The prepared config/connection.lan.json already matches their fingerprint.
For a fresh installation only, create the server identity with:

```powershell
.\.venv-server\Scripts\python.exe -m server.setup_connection --host 192.168.1.76
Copy-Item config\private\connection.local.json config\connection.lan.json
```

Setup reuses an existing certificate. Do not replace the certificate/key casually:
a replacement needs an updated connection profile on every pilot PC.

## 2. Server: install the DCS integration

Stop the dedicated server before making these changes. Back up the test mission
and autoexec.cfg first. Leave SRS, LotATC, Tacview, and other hooks in place.

Copy this project file:

`dcs\Growler_AEA_Hook.lua`

into:

`C:\Users\koenb\Saved Games\DCS.release_server\Scripts\Hooks\Growler_AEA_Hook.lua`

You do not need a Growler_AEA_VR_Users.lua file for normal in-game pairing.

In the test mission, replace the original Growler script-load action with this
project's `dcs\Growler_AEA_Script.lua`. This is the adapted mission script.
Load it once; do not also load the original script. If the Mission Editor embeds
the script in the .miz, reselect the updated file in the trigger and save the
mission. Merely changing an external Lua file will not update an embedded copy.

Player unit names must start with `[EA-18G]`, for example `[EA-18G] Test 1`.
This is the unit name checked by the script. Each eligible aircraft retains
its own jammer state.

Some DCS versions restrict the hook-to-mission API. If required by your installed
version, merge these entries into:

`C:\Users\koenb\Saved Games\DCS.release_server\Config\autoexec.cfg`

```lua
if not net then net = {} end
net.allow_unsafe_api = { "userhooks" }
net.allow_dostring_in = { "mission" }
```

Preserve other settings and entries already present. See [DCS notes](../dcs/README.md).
Keep any extra destinations needed by your other installed tools; the replacement
Growler hook itself requires only `mission` as a destination.

## 3. Server: start the bridge and allow the VR PC

From this project folder in PowerShell:

```powershell
.\.venv-server\Scripts\python.exe -m server.bridge --cert config/private/server.crt --key config/private/server.key
```

Leave this terminal running. The bridge listens on TCP 44321 on the server's
network interfaces. Restart the dedicated server to load the new hook, and load
the updated test mission.

About 12 seconds after mission start, inspect the DCS log for
`Mission sandbox/API round trip verified`. This confirms the mission/API event
reply path without needing a pilot to pair first. A failure or timeout means
the live handoff still needs investigation; do not treat the local tests as a
substitute for this check. See [bridge fix notes](mission-bridge-fix.md).

If Windows Firewall blocks the connection, run this once in an administrator
PowerShell on the server. It allows only the VR PC on a Private network profile:

```powershell
New-NetFirewallRule -DisplayName 'Growler VR LAN test' -Direction Inbound -Action Allow -Protocol TCP -LocalPort 44321 -LocalAddress 192.168.1.76 -RemoteAddress 192.168.1.75 -Profile Private
```

This guide does not apply the rule automatically. Keep the server's network
profile in mind if the rule does not match. No router forwarding is needed for
this LAN test. Port 44322 remains loopback-only.

## 4. VR PC: copy and install the client

Extract `dist\Growler-VR-client-LAN.zip` into a folder such as `C:\GrowlerVR`.
The extracted folder should contain:

```text
overlay\                  Python client code
config\connection.lan.json Server address and certificate fingerprint
requirements.txt          Client dependencies
CLIENT-INSTALL.md         Short client instructions
```

Alternatively, copy those same files manually from the server project.
Do not copy config/private, server.key, server.crt, a server virtual environment,
or another pilot's generated credential file. The VR PC needs no DCS server hook
and no server-side Python bridge.

Install a working 64-bit Python 3.11 or newer on the VR PC. Open PowerShell in
C:\GrowlerVR and run once:

```powershell
python -m venv .venv-client
.\.venv-client\Scripts\python.exe -m pip install -r requirements.txt
```

The client requirements install PySide6 and OpenVR. Keep the extracted folder
writable so the overlay can save this PC's private credential alongside the
connection profile.

## 5. First connection: desktop test, then VR

On the VR PC, while DCS server and the bridge are running, check TCP reachability:

```powershell
Test-NetConnection 192.168.1.76 -Port 44321
```

Expect `TcpTestSucceeded : True`. This checks network reachability only.

From C:\GrowlerVR, launch the desktop panel first:

```powershell
.\.venv-client\Scripts\python.exe -m overlay.ui --config config/connection.lan.json --desktop
```

Join the DCS multiplayer server from the VR PC and occupy an eligible aircraft.
Keep the overlay connecting. It displays `/growler <code>`; enter that complete
command in DCS multiplayer chat. The server should confirm pairing, and the
panel should show the occupied aircraft's state. No UCID needs entering.

The first launch creates `config\connection.lan.pilot.local.json`. Keep it on
that PC; it contains private pilot credentials. Pair again after a DCS server
restart. Closing and reopening the overlay normally reuses the pairing while
the server hook remains loaded. Pending pairing requests expire in 120 seconds;
the connecting overlay renews them after expiry.

Once the desktop panel works, close it. Start SteamVR, use SteamVR as DCS's
active runtime, and relaunch without --desktop:

```powershell
.\.venv-client\Scripts\python.exe -m overlay.ui --config config/connection.lan.json
```

The overlay should appear through SteamVR. Ctrl+Shift+F9 toggles it while the
app has keyboard focus. Verify a control change, the existing F10 fallback,
spectator behavior, and slot changes. Controls should follow your current
eligible unit. A second pilot in a different eligible unit should get separate
jammer state.

## 6. Normal startup after installation

Server PC: start DCS dedicated server with the updated mission, and run the
Python bridge command from step 3.

VR PC: start SteamVR and DCS, join the server, and run the overlay command from
step 5 without --desktop. Pair in DCS chat if the server has restarted.

## 7. External pilots later

Copy config/connection.lan.json to config/connection.external.local.json and
change only host to your public IP or DNS name. Keep the port and fingerprint.
Distribute that profile with the client through a trusted channel. Forward TCP
44321 to 192.168.1.76:44321 and configure an appropriate server firewall rule;
the LAN test rule above allows only 192.168.1.75. Preserve the two PCs' LAN
addresses, for example through DHCP reservations.

Pilots do not install or manually verify a CRT. During TLS setup, the server
sends its certificate and the client compares its SHA-256 fingerprint with the
trusted profile before sending credentials. A mismatch blocks connection. The
server's private key stays on the server. The initial trust comes from obtaining
the correct client/profile from you.

A public IP change requires an address update. A certificate replacement or
renewal requires a trusted profile update because this build pins the complete
certificate. The client also supports conventional CA/hostname verification if
you later use a publicly trusted certificate matching a DNS name and omit the
cert_sha256 field. The generated self-signed identity uses the pinned mode.

## Development verification

```powershell
python -m pip install -r requirements-test.txt
python -m unittest discover -s tests -v
```

The current checks exercise real local TLS and separate Lua 5.1 environments,
including discarded wrapper returns and asynchronous mission events. A live
two-PC DCS/SteamVR test remains outstanding.
