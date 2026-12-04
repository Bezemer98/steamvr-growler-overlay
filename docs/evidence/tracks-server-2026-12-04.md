# Tracks server deployment · 4 December 2026

## Push

The user requested pushing Tracks, generating a mission and updating DCS.
Verified Server PC as `SERVERT`. The dedicated server was already stopped.
Runtime source and mission generator revision
**`1ea7e944eb158582e785105e4c90f2dcd5660b47`** were pushed to `origin/Tracks`.
The implementation was previously committed as `be13e4a`. Subsequent evidence
commits update documentation without changing the installed runtime source.
Pre-existing untracked work was excluded from these commits.

## Generated mission PASS

Generated `build/Tracks/Marianas Growler Tracks.miz` using
`scripts/build-tracks-mission.py` and the existing profile mission
`Missions/Marianas Growler HSD Test23mi333z.miz` as a read-only template.
The generated archive contains the committed adapter 1.9 and passes ZIP CRC
and Lua 5.1 mission/script compilation checks. Two focused generator tests pass.

The scenario retains the template's SA-10 site, payloads and aircraft types.
Slots are `[EA-18G]1-1` in the CJS EA-18G and `[EA-18G]1-2` in the stock Su-25T.
The new briefing identifies both actual aircraft types. Each flight starts
heading grid north with a 35 km route leg to build a crossing baseline.
At the EA-18G starting speed this leg takes about 2.6 minutes. Begin with TX
off. Cooperative fusion and TDOA remain outside this build.

Installed mission path is relative to the verified `DCS.release_server` profile
at `Missions/Marianas Growler Tracks.miz`. The original template still hashes
to `0a205cc76c0a495413f2a199eafdd0b10dc42b8256ac5fa25c88cc28cbfed0b2`.

## DCS installation and startup PASS

Used the existing server autoinstaller with explicit profile and new mission
arguments. It installed the hook and adapter source, updated the embedded
mission copy and retained DCS session transport. Compared installed source,
embedded script and hook bytes against the committed checkout.

| Installed artifact | SHA-256 |
| --- | --- |
| Test mission archive | `a0992a95eb06eac9a45734209790b988b51ed533cfe2468f5967b3aabe6c863b` |
| Mission adapter source and embedded Lua | `b388d08efce2c7183584813691aea038d4d622fe0a9fabe81911e106e65ff82f` |
| Server hook | `f12155285db662f5506d413105b3f269bb60bd643f77a4c569386aea701035a3` |

Added the generated mission as rotation entry 3 and selected it as startup.
Both previous rotation entries remain present. Backed up the settings first.
Started the verified dedicated-server executable with `-w DCS.release_server`.
DCS version is **2.9.32.30490**, adapter **1.9**, session protocol **v1** and radar
emission model **v1**. The server owns its existing UDP game listener on 10308.

Sanitized startup markers below use UTC. Amsterdam/CET is one hour later.

```text
20:04:27.263 Experimental DCS session EW RPC handlers registered
20:04:27.686 loading mission from .../Missions/Marianas Growler Tracks.miz
20:04:37.404 simulation started, state=ssRunning
20:04:38.209 Mission adapter v1.9 loaded (gameplay baseline v2.0; protocol v1)
20:04:49.209 Mission sandbox/API round trip verified
```

No Growler track-sampling or mission Lua error was observed in this startup
window. The log contains unrelated terrain/CJS asset warnings during module
loading. Server startup/API verification supplies no live client geolocation,
LAN/external, multiplayer isolation or headset evidence. Those checks remain
pending on VR PC and 4G PC with their actual connection recorded.

## Backups and rollback

Paths are relative to `DCS.release_server`.

- Previous hook and loose source are in
  `Scripts/GrowlerBackups/20261204-210328-026/`.
- The installer also backed up the generated mission before updating its ZIP
  entry as `Missions/Marianas Growler Tracks.miz.20261204-210328-026.bak`.
- Previous rotation settings are in
  `Config/serverSettings.lua.tracks-20261204-210359.bak`.

For rollback during a coordinated closed-DCS window, restore the previous
rotation settings and the backed-up hook/source. The previous startup mission
remains available under its original name and contains adapter 1.8. Start the
same profile and confirm its adapter/API log markers. Keep the generated test
mission for evidence.

## VR PC update

Close DCS and a manually launched relay. In the existing client checkout, check
for local edits, fetch `origin`, switch to `Tracks` and pull with `--ff-only`.
Run `autoinstall.bat`, selecting the usual DCS client/profile if prompted.
Start DCS normally, join the server, choose `[EA-18G]1-1`, and open HSD with
Ctrl+Shift+J. Keep TX off and fly the northbound route while watching bearings,
estimated centres and ellipses. Check expansion, heading-up, mouse picking,
small-size readability and performance in the headset. Record the client Git
revision and actual connection with the results.
