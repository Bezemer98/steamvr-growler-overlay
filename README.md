# EA-18G Growler EW for DCS World

A multiplayer electronic warfare simulation for DCS World. Inspect individual radar tracks, share observations with your flight and manage simulated pods through a native DCS panel. The optional CJS cockpit integration brings ESM, JAM and MON to the left DDI and HSD to the right.

[**Open the handbook**](handbook/index.md) · [Illustrated PDF](handbook/downloads/growler-manual.pdf) · [Kneeboard cards](handbook/downloads.md) · [Revision notes](handbook/revisions.md)

![ESM, JAM and MON workflow](handbook/images/sortie.png)

## Start here

| Role | First steps |
| --- | --- |
| Pilot | Close DCS and run `autoinstall.bat`. Join a configured slot, press **Ctrl+Shift+J** and check **READY**. [Installation](handbook/install.md) · [First flight](handbook/flight.md) |
| Mission designer | Name client units like `[EA-18G]1-1` and embed the integrated script once. [Mission Editor](handbook/mission.md) |
| Server admin | Close DCS Server. Confirm the mission and profile, then run `autoinstall-server.bat`. [Server guide](handbook/server.md) · [Multiplayer checks](handbook/checks.md) |
| Developer | [Architecture](handbook/architecture.md) · [Session API](handbook/protocol.md) · [Development and testing](handbook/development.md) · [Build the site](handbook/publishing.md) |

## Pilot manual

- [DDI and HOTAS](handbook/cockpit.md) · [Cockpit walkthrough](handbook/walkthrough.md) · [HSD and datalink](handbook/map.md)
- [ESM](handbook/collection.md) · [Events and alerts](handbook/events.md) · [Cooperative fixes](handbook/timing.md)
- [Pods and channels](handbook/attack.md) · [Monitoring](handbook/monitor.md) · [Waypoint transfer](handbook/transfer.md)
- [Training exercises](handbook/training.md) · [Terminology](handbook/glossary.md) · [Troubleshooting](handbook/faults.md)

![Generated preview of the native OPERATE panel with three pods](handbook/images/02-three-pods.png)

The **experimental r24 cockpit** modifies the CJS Player Module and shared DCS input loader. Read the [installation and rollback instructions](docs/MFD-TEST.md) before using it. The images are generated previews. Live r24 DCS and VR checks remain pending. The HSD shows friendly Growler peers. Native SA retains Link 16 and MSI.

## Technical references

The mission runs [Growler_AEA_Script.lua](dcs/Growler_AEA_Script.lua). Preserve the supplied v2.0 gameplay reference. The adapter and transport have independent [versions](docs/MISSION-SCRIPT-VERSIONS.md). The local relay uses loopback and carries EW operations through the existing DCS session.

[Rendering](handbook/rendering.md) · [Protocol history](docs/protocol.md) · [Git workflow](docs/git-workflow.md) · [Test evidence](docs/evidence/) · [Documentation builds](https://github.com/Bezemer98/steamvr-growler-overlay/actions/workflows/handbook.yml)
