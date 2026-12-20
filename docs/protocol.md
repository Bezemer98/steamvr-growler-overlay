# Pilot control protocol

## Native inspection and F10 (adapter 1.23)

Only OPERATE issues native jammer assignments via `pod_target`. HSD and EMITTERS
focus is local. The relay still requests MANUAL for the current aircraft.
`SET f10_debug ON|OFF` changes the pilot's status and heartbeat visibility.
STATUS reports `f10Debug` as a boolean, initially true. Older missions omit this
field and the panel disables the control. This setting is independent of
`f10_markers`, which marks fresh Q2+ receiver estimates with track ID and grade.
The server hook and relay validate both commands under session protocol v1.

## Explicit pod channels (adapter 1.20)

STATUS adds `podAssignmentVersion=1`; the server hook adds
`podAssignmentTransportVersion=1`. Both are required for `SET pod_target`.
Existing `jammingVersion=1`, `jammingTransportVersion=1`, effect-model v2,
ESM schemas and numeric DCS session protocol v1 remain unchanged. Update the
embedded mission, hook, native panel/theme/dialog and relay together.

`pod_target` values are `<P3|P6|P9>:<1|2>:<localTrackId|NONE>`, at most 24 bytes.
The mission rechecks live pod inventory, ATTACK role, channel capacity, current
occupant, receiver-local track identity, radar object/runtime ID, hostile radar
eligibility, current quality/freshness and selected band. A duplicate target on
another ATTACK channel is rejected. NONE clears only the specified channel.
The selected track stays pinned to its channel; unavailable/replaced tracks do
not acquire a different same-name radar. F10 invokes the same validation.

Each pod gains a `channels` array, with at most its current capacity (one/two).
Entries are compact tuples `[trackId,label,state,quality,analysisPercent,estimatedRangeNm]`.
An empty ATTACK channel is `[""]`. Labels are UTF-8 bounded to 24 bytes. An unavailable estimate is `false`.
From adapter 1.21 read-only PROTECT entries use `["","",state]`, with
`READY`, `STANDBY`, `COOLING` or `RECHARGE Ns` (1–10 seconds remaining).
The first field stays empty to prevent target selection. The server counts
recharging channels in `used`. The panel also accepts earlier guard tuples.
JAMMED still requires emission-off readback. Channel state is reported separately for each channel.

TARGETS records add `band` and `jamSupported` from the reviewed simulation
profile library. Existing estimated track quality/age/range drives the bounded
picker. The relay checks that the chosen ID occurs in its current target cache;
the mission performs the authoritative validation again. The target page budget
reserves room for the advancing next-offset counter. STATUS remains <=3800 bytes
with the existing explicit overflow response for pathological mandatory names.
Selections, reports and pins are not mutated by wire-size trimming.

Cards retain the previous target while a command is pending. Popup context
captures mission, slot, receiver epoch, pod type/mode/role/band/capacity. Context
changes close the popup. One selection sends one SET; no timeout retransmission
or optimistic target change is introduced.

## Per-pod jamming (adapter 1.19)

STATUS advertises `jammingVersion=1` and `barrageMinQuality=3`; the matching
server hook adds `jammingTransportVersion=1`. Both capabilities are required
for new pod controls. The numeric DCS session protocol remains v1. Update the
mission, server hook, client relay and native panel together.
The effect model is advertised separately as `jammingModel="TRACK_POD"`,
`jammingModelVersion=2`; the earlier radar-model description below is historical.

