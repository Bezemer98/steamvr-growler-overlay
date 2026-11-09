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

## Live verification pending

The 4G operator will join and return client probe logs. Payload sizes,
latency, delivery, restart behavior, actual gameplay and coexistence during
traffic, and EW operation with both server TCP listeners absent remain
unverified. No router or firewall change was made for the probe.
