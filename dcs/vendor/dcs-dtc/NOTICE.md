# Bundled DCS-DTC Hornet waypoint helpers

Source: [the-paid-actor/dcs-dtc](https://github.com/the-paid-actor/dcs-dtc).
Copyright the upstream contributors. The original display parser credits
**[FSF]Ian**. Upstream license: **GNU GPL version 3**, reproduced in LICENSE.

Retrieved 1 November 2026. The selected functions came from these Git blobs:

- `dcs-dtc/DCS/DCSDTC/commonFunctions.lua`: `bb6f43b7f0472e377bf44a260ba092a7989d8b4c`
- `dcs-dtc/DCS/DCSDTC/f18Functions.lua`: `323a28d01b0cc7fd0c81b7db04554ffdf4e584e4`

Included functions: the flat and nested indication parsers and their list,
flattening and trimming helpers; the right-DDI accessor; SUPT, sequence,
PRECISE and coordinate-format checks; and the current waypoint accessor.
The full app, other aircraft, logging utilities and generic Lua execution
listener are not included.

Modifications on 1 November 2026: functions are scoped to a private module,
missing flat indications return an empty table, nested-parser temporaries are
local, and parse errors use this component's logging prefix.

`Growler_JetUpload.lua` and `Growler_JetExport.lua` form the accompanying
GPL-3.0-only waypoint component. Their editable Lua sources, this adapted helper,
license and notices are supplied together in the client package. The local relay
communicates with that component through structured JSON messages.

The upload sequence was checked against upstream
`New/Uploader/Aircrafts/FA18/Systems/Waypoints.cs` and `FA18Uploader.cs`.
This is a Growler integration, not an upstream-supported DCS-DTC release.
There is no warranty; see the included license for its terms.
