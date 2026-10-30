# Mission bridge fix — 30 October 2026

## Live result: passed

The corrected hook was exercised against the real DCS dedicated server
(`2.9.31.29434`) and `Server_test_GrowlerVR_Diagnostic.miz` on 30 October.
The mission sandbox executed the read-only status probe, produced a 50-byte
JSON response, and delivered the correlated user event back to the hook. DCS
logged both `Mission user-event response channel verified` and
`Mission sandbox/API round trip verified`. The test server was then closed
gracefully. No additional hook change was required during this run.

The cause was native coercion of numeric-looking request IDs; the `vr-` prefix
preserved the string ID and resolved reply correlation. Evidence is retained in
[the live test log](evidence/live-mission-bridge-2026-10-30.log).

This verifies the real hook-to-mission status round trip. A paired pilot's
desktop control/status cycle, two-pilot isolation, and SteamVR rendering/input
still need their own live acceptance tests; they were not exercised by this
server-only run. Earlier pending-status statements below describe prior stages.

The hook no longer looks up the jammer API directly in DCS's `scripting`
environment. It executes a server-constructed API expression inside
`net.dostring_in("mission", "...a_do_script(...)...")`. This reaches the mission
DO SCRIPT sandbox where the existing jammer adapter is registered.

The response uses DCS's documented `trigger.action.userEvent` notification to
the hook's `onGameEvent` callback. This bypasses the empty `a_do_script` return
values observed in the server logs. It needs no mission file/network permissions,
extra public port, or change to the jamming calculations. Reference:
[DCS scripting API](https://www.digitalcombatsimulator.com/en/support/faq/1257/).

The hook creates an internal request ID before dispatch, so immediate as well as
delayed events can be matched to the correct pilot connection and TCP sequence.
Pending calls expire after 3 seconds. Replies are limited to 4096 bytes; unknown,
malformed, duplicated, expired, or disconnected-client replies are ignored.
Mission stop cancels pending requests. A command is never automatically retried
after a timeout because it may already have changed state inside the mission.

The mission API, original source, overlay, TLS identity, pilot profile, and
existing network ports are unchanged. Only the server hook must be replaced.
Existing configuration already permits `mission`; no autoexec change is needed
on this server. Preserve permissions used by other installed hooks.

## Validation

All 24 current automated tests passed on 30 October 2026. The replacement was
installed to
`C:\Users\koenb\Saved Games\DCS.release_server\Scripts\Hooks\Growler_AEA_Hook.lua`
and its SHA-256 was verified against the workspace source. The prior hook was
backed up under `backups/dcs-hooks` in the project. No DCS process was restarted;
the startup self-test and full live acceptance checks remain pending.

The Lua regression harness now executes the real nested wrapper in separate
global environments. Its simulated `a_do_script` executes mission code but
deliberately drops its return value, reproducing the observed failure condition.
The mission emits real calls into the harness event queue. Tests cover the
resulting JSON response, two clients, reordered and synchronous events, missing
APIs, missing executors/event support, oversized replies, malformed/late events,
timeouts, mission stop, disconnect, quoting, and a read-only startup probe.

The hook schedules a dummy-pilot status request 12 seconds after mission start.
On success it logs `Mission sandbox/API round trip verified`. This is the first
live acceptance check after restarting DCS. Then verify desktop controls and
status, slot changes and two pilots, followed by SteamVR input/rendering.

Local tests do not claim that the installed DCS build delivers user events
correctly. If it lacks this API or its callback, the request times out without
silently falling back to unsafe mission access. No live DCS process is restarted
by installation of the hook.

The earlier overview image/review records the state before this fix and remains
a historical artifact rather than a live status display.

## Follow-up startup diagnostics v2

The subsequent live run confirmed that the sandbox, mission API, event emission,
and hook callback all worked. It isolated a type-conversion bug: DCS delivered
numeric-looking request ID `"1"` as number `1`, while the hook required a string.
Request IDs now use the nonnumeric prefix `vr-` (for example `vr-1`). The test
event boundary now reproduces DCS's numeric-string coercion, and a regression
checks that the prefixed identifier survives and returns a successful response.

The first live run loaded the new hook and mission API, but the event reply
timed out. The next diagnostic is entirely server-side: restart DCS, load the
same test mission, and leave it running for at least 30 seconds. No pilot,
tablet, overlay, SteamVR, or Python TLS bridge is required.

The replacement hook logs `Startup diagnostics v2 enabled` when loaded. Twelve
seconds after mission start, the read-only probe logs these checkpoints:

- `Diagnostic: dispatching read-only mission startup probe` in the hook.
- `[GrowlerAEA Diagnostic] sandbox entered` plus types of trigger/action,
  userEvent, the mission API, and its status function.
- A fixed scalar event emission and whether its call succeeds.
- API invocation success, payload type and byte count, without payload contents.
- Correlated reply-event emission and whether its call succeeds.
- Hook observation of relevant event argument types and fixed marker matches.
- The outer dispatch's success, return type/size, and missing-executor markers.

These distinguish missing event support, a throwing event function, successful
emission without callback delivery, unexpected callback argument shape, and an
API failure. Sampling is limited to four relevant hook events during a six-second
startup window. Diagnostics log no tokens, player identities, or response bodies
and do not change aircraft state or the existing jammer calculations.
