# Mission script versions

Use `dcs/Growler_AEA_Script.lua` in the mission's DO SCRIPT FILE action. Keep
this filename stable so existing mission references and updater recognition
continue to work. The appended integration has its own version stamp:

```lua
local VR_MISSION_VERSION = "1.1"
```

The original supplied gameplay script remains the unchanged **v2.0** baseline.
The mission adapter version and the numeric **protocol v1** describe separate
things; neither replaces the gameplay version.

## Confirm the version actually running

- The native panel header shows **v1.1** beside HEAT, based on live STATUS data
  from the mission. Hover the badge for its meaning. **v?** means the running
  mission adapter is unversioned; it does not mean the local checkout is old.
- The server `dcs.log` contains
  `[GrowlerAEA] Mission adapter v1.1 loaded (gameplay baseline v2.0; protocol v1)`.
- `update-dcs-server.bat` reports the source version it prepares and installs.
  That confirms the copied file, not that an already running or embedded
  mission has loaded it. Update/reload the `.miz` and check the live badge/log.

Re-select the updated Lua in Mission Editor and save the mission, or use the
updater's `-Mission "C:\path\mission.miz"` option. Replacing only a loose Lua
file does not replace a copy embedded in a `.miz`.

## Release history

| Adapter version | Date | Changes |
| --- | --- | --- |
| **1.1** | 1 November 2026 | First explicit adapter version. Normalize DCS `Unit:getID()` numeric strings before waypoint serialization; reject invalid IDs at their source. Expose the running version in STATUS, waypoint replies, API metadata and server log. Client normalization also supports older unversioned missions. |
| Unversioned | Before 1.1 | Previous integration builds, including contact discovery, native panel API and waypoint snapshots. |

## Maintenance rule

For every subsequent change to the appended mission adapter, bump
`VR_MISSION_VERSION` (next: **1.2**), add a release-history row, and update the
version assertions in tests. Preserve the original gameplay prefix. Only change
the numeric protocol version when the wire contract itself changes.

The client header must always show the version received from the mission,
never a version inferred from a file on the client PC.
