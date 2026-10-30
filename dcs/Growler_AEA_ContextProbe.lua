-- Temporary owner-installed diagnostic. No pilot commands or credentials used.
local okSocket, socket = pcall(require, "socket")
if not okSocket then return end
local hook = {}
local pendingAt
local MARKER = "GROWLER_ROUNDTRIP_20261029"

local function report(label, zone, code)
  local ok, value, success = pcall(function()
    return net.dostring_in(zone, code)
  end)
  -- These fixed probes return known markers, API types, or a dummy-slot status.
  -- Never log a real pilot credential, player identity, or arbitrary client input.
  log.write("GrowlerContextProbe", log.INFO, string.format(
    "%s zone=%s call=%s success=%s type=%s value=%q",
    label, zone, tostring(ok), tostring(success), type(value),
    tostring(value):sub(1, 600)))
end

local function wrapped(code)
  return "if type(a_do_script)~='function' then return 'NO_EXECUTOR' end; return a_do_script("
    .. string.format("%q", code) .. ")"
end

local function run()
  log.write("GrowlerContextProbe", log.INFO, "Starting fixed mission round-trip probes")
  for _, zone in ipairs({"mission", "scripting"}) do
    report("direct-api-type", zone, "return type(GROWLER_AEA_VR_API)")
    report("executor-type", zone, "return type(a_do_script)")
    local setter = "GROWLER_VR_ROUNDTRIP=" .. string.format("%q", MARKER)
      .. "; env.info('[GrowlerContextProbe] marker set inside mission sandbox'); return GROWLER_VR_ROUNDTRIP"
    report("wrapped-set", zone, wrapped(setter))
    report("wrapped-read", zone, wrapped("return GROWLER_VR_ROUNDTRIP or 'MARKER_MISSING'"))
    report("wrapped-api-type", zone, wrapped("return type(GROWLER_AEA_VR_API)"))
    report("wrapped-status", zone, wrapped(
      "if type(GROWLER_AEA_VR_API)~='table' then return 'API_MISSING' end; "
      .. "return GROWLER_AEA_VR_API.status('__growler_diagnostic_no_pilot__')"))
  end
  log.write("GrowlerContextProbe", log.INFO, "Finished fixed mission round-trip probes")
end

function hook.onSimulationStart()
  pendingAt = socket.gettime() + 12
end

function hook.onSimulationStop()
  pendingAt = nil
end

function hook.onSimulationFrame()
  if pendingAt and socket.gettime() >= pendingAt then
    pendingAt = nil
    local ok, err = pcall(run)
    if not ok then log.write("GrowlerContextProbe", log.ERROR, tostring(err)) end
  end
end

DCS.setUserCallbacks(hook)
log.write("GrowlerContextProbe", log.INFO, "Diagnostic hook loaded; waiting for mission start")
