# Mission API and session contract

The server hook calls **GROWLER_AEA_VR_API** in the mission sandbox. These are internal functions. Each receives player identity from the authenticated session. UI strings cannot grant ownership.

| Request and function | Purpose |
| --- | --- |
| STATUS • status(player, slot) | Ready state, mission version, pod and receiver state |
| TARGETS • targets(player, slot, offset) | Bounded items, nextOffset and omissions |
| MAP • map(player, page, filter, rangeNm, slot) | Ownship and contact estimates |
| DLINK • dlink(player, scope, slot) | FLIGHT or GLOBAL peers and associations. OFF stops the read. |
| SET • command(player, action, value, slot) | Validated change for the bound aircraft |

## Example • one explicit binding

For **pod_target**, the value is station, channel and receiver-local ID separated by colons. **P3:1:NONE** clears channel one at P3. Stations are P3, P6 or P9. Channels are 1 or 2 subject to pod capacity. A change requires podAssignmentVersion and podAssignmentTransportVersion equal to 1. Recheck role, quality, band, duplicate assignments and radar runtime identity in the mission.

[![A dispatched command and the lost-reply path](images/timeout.png)](images/timeout.png)

## Bounds and failure handling

The hook allows 32 clients, one outstanding mission request per player, a 4096-byte mission payload and a three-second mission reply timeout. Other layers have their own deadlines. Preserve sequence and generation checks. Correlate replies with their request. Drop stale results after slot changes.

> **Unknown outcome.** A lost reply can follow a successful SET. Never replay that dispatched SET automatically. Fetch fresh STATUS in the current context and reconcile first.

Change both validators, the mission, the relay and the UI together. Exercise invalid values, stale contexts, oversized frames and timeout behaviour in tests. See [the detailed protocol history](https://github.com/Bezemer98/steamvr-growler-overlay/blob/main/docs/protocol.md).