`jammingPods` contains at most three current pods. Each record has `id`, `type`,
`band`, `mode`, `role`, `power`, `heat`, `capacity`, `used`, `state` and `analysis`.
IDs identify current pod stations, not client-created channels. Supported types
are ALQ99_LOW, ALQ99_HIGH and ALQ249_MID. Band IDs are VHF_UHF, L_S, C, X and KU;
these are simulation bins, not a claim about exact hardware frequency coverage.
Adapter 1.22 keeps the legacy analysis percentage fields at zero for compatibility. STATUS retains the existing 3800-byte mission
budget; optional ESM choices/history and compatibility target rows can be trimmed.
`jamReportsOmitted` counts optional jam text removed to retain authoritative
selections and pod state. Raw ESM type-name metadata and advisory detail may also
be compacted before choices. Extreme names can produce `esm.detailOmitted=true`;
the panel discloses this and disables ESM edits while active jobs remain reported.
If the mandatory snapshot alone exceeds the budget, the mission returns a
bounded explicit unavailable message directing the pilot to F10, rather than
letting the transport time out. These reductions do not mutate runtime state.

| SET action | Value |
| --- | --- |
| `pod_mode` | `<podId>:BARRAGE` or `<podId>:DECEPTION` |
| `pod_role` | `<podId>:ATTACK` or `<podId>:PROTECT`; PROTECT requires DECEPTION |
| `pod_band` | `<podId>:<supported band>` |
| `pod_power` | `<podId>:LOW`, NORM or HIGH; barrage only |
| `pod_type` | `<podId>:ALQ99_LOW` or ALQ99_HIGH; manual ALQ-99 fallback only |

The relay checks the current pod snapshot, capability pair, band compatibility
and mode restrictions. The mission revalidates the actual pod and ESM track,
so changing the client snapshot cannot grant channels or bypass quality.
Authentication, pilot/current-slot binding, command context, replay protection,
one outstanding mission request and no automatic SET retry remain unchanged.
Target selection still uses exact radar unit identities; estimated ESM tracks
provide action quality. SEND TO JET keeps its independent current contract.

## Private loopback frames v1

The native client advertises `local_frames=1` in its authenticated loopback
requests. Replies <=7000 bytes remain single JSON datagrams. Larger snapshots
are split into frames containing v, session, response id, ew_token,
kind=local_frame, part, total and body. Bodies contain at most 3000 ASCII bytes;
JSON quoting plus headers remains below 7000 bytes per datagram. The original
snapshot limit stays 60000 bytes / 20 frames. The relay paces four packets per
peer per 15 ms poll. During transmission the relay processes new inputs but
skips redundant snapshots until the current reply is complete.
Queues are bounded to 32 peers and expire after one second.

The native receiver authenticates every frame, enforces current session and
response-sequence bounds, and reassembles only one snapshot with a one-second
lifetime. Missing/conflicting frames never partially apply state; newer replies
supersede incomplete older replies. The complete JSON is validated by the normal
reply handler. No SET dispatch/retry or multiplayer protocol policy changes.
Large replies to an older native hook receive a bounded update-required notice.
Install the matching hook, Growler_LocalFrames.lua and relay together.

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
and refreshes a completed list after 0.2625 seconds. The relay schedules STATUS
0.1 seconds after completion. Hook minima are 0.09375 seconds for STATUS and
0.25 seconds for unpaged TARGETS. Native loopback polling runs every 0.03125 seconds. Requests still share the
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

Filtered coordinate pages (page 1 and later), TARGETS, existing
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

## ESM settings (adapter 1.16)

STATUS advertises `esmSettingsVersion=4`; the server hook adds
`esmSettingsTransportVersion=4`. Native controls and relay submissions require
both. Session protocol v1 and track schema 1 are unchanged.

`esm` includes task, plan, goal, sharing, sector/heading, watchlist labels and
representative track IDs, collection capacity/rate/active count, workload,
selected detail and available partners. `focus` adds estimated coordinates and
ellipse heading. `focusSlots` has two local opaque track IDs or NONE.
`tdoaSlots` has exactly two entries with ID, label, kind (EMPTY/OWN/PARTNER),
request ID, status and optional `sharedBy` requester callsign. `tdoaUsed` counts own and partner jobs against the same
limit of two. Automatic AoA sharing does not imply timing participation.

