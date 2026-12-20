# Build a Growler mission

Work on a copy. For a multiplayer exercise place supported aircraft as available **Client** slots. Use a compatible simulated pod loadout and an active radar for the exercise.

## Unit Name determines the flight

Enter these exact strings in each aircraft's **Unit Name** field. The radio callsign and group name are independent.

| Aircraft | Flight 1 | Flight 2 |
| --- | --- | --- |
| Lead | `[EA-18G]1-1` | `[EA-18G]2-1` |
| Two | `[EA-18G]1-2` | `[EA-18G]2-2` |
| Three | `[EA-18G]1-3` | `[EA-18G]2-3` |
| Four | `[EA-18G]1-4` | `[EA-18G]2-4` |

The mission checks the literal prefix **[EA-18G]**. FLIGHT groups numeric suffixes by flight number and accepts member numbers 1 through 4. Use unique names. GLOBAL still requires eligible friendly player aircraft.

## Embed the script

1. Add one mission-start **DO SCRIPT FILE** action and select `dcs/Growler_AEA_Script.lua`. Keep the filename. If updating an existing trigger, replace its script once.
2. Save the mission copy. The mission embeds the Lua resource. Editing the disk source later does not refresh the saved archive.
3. Install the matching [server hook](server.md). Load the updated mission and check its version message.

[![Mission preparation and loaded-version checks](images/mission.png)](images/mission.png)

**Solo testing.** An ordinary AI wingman cannot supply timing observations. A dedicated test mission can explicitly opt in a simulated receiver. That exercise cannot verify two independent multiplayer clients.
