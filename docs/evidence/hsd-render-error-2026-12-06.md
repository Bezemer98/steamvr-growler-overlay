# VR PC HSD / relay diagnosis — 6 December 2026

Branch codex/emitters-tracks, baseline 8bf4a2a. Supplied VR PC DCS and Growler
runtime/supervisor logs were inspected locally; raw logs and private JSON were
not copied into Git. DCS log timestamps are UTC; runtime timestamps are local
Amsterdam time, one hour later in this capture.

## Observed live evidence

At 17:22:01 and 17:22:02 local time, native GUI callbacks fail in
WidgetSetEnabled / Growler_NativePanel.lua render line 677. Repeated LuaHooks
errors and suppressed duplicates follow. The callback stack includes the
SEND TO JET and emitter-row controls. The shared render function updates hidden
EMITTERS controls even on HSD, so switching tabs does not isolate this error.

The runtime reports stale native heartbeats at 17:21:17, 17:21:39 and 17:21:44,
during initial GUI construction / loading / slot entry. Its last reconnect is
17:21:48, followed by no reported link loss until session exit at 17:28:14.
Those startup events precede the captured GUI failures; the logs do not establish
that the GUI bug caused all earlier heartbeats. No RPC payload/timeout error or
LAN bandwidth saturation is demonstrated in this capture. DCS ping samples of
10.9 ms and 2.1 ms do not measure RPC processing capacity.

ESM settings applied is retained by relay command_finished and returned on
subsequent polls. Seeing it repeatedly is not itself evidence of repeated SETs.
Separately, SEND TO JET stopped at 17:22:33 with Waypoint page changed. This fix
does not disable or claim to repair that cockpit-page safety check.

## Fix and automated evidence

An unresolved estimated position makes the emitter-row enable expression nil
in transfer mode. DCS requires a boolean. Coerce that expression to an explicit
boolean. The stricter fixture also catches a nil waypoint-slot enable expression
before transfer mode is initialized; use an explicit jetMode==true comparison.

The Lua widget fixture now enforces boolean arguments, rather than silently
accepting nil. New regression enters transfer mode with a bearing-only track,
switches to HSD, processes further replies and verifies continued polls without
issuing SET commands. All 68 native-panel tests pass. Full tracked suite:
404 tests, 403 passed and one SDL2 dependency skip. git diff --check passes.

Generated Qt previews inspected: [disabled bearing-only transfer rows](../../screenshots/emitter-tracks/47-bearing-only-transfer-disabled.png)
and [HSD after switching](../../screenshots/emitter-tracks/48-hsd-after-unresolved-transfer.png).
They are native-widget fixture renders, not new live DCS/VR captures.

Client-only change: mission adapter remains 1.17. No installed files, processes,
timeouts, polling rates or network settings were changed. Pull this branch and
rerun autoinstall.bat on VR PC with DCS closed, then restart DCS. A mission/server
update is not needed specifically for this fix. Live confirmation of the fix
and any remaining startup-heartbeat issue is pending. Use the client's installer
backups / preceding checkout revision for rollback.
