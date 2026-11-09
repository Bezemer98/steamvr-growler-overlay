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

## Gameplay compatibility

- Existing F10 controls remain available and affect the same per-aircraft state as the VR panel.
- No probability, range, targeting, heat, missile, or emitter logic is to be changed to implement the UI.
- The control interface is per pilot and follows the pilot's currently occupied Growler unit.
- Server responses bind EW controls to the authenticated pilot. The read-only DLINK response shares live friendly Growler positions, TX state and manual EW selections within the requested flight or coalition scope.

## Network configuration

EW follows the DCS game connection. The client relay stays on loopback.
See [deployment](DCS-SESSION.md) and [protocol](protocol.md).
