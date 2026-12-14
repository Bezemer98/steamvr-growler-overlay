# Mission script versions

Use `dcs/Growler_AEA_Script.lua` in the mission's DO SCRIPT FILE action. Keep
this filename stable so existing mission references and updater recognition
continue to work. The appended integration has its own version stamp:

```lua
local VR_MISSION_VERSION = "1.24"
```

The original supplied gameplay script remains the unchanged **v2.0** baseline.
The mission adapter version and the numeric **protocol v1** describe separate
things; neither replaces the gameplay version.

## Confirm the version actually running

- The native panel header reserves the space beside HEAT for three-digit heat
  values. The adapter version remains available in live STATUS data and logs.
- The server `dcs.log` contains
  `[GrowlerAEA] Mission adapter v1.24 loaded (gameplay baseline v2.0; protocol v1)`.
- `update-dcs-server.bat` reports the source version it prepares and installs.
  That confirms the copied file, not that an already running or embedded
  mission has loaded it. Update/reload the `.miz` and check the server log.

Re-select the updated Lua in Mission Editor and save the mission, or use the
updater's `-Mission "C:\path\mission.miz"` option. Replacing only a loose Lua
file does not replace a copy embedded in a `.miz`.

## Release history

| Adapter version | Date | Changes |
| --- | --- | --- |
| **1.24** | 14 December 2026 | Preserve earned Q4 on aligned inbound and outbound legs during own suppression and brief bearing discrepancies. Keep observation age and measured fix requirements unchanged. |
| **1.23** | 14 December 2026 | Use fresh Q2+ ESM estimates on F10, stabilize aligned track quality, add pilot status-message visibility and trigger a power-1000 DCS explosion on successful PROTECT removal. Pair with the inspection-only HSD and EMITTERS, merged CONFIGURE page and faster relay and hook. |
| **1.22** | 14 December 2026 | Retain earned land-track quality during aligned inbound and outbound flight. Remove the ATTACK deception analysis timer while keeping Q4. Halve EW panel, status and completed target-list polling intervals. |
| **1.21** | 14 December 2026 | Retain paused dwell up to 180 seconds. Allow automatic PROTECT rolls without an analysed emitter and report independent 10-second channel countdowns. Pair with the faster hook, relay and native panel. |
| **1.20** | 11 December 2026 | Report authoritative per-pod channel tracks/effects and support explicit channel target selection through the native cards and F10. Bind selections to receiver track and radar runtime identities; clear/replace one channel without changing the others. Add assignment capability v1 and target band/support metadata; preserve gameplay calibration and automatic PROTECT channels. |
| **1.19** | 7 December 2026 | New-jamming development: per-pod band, mode, role and power; Q3 barrage and analysed Q4 deception; bounded allocation and thermal state; guarded 10 NM missile response. Require jamming/transport capability v1 for pod controls. Uses inferred simulation profiles and unit emission control; live DCS and headset acceptance pending. See [new jamming](NEW-JAMMING.md). |
| **1.18** | 6 December 2026 | Send simulated-partner ENABLED/DISABLED, BUSY/FREE, actual slot usage, pending/applied state and F10 action results to ESM. Refresh embedded test helpers through the server updater while preserving mission-specific configuration. |
| **1.17** | 6 December 2026 | Correlate EMITTERS with ESM/HSD track IDs, quality, uncertainty and estimated coordinates. SEND TO JET exports only fresh ESM estimates, with terrain elevation at that estimate; reject unresolved, stale or replaced tracks. |
| **1.16** | 6 December 2026 | Add bounded observation-event history, stable fix-ready notices and optional client chimes; capture per-request objectives with HOLD, manual/automatic release and completed-fix snapshots; extend the guide with measured partner geometry and stable steering. Require ESM settings/transport capability v4. Leave track quality thresholds, jamming and cockpit transfer unchanged. |
| **1.15** | 6 December 2026 | Identify accepted TDOA slots by requester callsign, expose active/waiting TDOA and slot usage on HSD, and align ESM threat priorities with jammer emitter categories. Add optional sharing metadata to track schema 1 and require ESM settings/transport capability v3. |
| **1.14** | 6 December 2026 | Add an explicitly opted-in, mission-only AI ESM receiver for the separate one-client TDOA test mission. Keep AI transmission off and authenticated player binding unchanged. Add simulated partner capacity/availability controls and a reproducible mission builder. |
| **1.13** | 6 December 2026 | Reshape ESM into SETUP / STATUS with dropdowns and a native uncertainty plot. Enforce WIDE 10 at 0.75x, BALANCED 5 at 1x and FOCUS 2 at 2x. TDOA requires manual target selection with two shared slots per receiver; partners auto-accept when space is available. Add paged choices and settings/transport capability v2. |
| **1.12** | 6 December 2026 | Add a separate ESM settings tab and matching F10 controls. Allocate bounded analysis effort by collection task, threat-type watchlist and sector; add independent focus/objective, FLIGHT cooperation settings and expiring request/acceptance, plus held/dropped tracks. Preserve default normal-scene timing, geometry gates and jammer behaviour. Advertise ESM settings and hook transport capability v1. |
| **1.11** | 5 December 2026 | Bring normal single-receiver Q4 into the requested 120–180 second range with a 150-second reference dwell and modest mature bearing-precision tuning. Add a client-only toggleable HSD lateral-baseline guide for the focused fresh track. |
| **1.10** | 4 December 2026 | Calibrate local and cooperative tracks to the user's modern ESM/HTS timing ranges. Add FLIGHT AoA sharing and bounded synthetic TDOA, with geometry, accuracy, freshness and usable-observation gates. Preserve long baselines, show source/contributors and retain informational Q5 without changing effects or handoff eligibility. |
| **1.9** | 4 December 2026 | Add server-scheduled passive local AoA tracks and HSD estimated positions, uncertainty ellipses, bearing-only contacts, quality and aging. HSD MAP summaries use schema 2 with track schema 1. Tracking has no effect on jammer calculations or action eligibility. |
| **1.8** | 4 December 2026 | Display radar emitter names such as Big Bird, Clam Shell and Flap Lid in place of editor unit names. Share emitter labels across HSD, EMITTERS, F10, datalink and waypoint snapshots, preserving exact unit identities and all gameplay calculations. |
| **1.7** | 4 December 2026 | Select individual radar units, including multiple radars in one battery. Apply offensive emission control and independent jam/reacquisition cycles per radar; preserve ground/naval group AI and let DCS handle guidance. Add radar identity/parent labels and bounded target pages across the session, panel, F10, datalink and waypoint snapshots. |
| **1.6** | 7 November 2026 | Advertise the occupied-slot API required by automatic pilot matching. |
| **1.3** | 3 November 2026 | Add authenticated, read-only EW datalink snapshots and slot/mission identity in STATUS. |
| **1.2** | 1 November 2026 | LOW heat caps at 60%, medium at 85%; HIGH retains overheat shutdown without forced LOW. Detect supported CJS installed pods on joining and refresh live station values, enforce detected pods across F10 and panel controls, retain manual fallback. Remove the client version badge limit waypoint transfers to one, and default HSD to MAP VIEW. |
| **1.1** | 1 November 2026 | First explicit adapter version. Normalize DCS `Unit:getID()` numeric strings before waypoint serialization; reject invalid IDs at their source. Expose the running version in STATUS, waypoint replies, API metadata and server log. Client normalization also supports older unversioned missions. |
| Unversioned | Before 1.1 | Previous integration builds, including contact discovery, native panel API and waypoint snapshots. |

