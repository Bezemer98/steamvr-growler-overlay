# Per-pod barrage and deception

Development branch: `new-jamming`. This implements the requested jamming pass
on the existing native EW panel and ESM tracker. The current brief is
`Jamming update.txt`; the owner resolved its Q2/Q3 conflict on 7 December 2026:
**barrage requires Q3**. ATTACK deception requires Q4. The older
`NEW-JAMMING-IMPLEMENTATION-PLAN.md` and progress ledger are historical context,
not the current implementation checklist.

## Pod controls

OPERATE shows one card per carried pod, with two or three columns as needed.
Each card contains its mode, role, supported band, barrage power, heat and actual
channel assignments. Click an ATTACK target channel to open its temporary
target picker, then choose a compatible fresh ESM track or CLEAR CHANNEL. The
list closes after sending one command; the card changes only when the server
confirms the new assignment. There is no permanent emitter list beneath the cards.

Each explicit selection binds that pod/channel to the current receiver track
and radar runtime identity. Replacing/clearing a channel releases only its old
effect; other channels retain their assignments. Duplicate ATTACK assignments
within an aircraft are rejected. Capacity loss, replacement pods and receiver
changes cannot silently move an explicit assignment to another channel.
Two barrage targets on one pod still share its power. Unsupported bands are disabled.

HSD and EMITTERS inspect contacts locally. F10 global manual picks fill unreserved
channels through the existing allocator. Removing a pick or clearing all picks
also clears matching explicit bindings. F10's refreshed manual-target menu adds
per-pod channel submenus with up to eight current compatible choices and CLEAR.
Read-only PROTECT channels show readiness or their individual recharge countdown.
Switch to DECEPTION before selecting PROTECT on the role control.

| Simulated pod | Bands | Barrage / deception channels |
| --- | --- | --- |
| ALQ-99 LOW | VHF/UHF, L/S | 2 / 1 |
| ALQ-99 HIGH | C, X, Ku/High | 2 / 1 |
| ALQ-249 MID | L/S, C, X | 2 / 2 |

These are deliberately coarse public-data-informed gameplay profiles. They do
not model classified bandwidth or real jammer performance. See
[profile coverage and references](JAMMING-PROFILES.md). Unknown radar types and
unresolved composite functions must not inherit unrestricted jamming effects.

Barrage uses track quality, range, geometry, power, pod type and target
resistance. Q4 reaches its maximum quality factor; Q5 further improves deception.
ATTACK deception can start on the first eligible gameplay tick. There is no
additional pod analysis timer. LOW/NORMAL/HIGH have no effect on deception.

The receiver retains earned land-emitter track quality within 30 degrees of
either end of the horizontal flight vector. An active hold continues to 40
degrees to avoid cycling at the boundary. Each fresh local bearing must agree
with the prior position within measurement uncertainty. A straight-in approach
alone cannot create a fix. Turning away from alignment, inconsistent bearings,
a rebuilt track or a new identity ends the hold. Ship tracks use normal ageing.

A small bearing discrepancy of up to one degree can no longer replace Q4
with Q3 on a single sample. The receiver bridges up to two samples within
six seconds of the accepted fix. While this aircraft suppresses the same
emitter, the receiver checks alignment against its saved estimate every two
seconds and retains Q4 through the next sampling interval. Observation age
continues to increase and stale tracks remain ineligible for new assignments. Accumulated dwell and the previous fix can be
reused on a consistent return within 180 seconds. Silence earns no progress.
ESM fix completion and cockpit transfer still require the measured solution.
See the [deception channel preview](../screenshots/pod-channel-cards/11-long-labels-and-lost.png).

With XMIT on, PROTECT checks incoming hostile active or semi-active radar-guided
DCS missiles every 0.5 seconds. The missile must be closing on its reported
target, either the Growler or a member of its flight, within 10 NM of that
aircraft and inside the configured protection sector. No emitter fix or
launcher attribution is required. Unknown targets and guidance do not qualify.

