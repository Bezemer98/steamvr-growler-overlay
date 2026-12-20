# Revision notes and evidence

**Edition r24** covers the code at [eb9cbcf](https://github.com/Bezemer98/steamvr-growler-overlay/commit/eb9cbcfaaa20a6fece0ea1b5720a791f808a8d0e). The gameplay baseline is v2.0, the integrated mission adapter is 1.24 and session protocol is v1. The experimental display revision and r18 input hook have independent version numbers.

| Revision | User-visible change |
| --- | --- |
| r22 | EW moved to left HSI. ESM, JAM and MON share the inspected track and right HSD. |
| r23 | PB7 offers EW when ACL occupies PB1. |
| r24 | Hold PB7 when UPDT is present. Paired range and contact buttons, friendly Growler labels and status colours. |

## Mission archives as checked in

| Marianas mission | Embedded adapter |
| --- | --- |
| Growler Pair TDOA | 1.24 |
| Growler Solo TDOA Test | 1.18 |
| Growler HSD Test | 1.3 |

Update a working copy for the current host and check the [loaded version](server.md). Do not assume every training archive includes the latest adapter.

## What has been verified?

- **Implemented in source** — native panel, session transport, cooperative collection, individual radar assignments and waypoint transfer checks.
- **Experimental** — CJS cockpit integration. Generated instrument previews illustrate the UI with synthetic state. They cannot establish real DCS input routing or VR legibility.
- **Pending** — live r24 desktop, multiplayer, physical HOTAS, waypoint entry and headset validation. Earlier [session evidence](https://github.com/Bezemer98/steamvr-growler-overlay/blob/main/docs/evidence/dcs-session-2026-11-09.md) concerns a different test scope.
- **Outside this build** — an all-friendly Link 16 layer on HSD. Use native SA for MSI.

Older design discussions, implementation plans and field reports remain in the repository's **docs/** directory for historical context.
