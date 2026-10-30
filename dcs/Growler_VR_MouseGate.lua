-- CLIENT PC ONLY. Temporarily gate DCS mouse devices while the VR panel owns
-- the mouse. No mission API, remote networking, aircraft commands or saved input
-- changes. A short lease restores devices if the overlay goes away.
local socketOk, socket = pcall(require, "socket")
local inputOk, Input = pcall(require, "Input")
if not socketOk or not inputOk then return end
local keyFile = io.open(lfs.writedir() .. [[Scripts\Growler_VR_MouseGate.key]], "r")
if not keyFile then return end
local token = keyFile:read("*a"):gsub("%s", "")
keyFile:close()
if #token ~= 64 or not token:match("^%x+$") then return end
local udp = socket.udp()
if not udp then return end
if not udp:setsockname("127.0.0.1", 44323) then udp:close(); return end
udp:settimeout(0)
local disabled = {}
local deadline = 0
local running, paused = false, false
local hook = {}

local function userDisabled()
  local data = package.loaded["Input.Data"]
  if data and type(data.getDeviceDisabled) == "function" then
    return setmetatable({}, {__index=function(_, name) return data.getDeviceDisabled(name) end})
  end
  -- GameGUI hooks can access native Input, but have a separate Lua state from
  -- the controls UI. Read the same user settings as Input/Data.lua in that case.
  local path = lfs.writedir() .. [[Config\Input\disabled.lua]]
  local chunk = loadfile(path)
  if not chunk then
    local file = io.open(path, "r")
    if file then file:close(); return nil end -- Existing invalid config: fail closed.
    return {}
  end
  local ok, result = pcall(chunk)
  if not ok or type(result) ~= "table" or type(result.devices) ~= "table" then return nil end
  return result.devices
end

local function restore()
  local wasCaptured = deadline > 0
  local ok, configured = pcall(userDisabled)
  for name in pairs(disabled) do
    local stillDisabledByUser = false
    if ok and configured then
      local readOk, value = pcall(function() return configured[name] end)
      stillDisabledByUser = readOk and value == true
    end
    if stillDisabledByUser or pcall(Input.setDeviceDisabled, name, false) then
      disabled[name] = nil
    end
  end
  deadline = 0
  if wasCaptured then
    log.write("GrowlerMouseGate", log.INFO, next(disabled) and "DCS mouse restoration pending" or "DCS mouse handoff released")
  end
end

local function capture(now)
  if not running or paused then return "PAUSED" end
  if type(Input.setDeviceDisabled) ~= "function" then return "NOT_READY" end
  local ok, result = pcall(function()
    local configured = userDisabled()
    if not configured then return 0 end
    local count = 0
    for _, name in ipairs(Input.getDevices()) do
      if Input.getDeviceTypeName(name) == Input.getMouseDeviceTypeName() then
        count = count + 1
        if not disabled[name] and not configured[name] then
          -- Record ownership before the call so a partial failure is restorable.
          disabled[name] = true
          Input.setDeviceDisabled(name, true)
        end
      end
    end
    return count
  end)
  if not ok or result == 0 then restore(); return "NOT_READY" end
  if deadline == 0 then log.write("GrowlerMouseGate", log.INFO, "DCS mouse handoff captured; mouse devices=" .. result) end
  deadline = now + 0.75
  return "CAPTURED"
end

function hook.onSimulationStart() running = true; paused = false; restore() end
function hook.onSimulationStop() running = false; restore() end
function hook.onSimulationPause() paused = true; restore() end
function hook.onSimulationResume() paused = false end
function hook.onMissionLoadBegin() running = false; restore() end

function hook.onSimulationFrame()
  local now = socket.gettime()
  if deadline > 0 and now >= deadline then restore() end
  -- Retry failed restoration even after its lease has expired.
  if deadline == 0 and next(disabled) then restore() end
  for _ = 1, 32 do
    local line, address, port = udp:receivefrom()
    if not line then break end
    if address == "127.0.0.1" and #line <= 160 then
      local supplied, sequence, action = line:match("^GROWLER_MOUSE|1|(%x+)|(%d+)|(%u+)$")
      if supplied == token and sequence and #sequence <= 16 then
        local status
        if action == "CAPTURE" then status = capture(now)
        elseif action == "RELEASE" then restore(); status = "RELEASED" end
        if status then udp:sendto("GROWLER_MOUSE|1|" .. sequence .. "|" .. status, address, port) end
      end
    end
  end
end

DCS.setUserCallbacks(hook)
log.write("GrowlerMouseGate", log.INFO, "Client mouse gate loaded on loopback UDP 44323; 750ms release watchdog")
