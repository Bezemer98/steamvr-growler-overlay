# Architecture

## Pilot PC

Each pilot runs a Windows companion app while SteamVR and DCS are running. The app presents an oversized EW panel through SteamVR's OpenVR overlay interface, which is independent of the headset vendor when SteamVR is the active runtime. It sends only named, validated control actions and displays state returned by the server.

## Dedicated server

A DCS server hook receives authenticated client actions, identifies the connected DCS pilot, and forwards a bounded action to the current mission. The mission script exposes a narrow API to change the same per-aircraft state already controlled by the F10 menu and to return a read-only status snapshot. The existing jammer model remains responsible for all jamming behavior.

The hook must reject unknown actions, stale/replayed requests, invalid state values, and pilots whose token is not bound to their current DCS identity. It must never accept Lua source code or an arbitrary unit name from a client. Keep the command listener limited to the interface needed by this project.

## Gameplay compatibility

- Existing F10 controls remain available and affect the same per-aircraft state as the VR panel.
- No probability, range, targeting, heat, missile, or emitter logic is to be changed to implement the UI.
- The control interface is per pilot and follows the pilot's currently occupied Growler unit.
- Server responses expose only that pilot's own EW panel state unless a later requirement explicitly adds shared display data.

## Network configuration

Connection host, port, TLS or VPN choice, and pilot credentials belong in local configuration, never in the repository. Do not expose a plaintext control listener to the public Internet. The first install should be tested on a private network or VPN before enabling external access.

## First integration steps

1. Add a small mission-side command/status API to the supplied Lua file, preserving the existing F10 handlers and logic.
2. Implement the DCS server hook and a versioned, allow-listed request/response protocol.
3. Build the SteamVR overlay client with large controls and explicit connection/slot status.
4. Install to the dedicated-server `Scripts\Hooks` folder only after preserving and reviewing its current SRS, DCS Server Bot, LotATC, and Tacview hooks.
5. Validate first with a private DCS mission and two pilot identities, then test the live server.
