# Multiplayer acceptance

Use two separate pilot clients and a dedicated server. Record the revision installed on each machine, the server adapter actually loaded, mission copy and network path. Use the same test steps after a client or server update.

[![Two independent pilot contexts and one authority](images/isolation.png)](images/isolation.png)

| Test | Procedure and expected result |
| --- | --- |
| Binding | Enter 1-1 and 1-2. Both show READY with their own aircraft. |
| Isolation | Change one pilot's channel. Only that pilot's assignment changes. |
| Scope | Switch one client to another numbered flight. FLIGHT separates them. GLOBAL can show both friendly peers. |
| Cooperation | Rejoin the same flight. Enable FLIGHT sharing. Request TD1, check Shared by on the partner and verify release on both. |
| Slot loss | Leave a slot. The old context loses control. Rejoin and compare the new state before acting. |
| Mission restart | Reload the test mission. Check the version and new session before sending commands. |
| Network | Record LAN separately. Repeat with the external client off the LAN and VPN before claiming external connectivity. |

## Evidence

Capture the time, expected result, observed result and remaining uncertainty. Preserve only redacted log excerpts. Separate desktop observations from headset checks for scale, hit targets, HOTAS priority and frame pacing. Keep the affected user's session available for diagnosis after a timeout. Avoid repeating a command whose outcome is unknown.
