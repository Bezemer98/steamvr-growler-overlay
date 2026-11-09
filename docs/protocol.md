# Pilot control protocol

## Experimental DCS session v1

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
The existing TLS path still accepts the legacy overlay's mission actions.

The relay sends the outstanding operation in a key-authenticated UDP poll
reply with a single-use local ticket. The native hook dispatches a ticket
once, then includes its RPC reply in subsequent polls until another operation
arrives. Dropped local datagrams can recover without resending the WAN
operation. The local client-to-relay datagram cap is 16384 bytes in session
mode and the relay-to-client cap is 60000 bytes. No packet contains a TLS
pilot credential.

## TLS compatibility v1

The public connection is TLS. The server's Python bridge forwards bytes to the DCS hook bound only to `127.0.0.1`; it does not expose the Lua hook directly. The hook owns authentication and DCS identity checks.

Inside DCS, the hook wraps allow-listed mission API calls in
`net.dostring_in("mission", "...a_do_script(...)...")`. The mission returns JSON
through `trigger.action.userEvent("GrowlerAEA.VR.reply.v1", requestId, ok, payload)`.
The hook correlates that event to the pending TCP request and returns the existing
`RES` record. Empty Lua wrapper return values
are expected and do not indicate success or failure; only the matching event
completes the request. The event timeout is 3 seconds and payload limit is 4096
bytes, so percent-encoded responses fit the client's 16 KiB record limit. One
mission request may be outstanding per client. A disconnected client or stopped
mission cancels pending work; late responses are discarded.

Each record is UTF-8, ends in `\n`, and contains pipe-separated fields. Variable text is percent-encoded as UTF-8 bytes before it is placed in a field. Tokens are random hex strings and never include `|`.

## Native automatic matching

1. The relay waits for an authenticated local hook heartbeat reporting the exact
   configured DCS game endpoint and RPC support. It verifies the TLS bridge,
   then sends `AUTO|1|<pilot-token>|<probe-id>|<offer-secret>`. The probe ID
   and offer secret are independently generated with Python's OS-backed RNG.
2. The updated server hook accepts the pending attempt on that TCP connection
   and sends `AUTO_PENDING|1`. The local relay gives the native hook only the
   probe ID and expected game endpoint.
3. The native hook rechecks the current game endpoint and sends
   `GrowlerMatchProbeV1` via DCS RPC. The server records the RPC sender and
   server-observed UCID. It sends `GrowlerMatchOfferV1` with the ID and secret
   directly to that DCS sender. The native hook accepts an offer from the
   current DCS host for its current probe only.
4. The native hook passes the offer to the local relay. After comparing the
   secret, the relay sends `AUTO_CONFIRM|1|<offer-secret>` on the same TLS
   connection. The hook consumes the attempt and replies `AUTO_OK|1`.

Attempts expire after eight seconds and are bounded by the hook's 32-client
limit. Probe retries are limited to once per second per attempt. An existing
live automatic match wins over competing claims. DCS player connect and
disconnect callbacks revoke matches and pending offers for that player ID.
The pilot token travels only over verified TLS and server loopback. No RPC
payload enters chat. The native relay requires an updated server hook and
reports a missing capability without attempting legacy pairing.

The server resolves occupancy from the matched player ID and its live slot.
Automatic `SET` records append `|<command-context>` using the
`commandContext` from STATUS. The hook rejects stale mission or slot contexts.
The current embedded mission adapter verifies the named aircraft and its pilot.

## Legacy desktop authentication

In-game pairing begins with `PAIR|1|<token>|<pair-code>`. Both values are
independent random 32-hex strings generated on the pilot PC. The hook returns
`PAIR_PENDING|1` until the DCS sender submits `/growler <pair-code>` in chat.
The hook binds the token to that sender's UCID and consumes the code. Pending
codes expire after 120 seconds and are limited to 32 entries. Known tokens get
`PAIR_OK|1`, followed by normal authentication. Dynamic mappings last for the
hook's lifetime. Pairing codes are separate from TCP authentication credentials.

1. Client sends `AUTH|1|<pilot-token>`.
2. Hook validates the token against paired sessions or optional server-local configuration and binds this connection to its DCS UCID.
3. Hook replies `AUTH_OK|1` or `ERROR|AUTH`.

