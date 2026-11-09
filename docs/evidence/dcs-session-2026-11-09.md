# DCS session feasibility evidence, 9 November 2026

## ServerPC baseline

- Installed dedicated and desktop DCS builds on ServerPC were
  `2.9.31.29434`. Their installed `Scripts/RPC.lua` hashes matched
  (`50d9ebd4ffd7c25dffddbc3c111dd631b2210f6bbdac181d023f121a98f2121d`).
  The module calls `net.send_rpc_request` for events and gives handlers the
  DCS-supplied sender ID. This inspection establishes the API shape.
- Codex installed the read-only probe from revision `11c4929` on ServerPC.
  The installed probe SHA-256 was
  `460c8a8f2af235d15a2ad797f35d95cc7b04065afb8ff287da72c299d4dd4345`.
- Codex launched the usual dedicated-server profile. On 9 November at
  18:28 UTC, `dcs.log` reported the probe loaded, mission loading,
  simulation start and resume. ServerPC observed UDP 10308 owned by the
  dedicated server.
- The baseline mission loaded its embedded adapter v1.5. The installed
  legacy hook logged its loopback listener and subsequently verified the
  mission sandbox/API round trip. This was a probe baseline with the
  installed hook. The experimental session deployment requires the updated
  hook and the repository's mission adapter v1.6.
- LotATC and Tacview initialized in the baseline mission. SRS and the other
  installed hooks stayed in place. Concurrent behavior during 4G RPC use
  remains pending.

## Automated verification

Real Lua handlers were exercised through mocked DCS callbacks, including
player identity, recycled IDs, slot context, deduplication, rate limits and
late mission events. Loopback tests covered correlation and datagram loss.
The server installer was tested against a disposable Saved Games profile
without a Python runtime or TLS key. All 316 tests passed with Windows
loopback access enabled for the TLS tests. The experimental session and
explicit TLS ZIPs passed archive integrity and credential exclusion checks.

## Read-only probe over 4G

The operator installed the probe, joined from the 4G PC and supplied the
client log. Both machines reported DCS `2.9.31.29434`. The server log
showed one directed reply for each of the six client request IDs.

| Payload | RPC JSON envelope | Client round-trip times |
| --- | ---: | --- |
| Unicode and escaping sample (54 bytes) | 81 bytes | 55 ms, 67 ms |
| Padded sample (4096 bytes) | 4123 bytes | 67 ms, 49 ms |
| Escaping-heavy sample (4096 bytes) | 8165 bytes | 68 ms, 54 ms |

All six payloads matched. The client recorded no timeouts, duplicates or
late replies in this run. Its log also recorded mission load, simulation
start, stop and disconnect. The exchange ran after simulation start. The
machine clocks differed, so the timings above come from the client's
round-trip measurements. No router or firewall change was made for the
probe.

## Experimental session deployment

Codex installed revision `8e0aab5` on ServerPC, selected `dcs-session`
and updated the active test mission to embedded adapter v1.6. The updater
backed up the hook and mission. Installed server hook SHA-256 was
`c4b0ec1db78460768a444cd1da310558aefcc34f984a22513b015555e6823a7c`.
On restart, the server registered the session RPC handlers, loaded adapter
v1.6 and passed the mission sandbox/API round trip. ServerPC observed the
dedicated process listening on UDP 10308 and no TCP 44321 or 44322 listeners.

## Full panel connection over 4G

The operator reported the panel connected after manually launching the
relay with the session profile. ServerPC logged `DCS EW session v1
negotiated` at 19:17:56 UTC and observed an established DCS TCP connection
on 10308 with neither Growler TCP listener present.

The operator later confirmed automatic relay startup on the 4G PC after
repairing the scheduled task to watch the executable used by the normal
shortcut. The operator saw the LAN VR aircraft on the 4G panel's HSD
datalink and confirmed that the VR relay worked when DCS was launched
with its explicit OpenBeta profile. Live VR startup with the normal
shortcut and the remaining interaction checks are pending.
