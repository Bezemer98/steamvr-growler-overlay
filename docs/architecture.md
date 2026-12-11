# Architecture

## Pilot PC

The client supervisor starts a windowless relay while the configured DCS
process runs. The native DCS hook exchanges authenticated loopback UDP with
that relay on 44324 and sends EW requests over DCS RPC. DCS renders the
panel and routes mouse events. The relay handles local state and cockpit
waypoint transfer.

## Dedicated server

The dedicated DCS hook uses the DCS-provided sender identity and live
occupancy. It dispatches bounded actions to the mission API through
`a_do_script` and correlates the resulting `userEvent` reply. DCS RPC
replies go to the requesting pilot. The existing jammer model remains
responsible for gameplay.
The radar jamming branch applies offensive effects to individual radar units
through `Unit:enableEmission`; selecting a radar does not change its group's
ROE, alarm state, movement or non-radar weapons. See [radar jamming](RADAR-JAMMING.md).

Adapter 1.9 adds a passive per-aircraft local AoA tracker inside the integrated
mission file. A two-second mission timer generates noisy bearings for emitting
radars with LOS, independently of TX and UI requests. A bounded stationary fit
produces estimated positions and covariance ellipses for the HSD. Sensor noise
uses a private RNG. Current radar identities and type labels associate contacts.
The tracker has no input to the effect backend. Adapter 1.10 shares original
observations between current same-coalition flight members and refines eligible
two-receiver fits with synthetic TDOA. Source, geometry, usable observation
duration and covariance govern quality. See [HSD tracks](TACTICAL-MAP.md#passive-local-tracks).
Adapter 1.13 provides per-receiver ESM settings and a separate native ESM tab.
Collection modes enforce fixed track capacities and analysis rates, while raw
detection remains on the two-second sensor service. Cooperative requests and
accepted participation share two TDOA slots per aircraft and are bound to live receiver/emitter identities. The
server remains authoritative. See [ESM controls](ESM-SETTINGS.md).
Adapter 1.16 adds receiver-scoped bounded event history and stable objectives,
owned-request completion/release, immutable estimated fix snapshots and measured
cooperative steering. Alert generation continues with the panel hidden. The
native relay optionally plays a local asynchronous chime; reconnect/context
changes establish a new notification baseline. These features have no input to
jamming, heat, missile logic or cockpit transfer eligibility.

## Gameplay compatibility

Adapter 1.20 exposes compact authoritative channel tuples and a bounded
receiver-local `pod_target` action for the native card layout. Explicit selections
pin one pod/channel to the radar object/runtime ID and ESM track ID; the existing
global selection paths continue to feed unreserved channels. Each channel's
state is reported directly. Scoring, analysis requirements, power sharing,
thermal rates and defensive eligibility are unchanged by this layout revision.

On `new-jamming`, adapter 1.19 replaces the legacy global attack/defence model
with per-pod barrage and analysed deception. The existing server ESM tracker
provides authoritative quality and freshness. A bounded allocator maps the
pilot's radar selections onto compatible pod channels, with per-pod thermal
state and explicit ATTACK/PROTECT roles. Effect application remains unit-scoped
emission control. See [new jamming](NEW-JAMMING.md) for simulation assumptions
and pending live acceptance; the compatibility notes below describe the earlier
radar-control delivery.

- Existing F10 controls remain available and affect the same per-aircraft state as the VR panel.
- UI changes alone do not change gameplay. The radar jamming revision changes offensive target identity and effect application; it retains the existing numeric scoring, heat, loadout and defensive missile model.
- The control interface is per pilot and follows the pilot's currently occupied Growler unit.
- Server responses bind EW controls to the authenticated pilot. The read-only DLINK response shares live friendly Growler positions, TX state and manual EW selections within the requested flight or coalition scope.

## Network configuration

EW follows the DCS game connection. The client relay stays on loopback.
See [deployment](DCS-SESSION.md) and [protocol](protocol.md).
