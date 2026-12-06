# HSD status starvation investigation — 6 December 2026

Server PC SERVERT, branch codex/emitters-tracks, baseline e13b1a2. Client-only
change; installed files and running processes are unchanged. Adapter remains
1.18, protocol v1. The source revision is the commit containing this evidence.

## Supplied live evidence and limits

The refreshed VR PC runtime log records reconnects during GUI initialization and
slot loading, with the last transport connection established at 17:50:37 local.
The DCS log continues through approximately 17:54 with no repeat of the previous
WidgetSetEnabled GUI/LuaHooks failure. There is no logged later transport loss.
The user reports continued in-flight/HSD apparent reconnects. Server logs confirm
adapter 1.18 and the mission API round trip. Raw logs/private JSON are not in Git.

This does not prove a LAN bandwidth failure or measure the live RPC round-trip
time. The existing logging did not identify UI status expiry while the underlying
transport stayed connected, so the exact live cause remains to be confirmed.

## Reproduced scheduling defect

The real NetworkWorker previously ran STATUS, TARGETS, MAP and DLINK serially in
one scheduling pass. A deterministic test with 1.2-second simulated completion
times and a healthy connection produced 4.825 seconds between status completions.
That exceeds the native relay's unchanged four-second state-freshness gate and
can make controls unavailable even without a transport disconnect. The regression
failed against the previous scheduler and passes with this change.

The worker now rechecks STATUS/SET scheduling after one auxiliary read, choosing
the oldest-due eligible TARGETS/MAP/DLINK stream to avoid starvation. The same
slow-completion test keeps status intervals below four seconds, services every
stream and sends no SETs. Existing real-Lua-hook pacing/single-waypoint tests pass.
Only one mission request remains outstanding; no dispatched SET is replayed.

Relay logs now emit a single warning when ready status expires while connected,
and a recovery message when freshness returns. Native DCS logs emit bounded
ready/unavailable transitions and local-reply stale gaps, including the active
page. These distinguish this failure class in a subsequent live capture.

## Validation and deployment

Full suite: 411 tests, 410 passed and one SDL2 dependency skip. Focused worker
and relay tests: 25 passed, including freshness diagnostics and stream fairness.
The relay tests deliberately age status to exercise its fail-closed behaviour.
git diff --check passes. No UI layout/text change, mission rebuild or new
screenshots are required for scheduling and diagnostic logging.

Pending: install this branch on VR PC with DCS closed, restart DCS and repeat the
in-flight HSD test. No server/mission update is needed for this fix. If apparent
disconnects remain, inspect the new runtime STATUS warnings together with DCS
EW-state/local-reply logs. Startup loading gaps are still a separate possible
source of heartbeat messages. Client installer backups / preceding source
revision provide rollback; no DCS process was stopped or restarted here.