`options` returns at most four current track choices, with ID, bounded label,
quality, radar-type family representative and watch state. `choicesPage` and
`choicesTotal` describe up to eight pages, keeping STATUS below 3800 bytes.

| SET action | Values |
| --- | --- |
| `esm_task` | WIDE, BALANCED, FOCUS |
| `esm_plan` | ALL, EWR, SAM, SHORAD, SEA, OTHER, CUSTOM |
| `esm_focus` | Local track ID, NEXT, PREVIOUS, CLEAR |
| `esm_focus1`, `esm_focus2` | Local track ID, CURRENT, NONE |
| `esm_tdoa1`, `esm_tdoa2` | Local track ID, CURRENT, NONE |
| `esm_page` | 1–8 |
| `esm_goal` | Q3, Q4 |
| `esm_watch_set` | Up to eight distinct radar-type representative track IDs separated by commas; empty clears. Atomic update also selects CUSTOM. |
| `esm_watch` | ADD, REMOVE, CLEAR (F10 shortcuts) |
| `esm_share` | OFF, FLIGHT |
| `esm_fix` | REQUEST selected detail track in a free TDOA slot, CANCEL all local TDOA jobs |
| `esm_accept`, `esm_decline` | Current request ID (F10 shortcuts); acceptance still enforces the two-slot limit |
| `esm_sector` | ALL, FORWARD, SELECTED |
| `esm_heading` | LEFT, RIGHT, TRACK |
| `esm_memory` | AUTO, HOLD, DROP |
| `esm_reset` | Empty |
| `esm_events` | 0 returns normal choices; 1–8 return that event-history page instead of choices |
| `esm_alerts` | OFF, FOCUSED, ALL |
| `esm_sound` | OFF, ON; optional client chime |
| `esm_auto_release` | OFF, ON; default for new requests only |
| `esm_tdoa_finish` | Current owned request ID followed by :HOLD or :RELEASE; HOLD requires completion |
| `esm_tdoa_auto` | Current owned request ID followed by :ON or :OFF |

Capability v4 adds `alerts`, `sound`, `autoRelease`, `missionTime`, `eventEpoch`,
`eventLast`, `eventPage` and `eventTotal`. A bounded 32-event history is kept
mission-side per receiver identity. Pages contain at most four `events` tuples:
`[sequence, missionSeconds, kind, localTrackId, label, objectiveQuality,
ellipseMajorRadiusM, ellipseMinorRadiusM]`. Missing quality/radii are zero;
labels are at most 24 UTF-8 bytes. `notification` is the latest eligible FIX_READY
tuple. The first client snapshot is a baseline; only new sequences at most eight
mission seconds old can chime or produce a panel notice. Unit-specific DCS text
is emitted at generation time, independently of polling. `eventsOmitted` and
`optionsOmitted` report additional trimming when the STATUS budget requires it.

TDOA slots additionally carry captured `goal`, `autoRelease`, `expiresIn`,
`liveQuality`, optional `completed` mission time and `holding`. Six continuous
seconds meeting the goal are required. Completion uses the requester's track;
borrowers cannot complete/close another pilot's request or change its policy.
Release immediately removes matching PARTNER jobs, retaining independent OWN
requests. `completedFix` is the latest immutable estimated snapshot, with track
ID, label, request ID, goal, time, estimated grid/lat/lon and ellipse radii.
It is not the live track and is not an input to jamming or SEND TO JET.

Selected `focus.guidance` exposes measured separation/crossing and a limiting
status, with optional steering heading. MAP contacts carry only the compact
`guidance.status` and optional `headingDeg`. Recommendations are generated from
observations and estimated positions, with four-second status and six-second
heading persistence. No enemy truth positions are added to the protocol.

