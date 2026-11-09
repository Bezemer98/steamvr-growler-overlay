# Pilot control protocol

## DCS session v1

The `dcs-session` transport uses directed DCS RPC events with positional
arguments. The server uses the DCS callback sender and live slot information.
The client accepts replies only from the current DCS server ID and current
connection. This transport uses DCS session identity.

| Event | Arguments after the DCS-provided sender |
| --- | --- |
| `GrowlerEWHelloV1` | Version (1), client challenge (32 lowercase hex) |
| `GrowlerEWRequestV1` | Version (1), server generation, increasing positive 31-bit request ID, operation, action, value, command context |
| `GrowlerEWReplyV1` | Version, challenge or server generation, ID (0 for hello), boolean success, UTF-8 payload |

Successful hello replies echo the challenge in the correlation field and
carry the new generation string as payload. The generation selects the v1
capability set. The operations are STATUS, TARGETS, MAP (summary or filtered
coordinate page), DLINK (FLIGHT or GLOBAL), and SET (including the read-only
waypoint snapshot used by SEND TO JET). Omitted action, value and context use
empty strings. SET requires the current STATUS command context. Successful
operation replies carry mission JSON. Failure replies carry short text.

The mission JSON limit is 4096 bytes before RPC JSON escaping. A request
can have one mission operation in flight per player. A per-generation
high-water mark rejects replayed IDs without retaining unbounded history.
No operation is automatically resent after dispatch. An expired SET reply
means the outcome is unknown and the relay reconnects to refresh STATUS.
Slot changes invalidate command context and outstanding mission replies.
The local relay continues to use authenticated loopback UDP on 44324.
Session SET exposes the native panel's action set and the waypoint snapshot.

The relay sends the outstanding operation in a key-authenticated UDP poll
reply with a single-use local ticket. The native hook dispatches a ticket
once, then includes its RPC reply in subsequent polls until another operation
arrives. Dropped local datagrams can recover without resending the WAN
operation. The local client-to-relay datagram cap is 16384 bytes in session
mode and the relay-to-client cap is 60000 bytes. The local key remains on the pilot PC.

When a controller toggle is configured, the relay also includes
`hotas_epoch` and `hotas_count` in its authenticated local replies.
The panel treats a new epoch as a baseline and toggles on an odd increase
in the count. The button press stays on the pilot PC.
