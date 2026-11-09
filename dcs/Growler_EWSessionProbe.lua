-- Opt-in diagnostic. Install this hook temporarily on both DCS machines.
local ok, rpc = pcall(require, 'RPC')
local tag = 'GrowlerEWProbe'
local request, reply = 'GrowlerEWProbeRequestV1', 'GrowlerEWProbeReplyV1'
if not ok or type(rpc.method) ~= 'table' or type(rpc.sendEvent) ~= 'function'
  or type(net.get_server_id) ~= 'function' or type(net.send_rpc_request) ~= 'function'
  or rpc.method[request] ~= nil or rpc.method[reply] ~= nil then
  log.write(tag, log.ERROR, 'RPC unavailable or probe names already registered')
  return
end

local function note(message) log.write(tag, log.INFO, message) end
local function now()
  return DCS.getRealTime()
end

-- Printable UTF-8, escaped JSON, and both raw and escaping-heavy 4096-byte cases.
local pattern = [=[{"name":"café","escaped":"a\"b\\c","symbols":"{}|[]"}]=]
local large = pattern .. string.rep('a', 4096 - #pattern)
local escaped = pattern .. string.rep('\\', 4096 - #pattern)
local samples = {pattern, large, escaped, pattern, large, escaped}
local function validId(id)
  return type(id) == 'string' and #id <= 64 and id:match('^p%d+%.%d+$')
end
local function send(dest, method, id, payload)
  local bytes = #net.lua2json({n=2, id, payload})
  local sent, err = pcall(rpc.sendEvent, dest, method, id, payload)
  note(string.format('%s id=%s peer=%s payload=%d envelope=%d call=%s',
    method, id, tostring(dest), #payload, bytes, tostring(sent)))
  if not sent then log.write(tag, log.ERROR, tostring(err)) end
end

local serverTimes = {}
local generation, index, pending, last, host, nextAt = 0, 0, nil, nil, nil, 0
local active = false
local function reset(event)
  generation, index, pending, last, host, nextAt = generation + 1, 0, nil, nil, nil, now() + 3
  note(event .. ' generation=' .. generation)
end
local function endpoint()
  local value = type(net.get_server_host) == 'function' and net.get_server_host()
  return type(value) == 'string' and value ~= '' and value or nil
end

rpc.method[request] = function(sender, id, payload)
  if not DCS.isServer() or type(sender) ~= 'number' or sender == net.get_server_id()
    or not validId(id) or (payload ~= pattern and payload ~= large and payload ~= escaped)
    or not net.get_player_info(sender) then return end
  local time = now()
  if serverTimes[sender] and time - serverTimes[sender] < 0.75 then return end
  serverTimes[sender] = time
  send(sender, reply, id, payload)
end

rpc.method[reply] = function(sender, id, payload)
  if DCS.isServer() or not active or sender ~= net.get_server_id() or not host
    or host ~= endpoint() or not validId(id) or type(payload) ~= 'string' or #payload > 4096 then return end
  if not pending or pending.id ~= id then
    note((last == id and 'Duplicate' or 'Late/unmatched') .. ' reply id=' .. id)
    return
  end
  note(string.format('Reply id=%s payload=%d match=%s rtt_ms=%.0f',
    id, #payload, tostring(payload == pending.payload), (now() - pending.sentAt) * 1000))
  last, pending = id, nil
end

local hook = {}
function hook.onNetConnect() active = true; reset('Connected') end
function hook.onNetDisconnect() active = false; reset('Disconnected') end
function hook.onMissionLoadBegin() reset('Mission loading') end
function hook.onSimulationStart() active = true; reset('Simulation start') end
function hook.onSimulationStop() active = false; serverTimes = {}; reset('Simulation stop') end
function hook.onSimulationPause() note('Paused') end
function hook.onSimulationResume() note('Resumed') end
function hook.onPlayerDisconnect(id) serverTimes[id] = nil end
function hook.onPlayerConnect(id) serverTimes[id] = nil end
function hook.onSimulationFrame()
  if DCS.isServer() or not active then return end
  local current = endpoint()
  if current ~= host then reset('Host changed'); host = current end
  local time = now()
  if not host or time < nextAt then return end
  if pending then
    note('Timeout id=' .. pending.id .. ' payload=' .. #pending.payload)
    pending = nil
    -- One unanswered first request is sufficient on an unsupported host.
    if index == 1 then index = #samples end
  end
  if index >= #samples then return end
  local dest = net.get_server_id()
  if type(dest) ~= 'number' then return end
  index = index + 1
  local id = string.format('p%d.%d', generation, index)
  local payload = samples[index]
  pending = {id=id, payload=payload, sentAt=time}
  nextAt = time + 5
  send(dest, request, id, payload)
end

DCS.setUserCallbacks(hook)
note('Read-only session probe loaded')