The server hook then resolves the current DCS player name from that authenticated UCID. The client never supplies a DCS player name, unit name, group ID, or UCID.

## Requests

- `REQ|<sequence>|STATUS` requests the authenticated pilot's current panel state.
- `REQ|<sequence>|SET|<action>|<value>` requests one allow-listed state change.
- `REQ|<sequence>|TARGETS` requests the dynamic manual emitter list.
- `REQ|<sequence>|MAP` requests a bounded, read-only tactical snapshot for the
  authenticated pilot's occupied Growler. It has its own one-second rate limit.
  It returns local-meter `ownship` and `contacts` positions (`northM`, `eastM`),
  optional ownship `headingDeg`, selection flags, and total/omitted counts.
  At most 12 groups are included, selected first, with JSON under 3800 bytes.
  An updated hook with an older mission returns `unsupported: true`; the client
  stops probing until reconnect while existing controls remain usable.

Sequence numbers are strictly increasing for a connection. The server rejects malformed, repeated, stale, or unsupported requests. Status and target responses are scoped to the authenticated pilot's active Growler slot.

## Responses

- `RES|<sequence>|OK|<percent-encoded-json>`
- `RES|<sequence>|ERROR|<percent-encoded-message>`

JSON is returned as data, never evaluated as code. The hook's allowed actions map to the `GROWLER_AEA_VR_API` functions in the mission script.

## Allow-listed actions

The complete action inventory is in [`f10-control-inventory.md`](f10-control-inventory.md). The server accepts only those action/value pairs, and the mission API validates them again. It never accepts Lua text.

## Paged transmitter positions and F10 visibility

`REQ|sequence|MAP|PAGE|n` requests emitter-list page n (1..1000, eight groups per
page). It uses the same authenticated pilot binding and MAP rate limit as the
normal `REQ|sequence|MAP`. The JSON includes `page`; normal HSD snapshots use
page 0. STATUS advertises `transmitterLocations: true` and `f10Available: true`.
The native relay keeps HSD and paged-position caches separate and expires both
on disconnect/slot changes or stale data. An older hook rejecting paged MAP
disables only coordinate paging for that connection, preserving normal HSD.

`SET f10_markers ON/OFF` controls current eligible-emitter marks for the player's
group. STATUS returns `f10Markers`. This does not enable RWR messages or sticky
markers. Marks owned by another player's unit are not removed by this command.

## Filtered coordinates and metadata

`MAP|PAGE_EWR|n`, `PAGE_SAM`, `PAGE_SHORAD`, `PAGE_SEA`, and `PAGE_OTHER` select
an approved category before paging. Plain `PAGE` selects ALL. The hook validates
the enum and numeric page before constructing the authenticated mission call.
STATUS advertises `transmitterFilters: true`; list entries include `category`.
The native relay matches both page and category when returning cached positions.
Position contacts include `heightFt` when the DCS world point has a valid height.
UI exports use a 60 NM range cap without requiring transmission to be enabled.


## EW datalink

A ready STATUS advertises EW datalink through ewDatalink=true and
ewDatalinkVersion=1. A compatible client can send
REQ|<sequence>|DLINK|FLIGHT| or REQ|<sequence>|DLINK|GLOBAL|. The empty
last field is required. The hook derives the pilot from authentication,
serializes the request through the existing mission executor and enforces a
separate one-second rate limit.

Flight scope matches the numeric flight component of [EA-18G]<flight>-<member>
for members 1 through 4. Global scope covers eligible, human-occupied Growlers
on the same coalition. Each response is a complete version 1 snapshot, with
up to four wingmen, 12 unique targets and 16 associations. Each association
uses one-based indices into wingmen and targets. TX state and manual selections
are independent. omittedTracks and omittedSelections count data excluded by
limits or unavailable positions. The payload is capped at 3800 JSON bytes and
8000 percent-encoded bytes before framing.

The relay keeps this snapshot separate from MAP and checks its mission
generation, slot, unit and coalition against STATUS. It clears data on
disconnect or identity change and expires it after four seconds. The native HSD
polls for the current scope while visible and suppresses snapshots from a
different scope. Older servers can still serve existing panel functions.