The first free channel on a non-cooling PROTECT pod makes one simulated roll
per Growler per missile. The gameplay chance is 65% for ALQ-99 and 95% for
ALQ-249. After a successful removal command, the mission triggers one DCS
explosion at the last sampled missile position with power 1000. This can
damage nearby units, including the protected aircraft. Failed rolls and
rejected removal commands produce no blast.
Every attempt occupies only that channel for 10 seconds. Failed rolls and
missiles encountered with all active channels busy get no retry on that aircraft.
[Two-pod preview](../screenshots/pod-channel-cards/01-two-pods.png) and
[three-pod preview](../screenshots/pod-channel-cards/02-three-pods.png).

Barrage retains LOW 60%, NORMAL 85%, HIGH 100% thermal thresholds. Deception
uses fixed heating independent of the stored power choice. Overheated pods
have a 120-second cooling interval; available pods can continue operating.
Live no-pod telemetry removes capacity. Manual fallback is for unavailable
telemetry, rather than a way to restore jettisoned pods.

## DCS limits and calibration

Successful attack attempts call `Unit:enableEmission(false)` for a supported
radar unit. JAMMED requires emission-off readback; accepted commands alone are
not proof that DCS stopped guidance. DCS still decides the battery's behaviour.
This simulates disruption; it cannot change native receiver noise, implement
physical range/velocity gate pull-off, or jam communications/data links.
PROTECT relies on DCS shot events, reported coalition, guidance and target.
Missing simulator data can prevent a response.
See the DCS community API references for [shot events](https://wiki.hoggitworld.com/view/DCS_event_shot),
[weapon targets](https://wiki.hoggitworld.com/view/DCS_func_getTarget) and
[guidance types](https://wiki.hoggitworld.com/view/DCS_Class_Weapon).

The ALQ-249 deception design target is strong suppression of supported SA-10
radars between 60 and 18 NM under valid band, aspect, LOS and Q4 track
conditions. It is a gameplay calibration target. A whole site can contain
multiple radar units/bands and needs enough compatible channels. Actual DCS
acquisition, launches and guidance must be measured independently of emission
readback. Unknown and modded emitter types require explicit profile review.

The existing emission backend retains one owner per radar. Shared selections
cannot release another pilot's hold; overlapping holds do not stack. A future
multi-owner lease model is separate work. Use exclusive emission ownership
with mission/IADS scripts until coexistence is validated.

## Validation and deployment

Source work uses Lua 5.1 fixtures and the normal Python suite. Current generated
[two/three-pod card previews](../screenshots/pod-channel-cards/README.md) include
channel popovers, stale/lost data, missing capabilities and minimum sizes.
See [card validation](evidence/pod-channel-cards-2026-12-11.md).
The earlier generated
[EW panel previews](../screenshots/new-jamming/README.md) are Qt layout evidence,
not live DCS screenshots or headset tests. See the
[preview record](evidence/new-jamming-preview-2026-12-07.md).

This task does not install files, edit missions, restart DCS or distribute a test
build. Before testing, commit/push the intended branch, then check local changes
on every PC and pull with `git pull --ff-only`. Record the same revision on each
machine. With a coordinated closed-DCS test window, run the existing server and
client installers against an explicit test mission/profile. Verify mission
adapter 1.24 and matching hook capabilities in the running mission's logs/STATUS.
Use the installer's previous mission/hook backups for rollback and reload to
verify the restored version.

Live acceptance remains pending:

- Server PC: older/modern radar comparisons; SA-10 60/40/25/18 NM; LOS and
  directional gates; silent/stale tracks; independent radar readback versus
  actual acquisition, launches and guidance; rearm, jettison and overheat cleanup.
- VR PC and 4G PC together: separate and shared targets, disconnect/reconnect,
  slot/coalition/mission changes, stale replies and F10/native consistency.
  Record LAN or actual external access accurately.
- VR PC headset: readability, pod control hit-testing, resize behaviour and
  performance, with captures where available.
- Defensive trial: radar-guided with and without a radar fix versus IR/unknown/friendly missiles,
  10 NM boundary, flight-member targeting and simultaneous channel saturation.
