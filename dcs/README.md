# DCS-side integration

`Growler_AEA_Script.lua` is the mission script with the VR adapter appended. The original supplied file remains unchanged at the project root.

The current **mission adapter is v1.1**, independently versioned from the v2.0
gameplay baseline and protocol v1. Its live version appears beside HEAT in the
native panel and in the server log. See [version history and update rules](../docs/MISSION-SCRIPT-VERSIONS.md).

`Growler_AEA_Hook.lua` belongs in the dedicated server profile's `Scripts\Hooks` folder. `Growler_AEA_VR_Users.example.lua` is a template; the real `Growler_AEA_VR_Users.lua` contains per-pilot token-to-UCID mappings and is ignored by Git.

The hook listens only on loopback port `44322`. The Python TLS bridge is the only component intended to accept remote pilot connections. Do not create a public firewall rule until the TLS certificate, client configuration, and token mapping are ready.

## DCS security setting

Manual token mappings are optional. By default, `/growler <code>` in DCS chat
pairs the actual sender's DCS session to their overlay. Eligibility continues to
come from the `[EA-18G]` unit-name prefix and existing per-unit initialization.

The hook calls `net.dostring_in("mission", ...)`, then `a_do_script(...)` to
execute inside the actual mission sandbox. Replies use
`trigger.action.userEvent(...)` and the hook's `onGameEvent("user_event", ...)`
callback. They do not depend on `a_do_script` return-value pass-through. DCS
documents this event channel in its [scripting API](https://www.digitalcombatsimulator.com/en/support/faq/1257/).
The mission keeps its normal sandbox: no file/network access or MissionScripting.lua
changes are required. The existing adapted mission script needs no update.

Each reply carries a hook-generated request ID. The hook accepts only a matching
pending request, caps replies at 4096 bytes, and reports failure after 3 seconds.
Commands are dispatched once; a timeout never retries a command automatically.
Late, duplicate, unrelated, and malformed events are ignored. The first success
logs `Mission user-event response channel verified`. A read-only status self-test
runs 12 seconds after mission start and logs
`Mission sandbox/API round trip verified` on success. Its dummy pilot does not
alter a real aircraft.

DCS versions that restrict this API require a scoped `autoexec.cfg` entry under the dedicated server's `Config` folder:

```lua
if not net then net = {} end
net.allow_unsafe_api = { "userhooks" }
net.allow_dostring_in = { "mission" }
```

Merge these permissions with any existing `autoexec.cfg` settings rather than replacing unrelated entries. This grants the trusted server hook access to the mission state. Never add the `scripting` zone to `net.allow_unsafe_api` for this integration.

Keep any additional allowed destinations needed by other tools. This hook no
longer uses the `scripting` destination. Restart DCS to load a replaced hook;
reloading only the mission does not necessarily reload server user hooks.
