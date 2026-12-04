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

## Radar identity and target pages (adapter 1.7)

STATUS advertises `targetScope="RADAR"`, `jammingModel="RADAR_EMISSION"`,
`jammingModelVersion=1` and `targetPagingVersion=1`. The updated hook adds
`targetPagingTransportVersion=1`. The numeric session protocol remains v1;
consumers require both paging capabilities before requesting pages. A client
with the paging capability but an older hook reports an update requirement.

Target `name` is the exact mission **unit** name throughout TARGETS, MAP,
DLINK, SET target and waypoint snapshots. Starting with adapter 1.8,
`displayName` is the emitter designation (for example Big Bird), without the
editor unit name. Repeated display names are valid; never use them as target
identities. Unknown types use their DCS type display name or raw type as a
fallback. Optional `parentGroup` remains display metadata. This is a label-only
change; protocol v1 and radar emission model v1 remain unchanged.
Legacy group selections are not translated to an arbitrary member. The panel
retains compatibility with legacy servers, whose tooltip explicitly identifies
group targets. Radar deployment requires the updated server and clients.

`TARGETS, action=PAGE, value=<offset>` is a read-only extension. Offset is an
integer from 1 to 180; the hook validates it before constructing mission Lua.
The mission receives `targets(playerName, slotUnit, offset)` and returns
`{version:1, offset, nextOffset, total, omitted, items:[...]}`. `nextOffset=0` ends a scan;
otherwise it strictly advances. Each response stays below 3800 bytes. The
unpaged operation remains a list containing a bounded first page. An individual
record too large for a page is skipped with an omission count, so paging advances.

The worker collects one page per request, paced at least 0.20 seconds apart,
and refreshes a completed list after 2.1 seconds. Requests still share the
single per-player in-flight slot. STATUS and SET processing continue between
pages. Incomplete collections are discarded on unit, slot or mission changes.
The local target cache is capped at 180 records and 32 KB of JSON. Omitted
records are counted in `targetListOmitted` and disclosed by the panel.

STATUS includes a bounded compatibility `targets` list plus `targetTotal` and
`omittedTargets`; updated clients use the complete paged list. Its separate
`selectedTargets` array supplies current authoritative manual picks between
list refreshes. `targetLabels` covers selected/assigned targets rather than
duplicating every discovered radar in every STATUS response.

Jam report prefixes still contain the target name, bearing and range. JAMMED
requires an accepted disable command and an off readback; SUPPRESSING means
readback has not confirmed off. UNAVAILABLE reports a failed emission call;
RESTORE PENDING reports a failed restore. These three states render neutral,
without a confirmed-jam line. REACQ remains the radar's retry window. A dark
radar under this script's emission ownership remains eligible until release.

## Passive HSD tracks (adapter 1.9)

STATUS advertises `esmTrackVersion=1`. The existing unpaged `MAP` request
(page 0) returns `version=2, trackVersion=1`, mission generation, aircraft unit,
slot ID and coalition. The relay rejects snapshots from another slot, mission
or coalition. The session RPC operation set and protocol v1 remain in use.
No additional hook allowlist entry is required.

Each contact retains its existing radar `name`, display name, category and pick
state. Its `track` contains `id`, numeric `quality`, observation `age` in seconds,
`state` (FRESH, STALE or DORMANT), effective `looks` and the latest measured
`bearing={northM,eastM,deg}`. Bearing coordinates are the sensor location at
measurement time. Solved contacts additionally carry estimated `northM/eastM`
and `track.ellipse={majorM,minorM,headingDeg}`. Ellipse dimensions on the wire
are semi-axis radii in metres. Heading is clockwise from grid north. HSD labels
show full diameters in kilometres. Bearing-only contacts omit position and ellipse.
`geometry` reports the fit's useful crossing angle in degrees when solved.

Snapshots remain below 3800 bytes, with at most twelve contacts and explicit
`total/omitted` counts. Manual picks precede other tracks. Sensor sampling uses
the mission timer independently of requests or panel visibility. Unknown HSD
schemas produce a client update message. The client also accepts legacy MAP
schema 1 from older missions.

Filtered coordinate pages (page 1 and later), F10 markers, TARGETS, existing
DLINK target records and waypoint snapshots retain their existing behaviour.
The HSD uses its own estimated contact positions for datalink association lines
and hides truth-only remote target symbols.

Adapter 1.10 adds optional track fields `source` (LOCAL/FUSED), `contributors`
(fresh receiver count) and boolean `tdoa` (accepted synthetic timing input in
the current cooperative fit). These fields extend track schema 1. Server-side
FLIGHT observation sharing uses current pilot, slot, coalition and receiver
epochs. Original measurement times/positions are retained and duplicate sensor
timestamps are rejected. Raw observations and timing measurements stay inside
the mission sandbox. No RPC operation or allowlist change is needed. The HSD
DL layer switch controls display visibility. ESM FLIGHT participation remains
active with the panel hidden. Q5 remains informational for this delivery.
