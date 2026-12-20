# Architecture and ownership

Start with a click on an OPERATE channel. The panel displays an inspected candidate. The mission decides whether the assignment exists. Follow the confirmed state back to the same pilot before changing a display.

[![Pilot input paths through the local relay and DCS session](images/architecture.png)](images/architecture.png)

| Responsibility | Entry point |
| --- | --- |
| Native GUI and input | `dcs/Growler_NativePanel.lua` owns widgets, local focus and panel feedback. |
| Local bridge | `overlay/native_panel.py` handles local frames on 127.0.0.1 UDP 44324. The optional MFD bridge is separate. |
| Request scheduling | `overlay/worker.py` queues changes and schedules reads. `overlay/session_transport.py` correlates the exchange through the client DCS hook. |
| Player identity | `dcs/Growler_AEA_Hook.lua` verifies session, occupied slot, command context and request limits. |
| Authoritative state | `dcs/Growler_AEA_Script.lua` owns receivers, radar identities, pods, effect timing and the adapter API. |

## Where to start debugging

If inspection changes the assignment, trace the local selection handlers and look for an unexpected **pod_target**. If the assignment is confirmed but the effect is missing, inspect eligibility, pod state and emission readback in the mission. If two clients disagree, first compare receiver identity, mission generation and snapshot age.

Read the [session contract](protocol.md) before adding a command. Keep unrelated legacy overlay and research code outside the native control path.