The mission validates local track IDs, duplicate selections, freshness, request
identity/lifetime, actor identity and partner capacity. Requests expire after
300 mission seconds. Accepted partner jobs consume one slot. Full receivers
never evict an existing job to accept a request. Timing still requires qualified
geometry, current observations and correlation with the same DCS emitter.
SET context/replay/single-flight/no-retry rules remain in force. Dropdown and
watchlist edits cannot submit arbitrary Lua or change jammer picks.

MAP track schema 1 additionally carries optional `tdoaRole` (OWN/PARTNER)
and `sharedBy` metadata for reserved slots. Existing `tdoa` still means fresh
accepted timing in the fit, not merely a reservation. Labels are derived on the
server, stripped of control characters and bounded to 24 UTF-8 bytes without
cutting a character. They never serve as command identities. Version 4 is
required for current ESM controls on both producer and transport;
session protocol v1 and numeric track schema 1 remain unchanged.

## EMITTERS track correlation (adapter 1.17)

TARGETS records additionally include `track` from the same receiver summary as
ESM/HSD: ID, quality, age, bearing, estimated grid position, ellipse, optional
latitude/longitude and estimated range. Existing target paging remains version 1.
STATUS advertises `waypointEstimateVersion=1`. Waypoint SET replies now use only
fresh (age <=15s), located Q2+ ESM estimates matching the live emitter identity.
They add `coordinateSource=ESM_ESTIMATE`, `trackId`, `trackQuality` and
`observationAge`. Elevation is terrain sampled at the estimated coordinate,
never the emitter's true altitude. Estimated range must also be <=100 NM.
Unresolved/stale/replaced tracks and missing terrain conversion reject safely.
Original eligibility, authenticated aircraft binding and transfer limits remain.

Adapter 1.18 optionally adds `esm.testReceiver` only in the explicitly opted-in
solo mission and only to its authenticated owner-slot response: enabled, busy,
live, used, pending, bounded lastAction and optional lastResult. These describe
requested/applied test state, not geolocation success. Capability 4 and protocol
v1 remain unchanged. The non-player AI still cannot authenticate commands.

## Optional dual DDI test r22

Right RDR ATTK hosts HSD and supplies the visibility flag independently of the left HSI host and its ESM, JAM, MON, DATA and EMIT pages. Both displays use a single cockpit connection and share selection and request state.

The installer places an independent random high port and 64-character hex token in both installed Lua files. Keep those files and their backups private. The native panel accepts at most four loopback datagrams per 100 ms, reading up to 120 bytes each. Space-separated requests contain the token, 13-digit millisecond ID, ticket, field, numeric contact ID, pod index or channel index (zero on polls) and a final 0/1 cockpit HSD visibility flag. The ID must be within one second. Field 0 polls every 400 ms or on SYNC. During a pending command the poll uses its ticket field to identify the original 13-digit request. Otherwise the cockpit sends zero there. This is only a result lookup. The panel retains one result for up to six seconds after completion, scoped to the current port, unit and command context. A matching poll can return the result with a fresh snapshot and current ticket. A changed binding or lost live state clears the saved result. A poll cannot dispatch the original write again. Fields 1–5 select WIDE, BALANCED, FOCUS, Q3 and Q4. Field 6 inspects a live contact through the existing panel hsd.emitter selection. This is a local UI action.

Fields 7–10 assign focus 1/2 and TDOA 1/2. Fields 11–13 cycle threat plan, sector and sharing. Fields 14–17 clear the four slots in the same order. Fields 18 and 19 control native list filtering and range. Field 20 toggles the inspected track family in the custom watchlist. The hook resolves the opaque contact ID against the inspected live track, never a row number. It checks slot conflicts and native choices before dispatch.

Fields 21–30 inspect a plotted contact, zoom in/out, fit, expand, change orientation, declutter, cycle datalink, toggle the guide and inspect peers. These are local display actions. The HSD polls every 200 ms. The hook includes cockpit HSD visibility in native map and datalink demand for up to 1.25 seconds after the last active poll. An inactive poll releases that demand immediately. The native window remains independent.

