# Native DCS mouse handoff validation — 30 October 2026

The installed DCS 2.9.31.29434 server was started with a temporary read-only
input probe. Its actual GameGUI hook environment successfully required `Input`
and exposed `getDevices`, `getDeviceTypeName`, `getMouseDeviceTypeName`, and
`setDeviceDisabled`. Enumeration returned `Keyboard` and `Mouse` with their
matching native types. `Input.Data` was not loaded in this Lua state, so the
client helper also reads the same saved disabled-device file as the controls UI.

The client mouse helper was then installed temporarily in the test server's
profile. A Python loopback client requested capture for two seconds and then
stopped heartbeats for one second, without installing/activating the Windows
mouse hook. The helper acknowledged `CAPTURED`. Relevant real DCS log entries:

```text
2026-10-30 14:15:12.922 INFO GrowlerMouseGate: Client mouse gate loaded on loopback UDP 44323; 750ms release watchdog
2026-10-30 14:15:41.271 INFO GrowlerMouseGate: DCS mouse handoff captured; mouse devices=1
2026-10-30 14:15:43.954 INFO GrowlerMouseGate: DCS mouse handoff released
```

The test server was stopped and the temporary probe, client helper, key and local
test config removed. The production server hook and mission were not changed.

Final regression suite: **71 tests passed**, covering native acknowledgements,
bad/missing tokens and installation, stale/incorrect replies, lease expiration,
pause/stop/release, pre-disabled devices, separate Lua states, Windows input
consumption, emergency release, held buttons, placement and existing server logic.

The real Qt/OpenGL smoke check passed: persistent GPU texture pixel readback,
inactive Windows hook installation/removal, widget clicking/scrolling, board
movement/scaling/persistence. Installing NumPy removed the OpenGL NumPy-handler
warning from this test runtime.

This verifies API availability and the native handshake/release path in DCS,
plus isolated UI/GPU behavior. It does **not** verify the VR PC's cockpit input,
headset compositor, DCS client-specific behavior, or actual physical mouse
exclusivity in the headset. Run the acceptance steps in
[VR mouse controls](../VR-MOUSE-CONTROLS.md) on that PC after installing its hook.
