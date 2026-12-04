# Server installation · 4 December 2026

## Scope and revision

- User requested installation of the new radar jamming code on the server.
- Machine verified as `SERVERT` (Server PC). DCS was stopped before installation;
  no running server session was interrupted. Other services were not stopped.
- `git pull --ff-only origin codex/radar-based-jamming` succeeded and reported
  up to date at **`e3059726e350ecf14fe88eaa70e76f1089c4936c`**. This is the
  runtime source revision installed below. Subsequent documentation commits
  record this deployment without changing the installed runtime source.
- Profile: `DCS.release_server`. Startup rotation entry 10:
  `Missions/Marianas Growler HSD Test23miz.miz`.
- DCS dedicated server **2.9.31.29434**. Mission adapter **1.7**, radar emission
  model v1, session protocol v1. Hook identified by the source revision/hash.
- Verification was local to Server PC. No pilot clients participated, and no
  LAN, external-access, two-player, desktop-client or headset test was run.

## Installation and verification PASS

At approximately **12:42 CET**, ran the existing `scripts/autoinstall-server.ps1`
entry point used by `autoinstall-server.bat`, with the explicit profile and
startup mission. It backed up and replaced the embedded mission script, server
hook and loose mission source, and retained DCS session transport.

Verified the mission ZIP integrity, its single integrated script entry
`l10n/DEFAULT/Growler_AEA_Script.lua`, and adapter 1.7. The embedded bytes, loose
mission source and installed hook matched the checked-out runtime source.
`Scripts/Hooks/Growler_EW.transport` contained `dcs-session`.

| Artifact | SHA-256 after installation |
| --- | --- |
| Updated mission archive | `044f6f3fe04a2fe15142bae03f341f55ace874d717b336420b5e8b3f66ebf5ee` |
| Installed server hook | `f12155285db662f5506d413105b3f269bb60bd643f77a4c569386aea701035a3` |

Started the installed `DCS World Server/bin/DCS_server.exe` with
`-w DCS.release_server`. The existing resume configuration advanced the mission
without an interactive login or settings change. The server stayed running.

Sanitized `dcs.log` excerpts below use **UTC**; add one hour for Amsterdam/CET:

```text
2026-12-04 11:42:59.534 DCS/2.9.31.29434
2026-12-04 11:43:25.306 Experimental DCS session EW RPC handlers registered
2026-12-04 11:43:38.841 simulation started, state=ssRunning
2026-12-04 11:43:39.655 [GrowlerAEA] Mission adapter v1.7 loaded (gameplay baseline v2.0; protocol v1)
2026-12-04 11:43:50.389 Mission sandbox/API round trip verified
```

The configured game port was read as **10308** and the running dedicated-server
process owned its UDP listener. No Growler TCP listener on 44321/44322 was found
on that process. This does not establish LAN/external reachability.

No Growler Lua update/jamming/defense error was observed in this startup window.
DCS also logged terrain/CJS asset messages and a missing
`Scripts/net/DCSServerBot/DCSServerBotConfig.lua` for the separate
`DCSServerBotGameGui.lua` hook. Those integrations were outside this update and
were not edited or repaired; the Growler adapter and API check succeeded.

## Backups and rollback

Paths below are relative to the installed `DCS.release_server` profile:

- Mission backup:
  `Missions/Marianas Growler HSD Test23miz.miz.20261204-124224-925.bak`.
  Its SHA-256 matches the pre-install archive:
  `0f8634874b808d3bed583f17915f86366584d456c7c925058a37ff9058b1b3c1`.
- Previous hook/source:
  `Scripts/GrowlerBackups/20261204-124224-925/`.
  The backed-up hook matches its pre-install SHA-256:
  `b06b1dff246722a676207102ca57fe7751b60aceed448c38b3bd3efc572b3064`.

For rollback, coordinate a closed-DCS window for this profile, restore the
mission backup to its original mission filename and the backed-up hook/source
to their respective installed paths, then restart this profile. Verify the
restored adapter version and mission API check in the new log. Preserve other
profiles, hooks, missions and services.

## Remaining acceptance

Both pilot PCs still need the same branch and their client installer update.
The new hook, mission, relay and native panel must be used together for paged
individual radar picks. Actual radar suppression/recovery, tracking/launch
effects, two-player isolation, datalink, waypoint handoff, reconnect/slot changes
and VR rendering/input/performance remain pending. Follow the
[radar jamming procedure](../RADAR-JAMMING.md#evidence-and-live-acceptance).
