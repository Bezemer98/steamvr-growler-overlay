# Repeated EW cutout: local reply sizing — 6 December 2026

Server PC SERVERT, branch codex/emitters-tracks, baseline d229fea. Client-only
change; no installed files or processes changed. Mission adapter stays 1.18.

Fresh VR logs show repeated STATUS expiry at approximately 4.03–4.06 seconds
with the transport still connected, recovery 0.5–1 seconds later, and native
local-reply stale gaps on HSD and ESM. No repeat widget-argument errors appear.
The previous scheduler fix did not resolve the reported live failure.

A real six-radar mission-fixture snapshot produces a 9585-byte local JSON reply.
Truncating it at 8192 bytes fails JSON decoding. The previous native hook silently
ignored decoding failures. Expired status removes most snapshot data, shrinking
the reply and permitting temporary recovery: consistent with the observed cycle.
[LuaSocket 2.0.2 UDP documentation](https://sources.debian.org/data/main/l/luasocket/2.0.2-3/doc/udp.html)
describes the older 8192-byte implementation limit; newer versions support larger
buffers. The exact deployed DCS socket build was not measured, so this remains
a strongly supported explanation requiring live confirmation, not a claimed
measurement of that build's hard limit.

Private loopback frames now keep every packet <=7000 bytes. Authenticated,
sequence-bound bounded reassembly applies complete snapshots only. Missing,
reordered, duplicate, conflicting, stale, wrong-session and wrong-token frames
are tested. Relay sends are paced; queues and reassembly have explicit bounds
and expiry. Small messages remain compatible; large messages to old clients
fail closed with an update notice. Installer, uninstaller and client package
include the Lua reassembly module. Logs report splitting/reassembly sizes and
socket version without payload contents or credentials.

Automated PASS: 418 tests, 417 passed, one SDL2 dependency skip. Integration
drives the actual native handler with truncated large JSON, missing fragments,
then an out-of-order complete replacement and verifies readiness recovery.
Paced relay output, authentication, bounds and existing replay/transfer tests
pass. git diff --check passes. No UI layout change or screenshots required.

Pending: update VR PC from this branch, rerun autoinstall.bat with DCS closed,
restart and repeat the in-flight HSD test. Expect Local frames v1 logs on both
ends. No server or mission update is needed. Retain the client installer backups
and preceding source revision for rollback. Raw supplied logs/JSON were not
published; no timeouts, public listeners or SET retries were added.
