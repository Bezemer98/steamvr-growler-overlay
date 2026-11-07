# Architecture

## Pilot PC

The client supervisor starts a windowless relay while the configured DCS
process is running. DCS renders the native GUI
panel and routes its mouse events to the buttons. The hook exchanges authenticated
loopback UDP messages with the relay on 44324. The relay verifies TLS and
correlates the matching attempt with a DCS RPC exchange. It sends named,
validated actions and displays authoritative
server state. No OS input capture or device disabling is used in this path.
See [native panel setup](NATIVE-DCS-PANEL.md).

The previous Qt/OpenVR overlay remains an explicit `--legacy-steamvr` option.
That external cursor-capture approach does not meet the native-DCS-mouse requirement.

## Dedicated server

A startup task supervises the public TLS bridge. The bridge forwards to the
server hook's loopback listener at TCP 44322.

A DCS server hook receives authenticated client actions, identifies the connected DCS pilot, and forwards a bounded action to the current mission. The mission script exposes a narrow API to change the same per-aircraft state already controlled by the F10 menu and to return a read-only status snapshot. The existing jammer model remains responsible for all jamming behavior.

The hook must reject unknown actions, stale/replayed requests, invalid state values, and pilots whose token is not bound to their current DCS identity. It must never accept Lua source code or an arbitrary unit name from a client. Keep the command listener limited to the interface needed by this project.

## Gameplay compatibility

- Existing F10 controls remain available and affect the same per-aircraft state as the VR panel.
- No probability, range, targeting, heat, missile, or emitter logic is to be changed to implement the UI.
- The control interface is per pilot and follows the pilot's currently occupied Growler unit.
- Server responses bind EW controls to the authenticated pilot. The read-only DLINK response shares live friendly Growler positions, TX state and manual EW selections within the requested flight or coalition scope.

## Network configuration

Connection host, port, TLS or VPN choice, and pilot credentials belong in local configuration, never in the repository. Do not expose a plaintext control listener to the public Internet. The first install should be tested on a private network or VPN before enabling external access.

## First integration steps

1. Add a small mission-side command/status API to the supplied Lua file, preserving the existing F10 handlers and logic.
2. Implement the DCS server hook and a versioned, allow-listed request/response protocol.
3. Build the SteamVR overlay client with large controls and explicit connection/slot status.
4. Install to the dedicated-server `Scripts\Hooks` folder only after preserving and reviewing its current SRS, DCS Server Bot, LotATC, and Tacview hooks.
5. Validate first with a private DCS mission and two pilot identities, then test the live server.
