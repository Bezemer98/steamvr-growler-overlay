# Install and update the server

Use a Windows dedicated server with the intended Saved Games profile and a saved [Growler mission](mission.md). Arrange downtime. Preserve the current mission and integrations before updating.

1. Close DCS Server. Confirm the project revision. For a Git checkout use **git pull --ff-only** on the agreed branch first. The automatic server launcher skips its own pull.
2. Run **autoinstall-server.bat** from the project root. It reads the configured mission list and startup index in **Config/serverSettings.lua**. To avoid updating a different mission, pass both paths explicitly when in doubt.
3. Check the printed profile, mission, adapter version and backup paths. The updater expects exactly one recognised embedded gameplay script. If it reports zero or multiple copies, correct the trigger in Mission Editor.
4. Start the server normally and load the updated mission. Check the selected profile's **Logs/dcs.log** for the message below. Join from a matching client and verify READY.

```powershell
.\autoinstall-server.bat -DcsProfile "D:\Saved Games\DCS.server" -Mission "D:\Training\Pair.miz"
```

These paths are examples. Substitute the actual profile and mission.

```text
[GrowlerAEA] Mission adapter v1.24 loaded (gameplay baseline v2.0; protocol v1)
```

## Rollback

With DCS stopped, restore the original mission from the adjacent timestamped **.bak** and the matching previous integration files from **Scripts/GrowlerBackups** in the selected profile. Compare the backed-up hook and mission source with their previous destinations before restoring. On a first install there may be no previous hook. Preserve unrelated files. Restart and verify the earlier loaded version.

Session transport uses the existing multiplayer session. The pilot relay stays on loopback. Do not expose its local UDP port to other machines.