## Maintenance rule

For every subsequent change to the appended mission adapter, bump
`VR_MISSION_VERSION`, add a release-history row, and update the
version assertions in tests. Keep the supplied reference file unchanged. Only change
the numeric protocol version when the wire contract itself changes.

The supplied v2.0 reference remains unchanged; the integrated mission script
intentionally changes heat and loadout handling in v1.2.
Adapter v1.7 also changes offensive gameplay to **radar emission model v1**
(`jammingModel=RADAR_EMISSION`, `jammingModelVersion=1` in STATUS).
The numeric DCS session protocol remains v1. Update the server hook and mission,
and the client relay/panel together for radar target paging. See
[radar jamming](RADAR-JAMMING.md) for behaviour, previews and live acceptance.

## CJS pod detection

On joining a named Growler slot, CJS v2.4 EA-18G draw arguments 1703/1709
identify wing pods (0.50 = ALQ-99, 0.95 = ALQ-249), and 1706 identifies the
centerline ALQ-99 (0.85). These values come from CJS's
`Entry/FA-18EFG_HARDPOINTS_V2.lua`. The mission loop refreshes them to follow
rearming and jettisoning. If live arguments are unavailable, the script counts
CJS CLSIDs in that unit's saved mission payload instead.

Supported combinations are 1/2/3 ALQ-99, 2 ALQ-249, or 2 ALQ-249 plus 1 ALQ-99.
Detected combinations lock manual loadout changes in the panel and F10 menu,
including reset defaults. If detection fails, manual selection remains available;
CONFIGURE explains the source or fallback. Mission-payload fallback reflects the
saved payload only and cannot follow subsequent rearming.
