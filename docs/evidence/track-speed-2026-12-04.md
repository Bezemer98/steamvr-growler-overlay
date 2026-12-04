# Modern ESM timing calibration · 4 December 2026

## Requested timing ranges

The user supplied these HTS reference ranges and required angle and TDOA to
continue influencing track building. They assume continuous emission, normal
signal quality and useful manoeuvring. These are user-supplied calibration
targets. The provisional faster profile was replaced before publication.

| State | Single receiver | Two cooperating receivers |
| --- | --- | --- |
| Q0 | 1–3 s | 1–2 s |
| Q1 | 4–10 s | 3–6 s |
| Q2 | 15–30 s | 5–12 s |
| Q3 | 60–150 s | 15–35 s |
| Q4 | 3–6 min | 45–120 s |
| Q5 | Normally unavailable | 90–240 s |

Cooperative reference geometry is 15–60 NM receiver separation and 30–120-degree
crossing angles. The user requested finishing source work today and continuing
installation/live validation tomorrow.

## Implementation

Adapter **1.10** is on `Tracks`. Sampling uses the existing two-second mission
timer. Usable looks need two seconds and 250 m of receiver movement. A fix
needs a 250 m baseline and a 0.5-degree crossing angle. Stationary repetitions
add classification dwell without creating independent range information.

Synthetic noise improves from 0.20 to 0.03 degrees as analysis accumulates,
with a twelve-second integration timescale. Observations retain their matching
0.25-to-0.04-degree measurement sigma. Receiver/path bias is 0.005 degrees each.
Covariance includes a 0.010-degree angular floor, 25 m position floor and
twelve-effective-look cap. These are gameplay calibration values.

Local reference milestones use 6/20/90/240 seconds of usable observations for
Q1–Q4. Cooperative milestones use 4/8/24/75/150 seconds for Q1–Q5. The sensor
service supplies first detection within two seconds. Accuracy and geometry
can delay these milestones. Q2/Q3/Q4 require semi-major radii of at most
10 km/3 km/500 m. Q5 needs below 100 m, twelve looks and evidence no older than
six seconds. Single-receiver Q5 additionally needs fifteen minutes of usable
observations and at least 60-degree geometry. Silence and contributor loss
reduce quality. Normal single-receiver flight remains below Q5.

FLIGHT participation is server-authoritative and independent of HSD layers.
Current same-coalition occupied Growlers share original noisy bearings and
sensor states. The current radar identity mapping supplies association. Each
track uses one qualified peer per tick. Both receivers must currently observe
the same emitter and satisfy the separation/crossing bounds. This avoids
counting correlated pairs from several receivers as independent bonuses.

Synthetic TDOA uses horizontal range differences with 50 m sigma and 10 m of
persistent pair bias. DCS supplies no measured waveform arrival times here.
Truth generates the noisy timing measurement. The fit receives only range
difference, error, timestamp and receiver positions. Physical difference bounds
and innovation gating apply. At most eight timing samples over thirty seconds
are retained. The position filter combines angular and range-difference
Jacobians. Reports are deduplicated by sensor epoch and original time. The
HSD hover reports LOCAL/FUSED, fresh receiver count and accepted TDOA use.

The 24-look history preserves old/new endpoints and thins crowded interior
looks. Quality supplies HSD information only. Jamming calculations and waypoint
eligibility retain their existing authoritative backend.

## Validation

- The Git-selected regression suite ran **341 tests**, with **340 passing** and
  one SDL2 virtual-controller dependency skip. This excludes the pre-existing
  untracked radar-probe tests. The 26 focused ESM tests pass. `git diff --check`
  passes. The provenance registry is capped at four receivers per track.
- Timing tests exercise single-receiver 30 NM and current mission-route flights
  through six seeds each. Q1–Q4 must fall inside the supplied ranges under the
  stated conditions. A radial approach never obtains a position estimate.
- Cooperative tests check all milestones with 40 km separation, poor angles,
  insufficient separation, other flights, duplicate observations, contributor
  loss, expired timing samples and bounded histories. TDOA must reduce
  covariance relative to fitting the same AoA observations alone.
- A circular single-receiver test proves Q5 requires prolonged excellent
  geometry. Ordinary single-receiver timing tests remain below Q5.
- Coverage tests use 80 first-Q3 single-receiver cases, 160 mature single-receiver
  cases and 160 cooperative cases with sensor and clock biases. Each requires
  at least 94% containment for the simulated 95% construction. These checks
  cover selected simulation regimes.
- [Eleven generated Qt previews](../../screenshots/track-speed/README.md) show
  actual estimator outputs for local and cooperative Q0–Q5 progression and an
  expanded uncertainty view. They use synthetic inputs and contain no live DCS
  terrain or headset capture. All eleven were visually inspected.

## Handoff

The running server remains on adapter **1.9**. Installation and live desktop,
multiplayer and VR tests of 1.10 are pending for the next coordinated window.
Update the embedded test mission with the repository server installer, reload
it and verify the 1.10 adapter/API startup log. Update pilot checkouts and run
the client installer for source/contributor/TDOA hover fields.

Use VR PC and 4G PC in same-flight named slots, with the actual LAN/external
connection recorded, 15–60 NM separation and useful crossing angles. The
current generated mission has one CJS EA-18G slot and one stock Su-25T test
slot, both retaining Growler receiver names. Record aircraft types, revision,
emitter, initial range, altitude, speed, geometry and each quality milestone.