Fields 31–34 cycle role, mode, band and power. Field 35 starts aircraft TX only when off. Fields 36–37 assign the inspected track to channel 1 or 2 and 38–39 clear the respective channel. The request supplies a pod index from 1 to 3. The ticket also covers the ordered pod configuration, channel IDs, TX and ESM epoch. The hook resolves station and track locally, uses native eligibility checks and waits for a new matching status before confirming.

Fields 40–47 request the inspected emitter for WPT 51–58, using its current opaque contact ID. Field 48 requests cancellation during a transfer. After local confirmation the hook checks the fresh ticket, pilot context, selection, estimate eligibility and export availability, then uses the existing jet_send path. While busy only cancellation is permitted. The cockpit never supplies coordinates or a raw mission name. Uploads are never retried. The relay and mission revalidate the single target and range.

Field 49 explicitly requests TX OFF. Field 50 inspects the track on an assigned attack channel. Its index is twice the zero-based pod position plus the one-based channel number (1–6). The hook checks the current assignment against the ticket and resolves the track ID against the live target list before updating inspection. Recall sends no mission command. PB19 returns to ESM only after a successful recall.

An ampersand after the filtered contact rows introduces the inspected label, track ID, quality, band, available TDOA partner count and barrage minimum quality, separated by commas. Inspection can follow an HSD or MON selection outside the list filters. Waypoint export still requires a visible, eligible target.

An exclamation mark introduces up to three semicolon-separated pod records or a dash. Each record contains twelve comma-separated fields for station, type, role, mode, band, power, heat, two channel summaries, state or lockout and two channel quality values. A channel summary gives the assigned ID, EMPTY or AUTO followed by its reported state, or N/A for a missing channel. MON uses the reported quality requirement to offer a rebuild and treats REACQ as a normal cycle. Result codes 11–13 indicate band mismatch, stale track or inadequate quality.

The pod block is followed by a tilde and a bounded waypoint availability or transfer status string. While HSD is open, that string has a # suffix containing WAIT or a pipe-separated header, detail, markers, labels and strokes. The existing tactical plugin projects positions before transmission. The cockpit accepts up to 12 plotted contacts, 10 map labels and 170 segments, rendered with at most 220 short moving strokes plus static rings. Contact IDs are local to the plot. A click is checked against the current map and session. Friendly Growler callsigns occupy up to four of the ten labels with an F/ prefix, including at MIN declutter. They do not receive emitter IDs. The bridge trims whole lower-priority strokes to fit a dense list. The map clears on unavailable data, a stale link or a header and marker set that still exceeds the packet budget.

Replies carry token, matching ID, mode code, goal, ticket, result, a comma-separated settings block and a contact list. The block contains two focus IDs, two TDOA IDs, plan, sector, sharing, category, range and watch count. NONE means empty and a dash indicates unavailable data. The list starts with the selected ID or zero and a pipe. Up to 100 pipe-separated rows carry a contact ID, sanitized label and track summary separated by colons. The cockpit reads up to 8192 bytes. The panel assigns IDs by contact name and discards mappings on contact loss or identity changes. Mode 1 means waiting. WIDE, BALANCED and FOCUS use 2, 4 and 6 plus one for TX on. Cockpit code 0 means unavailable. Goal is 0 for unknown or 4/5 for Q3/Q4. See [diagnostics](MFD-TEST.md#diagnostics) for result codes. Data expires after 1.5 seconds.

Writes require a fresh nonzero ticket bound to the cockpit port, unit, command context and settings. The hook consumes it before calling the existing panel command path. The hook uses the existing ESM commands for settings and assignments. If the track is outside the current choices it can close the Events feed and request each other choice page once, up to eight pages total. Each step waits for fresh state and rechecks the inspected track, settings and context. A later matching state confirms the change. The hook waits up to five seconds and the cockpit up to six per step. No automatic SET retries. The relay and mission protocol are unchanged.
