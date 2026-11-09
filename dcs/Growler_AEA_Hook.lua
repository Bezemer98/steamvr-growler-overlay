-- Growler EW dispatch for the DCS server user-hook environment.
-- Experimental session RPC or loopback TCP with external TLS termination.
-- The client is never allowed to provide Lua code, a DCS player name, or a unit name.

local HOOK_DIR = lfs.writedir() .. [[Scripts\Hooks\]]
local transportFile = io.open(HOOK_DIR .. "Growler_EW.transport", "r")
local transport = "tls"
if transportFile then
  transport = transportFile:read("*l")
  transportFile:close()
end
if transport ~= "tls" and transport ~= "dcs-session" then
  log.write("GrowlerAEA", log.ERROR, "Invalid Growler EW transport configuration")
  return
end
local sessionMode = transport == "dcs-session"
local socket
if not sessionMode then
  local ok
  ok, socket = pcall(require, "socket")
  if not ok then
    log.write("GrowlerAEA", log.ERROR, "LuaSocket is unavailable; TLS hook not started")
    return
  end
end
local clock = sessionMode and DCS.getRealTime or (socket and socket.gettime)
if type(clock) ~= "function" then
  log.write("GrowlerAEA", log.ERROR, "EW transport clock unavailable")
  return
end
local CONFIG_PATH = HOOK_DIR .. [[Growler_AEA_VR_Users.lua]]
local LOCAL_HOST = "127.0.0.1"
local LOCAL_PORT = 44322
local MAX_CLIENTS = 32
local MAX_LINE_BYTES = 8192
local MAX_BUFFER_BYTES = 16384
local STATUS_INTERVAL = 0.75
local TARGETS_INTERVAL = 2.0
local MAP_INTERVAL = 0.5
local COMMAND_INTERVAL = 0.15
local CLIENT_IDLE_TIMEOUT = 120
local AUTH_TIMEOUT = 10
local MISSION_REPLY_TIMEOUT = 3
local MAX_MISSION_PAYLOAD = 4096
local MISSION_EVENT = "GrowlerAEA.VR.reply.v1"
local pendingMissionRequests = {}
local occupiedSlots = {}
local requestedSlots = {}
local slotRevisions = {}
local missionGeneration = 0
local nextMissionRequest = 0
local missionChannelVerified = false
local missionProbeAt = nil
local MISSION_PROBE_EVENT = "GrowlerAEA.VR.diagnostic.v1"
local diagnosticWatchUntil = 0
local diagnosticEventSamples = 0

local configOk, users = pcall(dofile, CONFIG_PATH)
if not configOk or type(users) ~= "table" then
  -- Manual mappings are optional; pilots can pair through their DCS session.
  users = {}
end

local tokenToUcid = {}
for token, ucid in pairs(users) do
  if type(token) == "string" and #token == 32 and token:match("^%x+$")
    and type(ucid) == "string" and ucid ~= "" then
    tokenToUcid[token:lower()] = ucid
  else
    log.write("GrowlerAEA", log.WARNING, "Ignoring malformed VR pilot credential entry")
  end
end

local pendingPairs = {}
local clients = {}
local sessions = {}
local HELLO, REQUEST, REPLY = "GrowlerEWHelloV1", "GrowlerEWRequestV1", "GrowlerEWReplyV1"
local nextSession = 0
local sessionTokens = {}
local pairedPlayers = {}
local PAIR_TIMEOUT = 120
local AUTO_TIMEOUT = 8
local AUTO_PROBE = "GrowlerMatchProbeV1"
local AUTO_OFFER = "GrowlerMatchOfferV1"
local rpcOk, rpc = pcall(require, "RPC")
local autoAvailable = not sessionMode and rpcOk and type(rpc) == "table" and type(rpc.method) == "table" and type(rpc.sendEvent) == "function"
  and type(net.send_rpc_request) == "function" and type(net.get_server_id) == "function"
  and rpc.method[AUTO_PROBE] == nil
local function isToken(value)
  return type(value) == "string" and #value == 32 and value:match("^%x+$") ~= nil
end

local function percentDecode(s)
  if not s then return "" end
  return (s:gsub("%%(%x%x)", function(hex)
    return string.char(tonumber(hex, 16))
  end))
end

local function percentEncode(s)
  return (tostring(s or ""):gsub("([^A-Za-z0-9%-%._~])", function(c)
    return string.format("%%%02X", string.byte(c))
  end))
end

local function splitFields(line)
  local out = {}
  for field in (line .. "|"):gmatch("(.-)|") do
    out[#out + 1] = field
  end
  return out
end

local function sendLine(client, line)
  local _, err = client:send(line .. "\n")
  return err == nil
end

local function closeClient(client, clients)
  local state = clients[client]
  if state and state.pendingMissionRequest then
    pendingMissionRequests[state.pendingMissionRequest] = nil
  end
  pcall(function() client:close() end)
  clients[client] = nil
end

local function authenticate(state, ucid, token)
  state.ucid, state.token = ucid, token
  state.lastSequence = 0
end

local function playerNameForUcid(ucid, pairedPlayer, strictSlot)
  local ids = pairedPlayer and {pairedPlayer} or (net.get_player_list() or {})
  for _, id in ipairs(ids) do
    local info = net.get_player_info(id)
    if info and info.ucid == ucid and type(info.name) == "string" then
      if strictSlot and tonumber(info.side)==0 then return info.name,nil,nil,id end
      local slot=tonumber(info.slot) or tonumber(net.get_player_info(id,"slot"))
      if not slot and type(net.get_slot)=="function" then
        local ok,_,current=pcall(net.get_slot,id)
        if ok then slot=tonumber(current) end
      end
      local occupied=occupiedSlots[id]
      if not slot and occupied and occupied.ucid==ucid then slot=occupied.slot end
      if slot and slot>0 and type(DCS.getUnitProperty)=="function" and DCS.UNIT_NAME then
        local ok,unitName=pcall(DCS.getUnitProperty,slot,DCS.UNIT_NAME)
        if ok and type(unitName)=="string" and unitName~="" then return info.name,unitName,slot,id end
      end
      return info.name,nil,slot,id
    end
  end
  return nil
end

-- Execute in the DO SCRIPT sandbox. Replies travel through DCS user events,
-- not a_do_script's return value (which is empty on affected DCS versions).
local function queueMissionRequest(client, state, sequence, expression, now, slotStatus, slotUnit, slotId, kind)
  nextMissionRequest = nextMissionRequest + 1
  -- DCS can coerce numeric-looking event strings ("1") into numbers. A prefix
  -- preserves the string type across the native mission-to-hook boundary.
  local requestId = "vr-" .. tostring(nextMissionRequest)
  local request = {
    client = client, state = state, sequence = sequence,
    deadline = now + MISSION_REPLY_TIMEOUT,
    diagnostic = client == nil, slotStatus = slotStatus,
    missionGeneration = missionGeneration, slotRevision = slotRevisions[state.autoPlayer],
    slotUnit = slotUnit, slotId = slotId, kind = kind,
  }
  pendingMissionRequests[requestId] = request
  state.pendingMissionRequest = requestId
  if request.diagnostic then
    diagnosticWatchUntil = now + 6
    diagnosticEventSamples = 0
    log.write("GrowlerAEA", log.INFO, "Diagnostic: dispatching read-only mission startup probe")
  end

  local code = string.format([[
local diagnostic = %s
local function diag(message)
  if diagnostic and env and type(env.info) == "function" then
    env.info("[GrowlerAEA Diagnostic] " .. message)
  end
end
local reply = trigger and trigger.action and trigger.action.userEvent
local api = GROWLER_AEA_VR_API
diag("sandbox entered; trigger=" .. type(trigger)
  .. " action=" .. type(trigger and trigger.action)
  .. " userEvent=" .. type(reply) .. " api=" .. type(api)
  .. " status=" .. type(type(api) == "table" and api.status or nil))
if diagnostic and type(reply) == "function" then
  local sent = pcall(reply, %q, "fixed", true, "probe")
  diag("fixed scalar userEvent call succeeded=" .. tostring(sent))
end
if type(reply) ~= "function" then
  diag("userEvent unavailable; response cannot be emitted")
end
if type(reply) ~= "function" then return "GROWLER_NO_USER_EVENT" end
local ok, payload = pcall(function()
  if type(GROWLER_AEA_VR_API) ~= "table" then error("API unavailable") end
  return %s
end)
if not ok then
  payload = "Mission API unavailable or command failed"
elseif type(payload) ~= "string" or not payload:match("^%%s*[%%[{]") then
  ok, payload = false, "Invalid mission API response"
elseif #payload > %d then
  ok, payload = false, "Mission API response too large"
end
diag("API invocation ok=" .. tostring(ok) .. " payloadType=" .. type(payload)
  .. " payloadBytes=" .. tostring(type(payload) == "string" and #payload or 0))
local emitted = pcall(reply, %q, %q, ok, payload)
diag("correlated userEvent call succeeded=" .. tostring(emitted))
return "GROWLER_DISPATCHED"
]], tostring(request.diagnostic), MISSION_PROBE_EVENT, expression, MAX_MISSION_PAYLOAD, MISSION_EVENT, requestId)
  local wrapped = "if type(a_do_script)~='function' then return 'GROWLER_NO_EXECUTOR' end; "
    .. "return a_do_script(" .. string.format("%q", code) .. ")"
  local callOk, value, success = pcall(function()
    return net.dostring_in("mission", wrapped)
  end)
  if request.diagnostic then
    log.write("GrowlerAEA", log.INFO, string.format(
      "Diagnostic: outer dispatch callOk=%s success=%s returnType=%s returnBytes=%d noExecutor=%s noUserEvent=%s",
      tostring(callOk), tostring(success), type(value), type(value) == "string" and #value or 0,
      tostring(value == "GROWLER_NO_EXECUTOR"), tostring(value == "GROWLER_NO_USER_EVENT")))
  end
  -- An empty return is expected: only the correlated event completes a request.
  if not callOk or success == false or value == "GROWLER_NO_EXECUTOR"
    or value == "GROWLER_NO_USER_EVENT" then
    request.result = { ok = false, payload = "Mission dispatch unavailable" }
    log.write("GrowlerAEA", log.ERROR, "Mission dispatch unavailable; check mission executor and API permissions")
  end
end

local function response(client, sequence, ok, payload)
  if sessionMode then
    local state = sessions[client]
    return state and pcall(rpc.sendEvent, client, REPLY, 1, state.generation, sequence, ok, payload)
  end
  local status = ok and "OK" or "ERROR"
  return sendLine(client, table.concat({ "RES", tostring(sequence), status,
    percentEncode(payload) }, "|"))
end

local actionValues = {
  xmit="ON OFF", targeting="MANUAL", preset="OFFENSIVE BALANCED DEFENSIVE",
  f10_markers="ON OFF", display="COMPACT FULL",
  loadout="1xALQ99 2xALQ99 3xALQ99 2xALQ249 2xALQ249_1xALQ99", power="LOW NORM HIGH",
  band="BOTH S-BAND X-BAND", offensive_bias="AUTO FORWARD LEFT RIGHT AFT",
  defensive_sector="ANY FORWARD LEFT RIGHT AFT", messages="LOW NORM DEBUG",
}
local function validAction(action, value)
  if action == "target" or action == "waypoint" then
    return #value > 0 and #value <= 256 and not value:find("%z")
  end
  if action == "clear_targets" or action == "reset_defaults" then
    return value == ""
  end
  local values = actionValues[action]
  return values and value ~= "" and not value:find("%s")
    and (" " .. values .. " "):find(" " .. value .. " ", 1, true) ~= nil
end

local function dispatchRequest(client, state, fields, now)
  if fields[1] ~= "REQ" or not state.ucid or #fields < 3 then return false end
  local sequence = tonumber(fields[2])
  if not sequence or sequence <= state.lastSequence or sequence % 1 ~= 0 then return false end
  if state.pendingMissionRequest then return false end
  state.lastSequence = sequence
  local kind = fields[3]
  local minInterval = kind == "STATUS" and STATUS_INTERVAL
    or kind == "TARGETS" and TARGETS_INTERVAL
    or (kind == "MAP" or kind == "DLINK") and MAP_INTERVAL
    or COMMAND_INTERVAL
  local lastKey = kind == "STATUS" and "lastStatusAt"
    or kind == "TARGETS" and "lastTargetsAt"
    or kind == "MAP" and "lastMapAt"
    or kind == "DLINK" and "lastDlinkAt"
    or "lastCommandAt"
  if state[lastKey] and now - state[lastKey] < minInterval then
    return response(client, sequence, false, "Rate limited")
  end
  state[lastKey] = now

  local playerName, slotUnit, slotId, playerId = playerNameForUcid(
    state.ucid,state.autoPlayer or pairedPlayers[state.token],state.autoPlayer ~= nil)
  if not playerName then
    return response(client, sequence, false, "Pilot is not connected")
  end
  if state.autoPlayer and not slotUnit then
    if kind == "STATUS" then
      return response(client, sequence, true, '{"ready":false,"message":"Occupy an eligible Growler aircraft"}')
    end
    if kind == "TARGETS" then return response(client, sequence, true, '[]') end
    if kind == "MAP" or kind == "DLINK" then return response(client, sequence, true, '{"available":false}') end
    return response(client, sequence, false, "No server-confirmed aircraft")
  end
  local escapedPlayer = string.format("%q", playerName)
  local slotArg = slotUnit and ("," .. string.format("%q",slotUnit)) or ""
  local context = state.autoPlayer and table.concat({missionGeneration,slotRevisions[playerId] or 0,slotId}, ":")
  if context and sessionMode then context = context .. ":" .. state.generation end
  local expression

  if kind == "STATUS" and #fields == 3 then
    -- Advertise the limit enforced by this hook, even with an older mission adapter.
    local prefix = '{"tacticalIntervalMs":' .. math.floor(MAP_INTERVAL * 1000) .. ','
    if context then prefix = prefix .. '"commandContext":"' .. context .. '",' end
    expression = "(function() local status = GROWLER_AEA_VR_API.status(" .. escapedPlayer
      .. slotArg .. "); return (status:gsub('^{', " .. string.format("%q",prefix) .. ", 1)) end)()"
  elseif kind == "TARGETS" and #fields == 3 then
    expression = "GROWLER_AEA_VR_API.targets(" .. escapedPlayer .. slotArg .. ")"
  elseif kind == "MAP" and (#fields == 3 or #fields == 5) then
    local page=0
    local filter="ALL"
    local rangeNm=100
    if #fields==5 then
      page=tonumber(fields[5])
      local action=fields[4]
      local ranged,limit=action:match("^(PAGE_?%u*)_R(%d+)$")
      if ranged then action=ranged; rangeNm=tonumber(limit) end
      filter=action=="PAGE" and "ALL" or action:match("^PAGE_(%u+)$")
      if not ({ALL=true,EWR=true,SAM=true,SHORAD=true,SEA=true,OTHER=true})[filter] or not ({[20]=true,[40]=true,[60]=true,[80]=true,[100]=true})[rangeNm] or not page or page%1~=0 or page<1 or page>1000 then
        return response(client,sequence,false,"Invalid coordinate page")
      end
    end
    expression = "(type(GROWLER_AEA_VR_API.map) == \"function\" and GROWLER_AEA_VR_API.map(" .. escapedPlayer .. (page>0 and (","..tostring(page)..","..string.format("%q",filter)..","..tostring(rangeNm)) or ",nil,nil,nil") .. slotArg .. ") or "
      .. string.format("%q", '{"available":false,"unsupported":true,"message":"Update server mission adapter for tactical MAP"}') .. ")"
  elseif kind == "DLINK" and #fields == 5 then
    local scope=fields[4]
    if (scope~="FLIGHT" and scope~="GLOBAL") or fields[5]~="" then
      return response(client,sequence,false,"Invalid datalink scope")
    end
    expression = "(type(GROWLER_AEA_VR_API.dlink) == 'function' and GROWLER_AEA_VR_API.dlink("
      .. escapedPlayer .. "," .. string.format("%q",scope) .. slotArg .. ") or "
      .. string.format("%q",'{"available":false,"unsupported":true}') .. ")"
  elseif kind == "SET" and (#fields == 5 or context and #fields == 6) then
    if context and fields[6] ~= context then
      return response(client, sequence, false, "Aircraft context changed")
    end
    local action = fields[4]
    local value = fields[5]
    if #action > 40 or #value > 256 then return false end
    if sessionMode and not validAction(action, value) then
      return response(client, sequence, false, "Invalid command")
    end
    expression = "GROWLER_AEA_VR_API.command(" .. escapedPlayer .. ","
      .. string.format("%q", action) .. "," .. string.format("%q", value) .. slotArg .. ")"
  else
    return response(client, sequence, false, "Unsupported request")
  end

  if context then
    local oldAdapter = kind == "TARGETS" and "[]" or
      '{"ready":false,"available":false,"ok":false,"message":"Update Growler mission adapter for automatic matching"}'
    expression = "(function() if GROWLER_AEA_VR_API.slotIdentityVersion ~= 1 then return "
      .. string.format("%q",oldAdapter) .. " end; return " .. expression .. " end)()"
  end
  queueMissionRequest(client, state, sequence, expression, now, kind=="STATUS" and
    ("playerId="..tostring(playerId).." slot="..tostring(slotId or "unavailable").." unit="..tostring(slotUnit or "unresolved")) or nil,
    slotUnit, slotId, kind)
  return true
end

local function handleRequest(client, state, line, now)
  if #line > MAX_LINE_BYTES then return false end
  local fields = splitFields(line)
  if fields[1] == "AUTO" then
    if state.ucid or state.match or #fields ~= 5 or fields[2] ~= "1"
      or not isToken(fields[3]) or not isToken(fields[4]) or not isToken(fields[5]) then return false end
    if not autoAvailable then
      sendLine(client, "AUTO_UNAVAILABLE|1")
      return false
    end
    state.match = {token=fields[3]:lower(), id=fields[4]:lower(), secret=fields[5]:lower(),
      expires=now + AUTO_TIMEOUT}
    return sendLine(client, "AUTO_PENDING|1")
  end
  if fields[1] == "AUTO_CONFIRM" then
    local match = state.match
    if state.ucid or not match or #fields ~= 3 or fields[2] ~= "1" then return false end
    if not match.player or match.expires < now or fields[3] ~= match.secret then return false end
    local info = net.get_player_info(match.player)
    if not info or info.ucid ~= match.ucid then return false end
    for _, other in pairs(clients) do
      if other.autoPlayer and (other.autoPlayer == match.player or other.token == match.token) then
        return false
      end
    end
    state.match = nil
    state.autoPlayer = match.player
    authenticate(state, info.ucid, match.token)
    return sendLine(client, "AUTO_OK|1")
  end
  if state.match then return false end
  if fields[1] == "PAIR" then
    if state.ucid or #fields ~= 4 or fields[2] ~= "1"
      or not isToken(fields[3]) or not isToken(fields[4]) then return false end
    local token, code = fields[3]:lower(), fields[4]:lower()
    if tokenToUcid[token] then return sendLine(client, "PAIR_OK|1") end
    local count = 0
    for key, pending in pairs(pendingPairs) do
      if now > pending.expires then pendingPairs[key] = nil else count = count + 1 end
    end
    local pending = pendingPairs[code]
    if pending and pending.token ~= token then return false end
    if not pending then
      if count >= MAX_CLIENTS then return false end
      pendingPairs[code] = { token = token, expires = now + PAIR_TIMEOUT }
    end
    return sendLine(client, "PAIR_PENDING|1")
  end
  if fields[1] == "AUTH" then
    if state.ucid or fields[2] ~= "1" or not fields[3] then return false end
    local token = fields[3]:lower()
    local ucid = tokenToUcid[token]
    if not ucid then
      sendLine(client, "ERROR|AUTH")
      return false
    end
    authenticate(state, ucid, token)
    return sendLine(client, "AUTH_OK|1")
  end

  if fields[4] then fields[4] = percentDecode(fields[4]) end
  if fields[5] then fields[5] = percentDecode(fields[5]) end
  return dispatchRequest(client, state, fields, now)
end

local listener
if not sessionMode then
  local bindErr
  listener, bindErr = socket.bind(LOCAL_HOST, LOCAL_PORT)
  if not listener then
    log.write("GrowlerAEA", log.ERROR, "Could not bind local VR bridge: " .. tostring(bindErr))
    return
  end
  listener:settimeout(0)
end

local function cancelSession(playerId)
  local state = sessions[playerId]
  if state and state.pendingMissionRequest then
    pendingMissionRequests[state.pendingMissionRequest] = nil
    state.pendingMissionRequest = nil
  end
end

if sessionMode then
  if not rpcOk or type(rpc) ~= "table" or type(rpc.method) ~= "table" or type(rpc.sendEvent) ~= "function"
    or type(net.get_server_id) ~= "function" or type(net.send_rpc_request) ~= "function"
    or rpc.method[HELLO] ~= nil or rpc.method[REQUEST] ~= nil then
    log.write("GrowlerAEA", log.ERROR, "DCS session RPC unavailable or names already registered")
    return
  end
  local function player(sender)
    if not DCS.isServer() or type(sender) ~= "number" or sender == net.get_server_id() then return end
    local info = net.get_player_info(sender)
    if info and type(info.ucid) == "string" and info.ucid ~= "" then return info end
  end
  rpc.method[HELLO] = function(sender, version, challenge)
    if version ~= 1 or not isToken(challenge) then return end
    local info = player(sender)
    if not info then return end
    local old = sessions[sender]
    local now = clock()
    if old and now - old.helloAt < 1 then return end
    if old and old.challenge == challenge then
      old.helloAt = now
      pcall(rpc.sendEvent, sender, REPLY, 1, challenge, 0, true, old.generation)
      return
    end
    if not old then
      local count = 0
      for _, state in pairs(sessions) do count = count + 1 end
      if count >= MAX_CLIENTS then return end
    end
    cancelSession(sender)
    nextSession = nextSession + 1
    local generation = "g" .. nextSession .. "-" .. challenge
    sessions[sender] = {generation=generation, challenge=challenge, helloAt=now, activity=now,
      ucid=info.ucid, autoPlayer=sender, lastSequence=0}
    if not old then log.write("GrowlerAEA", log.INFO, "DCS EW session v1 negotiated") end
    pcall(rpc.sendEvent, sender, REPLY, 1, challenge, 0, true, generation)
  end
  rpc.method[REQUEST] = function(sender, version, generation, id, kind, action, value, context)
    if version ~= 1 or type(sender) ~= "number" or type(generation) ~= "string" or #generation > 64
      or type(id) ~= "number" or id < 1 or id > 2147483647 or id % 1 ~= 0
      or type(kind) ~= "string" or #kind > 7 or type(action) ~= "string" or #action > 40
      or type(value) ~= "string" or #value > 256 or type(context) ~= "string" or #context > 128
      or (kind ~= "SET" and context ~= "") then return end
    local state = sessions[sender]
    local info = state and player(sender)
    if not info or info.ucid ~= state.ucid or state.generation ~= generation or id <= state.lastSequence then return end
    local now = clock()
    state.activity = now
    if state.pendingMissionRequest then
      state.lastSequence = id
      return
    end
    local fields = {"REQ", id, kind}
    if kind == "SET" then
      fields[4], fields[5], fields[6] = action, value, context
    elseif kind == "DLINK" or (kind == "MAP" and action ~= "") then
      fields[4], fields[5] = action, value
    elseif action ~= "" or value ~= "" or not ({STATUS=true,TARGETS=true,MAP=true})[kind] then
      state.lastSequence = id
      return
    end
    dispatchRequest(sender, state, fields, now)
  end
  log.write("GrowlerAEA", log.INFO, "Experimental DCS session EW RPC handlers registered")
end

if autoAvailable then
  rpc.method[AUTO_PROBE] = function(sender, id)
    if not DCS.isServer() or not isToken(id) or sender == net.get_server_id() then return end
    local now, candidate = clock()
    for _, state in pairs(clients) do
      local match = state.match
      if match and match.id == id and match.expires >= now then
        if candidate or (match.player and match.player ~= sender) then return end
        candidate = match
      end
    end
    if not candidate then return end
    local info = net.get_player_info(sender)
    if not info or type(info.ucid) ~= "string" then return end
    if candidate.lastOffer and now - candidate.lastOffer < 1 then return end
    candidate.player, candidate.ucid, candidate.lastOffer = sender, info.ucid, now
    pcall(rpc.sendEvent, sender, AUTO_OFFER, id, candidate.secret)
  end
  log.write("GrowlerAEA", log.INFO, "Automatic pilot matching RPC handler registered")
end
if listener then log.write("GrowlerAEA", log.INFO,
  string.format("VR hook listening on %s:%d with %d pilot credentials", LOCAL_HOST,
    LOCAL_PORT, (function() local n=0 for _ in pairs(tokenToUcid) do n=n+1 end return n end)())) end
log.write("GrowlerAEA", log.INFO, "Mission bridge: a_do_script commands / user-event replies (v1)")
log.write("GrowlerAEA", log.INFO, "Startup diagnostics v2 enabled (server-only; no pilot needed)")

local GrowlerAeaVrHook = {}

function GrowlerAeaVrHook.onGameEvent(...)
  local event, tag, requestId, ok, payload = ...
  if event=="change_slot" and type(tag)=="number" then
    local playerId,slot=tag,tonumber(requestId)
    cancelSession(playerId)
    local info=net.get_player_info(playerId)
    occupiedSlots[playerId]=info and slot and slot>0 and {ucid=info.ucid,slot=slot} or nil
    if playerId then slotRevisions[playerId]=(slotRevisions[playerId] or 0)+1 end
    return
  end
  -- Sample argument types only: never log event payloads or pilot credentials.
  if clock() <= diagnosticWatchUntil and diagnosticEventSamples < 4 then
    local relevant = event == "user_event"
    local types = {}
    for i = 1, math.min(select("#", ...), 10) do
      local value = select(i, ...)
      types[#types+1] = type(value)
      if value == MISSION_EVENT or value == MISSION_PROBE_EVENT then relevant = true end
    end
    if relevant then
      diagnosticEventSamples = diagnosticEventSamples + 1
      log.write("GrowlerAEA", log.INFO, "Diagnostic: hook event observed; argumentTypes="
        .. table.concat(types, ",") .. " replyTagMatches=" .. tostring(tag == MISSION_EVENT)
        .. " probeTagMatches=" .. tostring(tag == MISSION_PROBE_EVENT))
    end
  end
  if event == "user_event" and tag == MISSION_PROBE_EVENT
    and clock() <= diagnosticWatchUntil then
    log.write("GrowlerAEA", log.INFO, "Diagnostic: fixed scalar user event received by hook")
    return
  end
  if event ~= "user_event" or tag ~= MISSION_EVENT then return end
  if type(requestId) ~= "string" then return end
  local request = pendingMissionRequests[requestId]
  if not request or request.result or clock() > request.deadline then return end
  if type(ok) ~= "boolean" or type(payload) ~= "string" then return end
  if #payload > MAX_MISSION_PAYLOAD then return end
  if ok and not payload:match("^%s*[%[{]") then return end
  request.result = { ok = ok, payload = payload }
  if not missionChannelVerified then
    missionChannelVerified = true
    log.write("GrowlerAEA", log.INFO, "Mission user-event response channel verified")
  end
end

local function flushMissionReplies(now)
  for requestId, request in pairs(pendingMissionRequests) do
    local result = request.result
    if not result and now >= request.deadline then
      result = { ok = false, payload = sessionMode and request.kind == "SET"
        and "Command outcome unknown; refreshing status"
        or "Mission reply timed out; check userEvent support and mission script" }
      log.write("GrowlerAEA", log.ERROR, "Mission reply timed out; no correlated user event received")
    end
    if result then
      pendingMissionRequests[requestId] = nil
      request.state.pendingMissionRequest = nil
      if request.diagnostic then
        log.write("GrowlerAEA", result.ok and log.INFO or log.ERROR,
          result.ok and "Mission sandbox/API round trip verified"
            or "Mission sandbox/API self-test failed; check mission script and userEvent support")
      elseif clients[request.client] == request.state or sessions[request.client] == request.state then
        local valid = true
        if sessionMode then
          local _, unit, slot = playerNameForUcid(request.state.ucid, request.client, true)
          valid = request.missionGeneration == missionGeneration
            and request.slotRevision == slotRevisions[request.client] and unit == request.slotUnit and slot == request.slotId
        end
        if request.slotStatus and result.ok and type(net.json2lua)=="function" then
          local decoded,status=pcall(net.json2lua,result.payload)
          if decoded and type(status)=="table" then
            local issue
            if status.ready==false then
              issue=request.slotStatus.." reply="..tostring(status.message or "not ready")
              if request.state.slotIssue~=issue then log.write("GrowlerAEA",log.INFO,"Slot lookup: "..issue) end
            end
            request.state.slotIssue=issue
          end
        end
        if valid and not response(request.client, request.sequence, result.ok, result.payload) then
          if not sessionMode then closeClient(request.client, clients) end
        end
      end
    end
  end
end

-- Some dedicated-server sessions omit slot data from net queries and do not
-- deliver change_slot game events. Promote a request only on confirmation.
function GrowlerAeaVrHook.onPlayerTryChangeSlot(playerId, side, slotId)
  local info=net.get_player_info(playerId)
  if info and info.ucid then
    requestedSlots[playerId]={ucid=info.ucid,slot=tonumber(slotId)}
  end
end

function GrowlerAeaVrHook.onPlayerChangeSlot(playerId)
  cancelSession(playerId)
  slotRevisions[playerId]=(slotRevisions[playerId] or 0)+1
  local requested=requestedSlots[playerId]
  requestedSlots[playerId]=nil
  local info=net.get_player_info(playerId)
  if requested and info and requested.ucid==info.ucid then
    occupiedSlots[playerId]=requested.slot and requested.slot>0 and requested or nil
  else
    occupiedSlots[playerId]=nil
  end
end

local function revokePairing(playerId)
  local token=sessionTokens[playerId]
  if not token then return end
  sessionTokens[playerId]=nil
  pairedPlayers[token]=nil
  tokenToUcid[token]=nil
  for client,state in pairs(clients) do
    if state.token==token and not state.autoPlayer then closeClient(client,clients) end
  end
end

local function resetPlayer(playerId)
  cancelSession(playerId)
  sessions[playerId] = nil
  occupiedSlots[playerId]=nil
  requestedSlots[playerId]=nil
  slotRevisions[playerId]=nil
  revokePairing(playerId)
  for client, state in pairs(clients) do
    if state.autoPlayer == playerId or (state.match and state.match.player == playerId) then
      closeClient(client, clients)
    end
  end
end

GrowlerAeaVrHook.onPlayerDisconnect = resetPlayer
GrowlerAeaVrHook.onPlayerConnect = resetPlayer

function GrowlerAeaVrHook.onSimulationStop()
  missionGeneration=missionGeneration+1
  for playerId in pairs(sessions) do cancelSession(playerId) end
  sessions = {}
  occupiedSlots={}
  requestedSlots={}
  missionProbeAt = nil
  for _, request in pairs(pendingMissionRequests) do
    request.result = { ok = false, payload = "Mission stopped" }
  end
  flushMissionReplies(clock())
  missionChannelVerified = false
end

function GrowlerAeaVrHook.onSimulationStart()
  missionProbeAt = clock() + 12
end

function GrowlerAeaVrHook.onPlayerTrySendChat(playerId, message, to)
  if sessionMode or type(message) ~= "string" or not message:match("^/growler%s") then return end
  local code = message:match("^/growler%s+(%x+)%s*$")
  local pending = code and pendingPairs[code:lower()]
  local info = net.get_player_info(playerId)
  if pending and pending.expires >= clock() and info and info.ucid then
    -- Use DCS's authenticated sender identity, never an identity supplied over TCP.
    revokePairing(playerId)
    tokenToUcid[pending.token] = info.ucid
    pairedPlayers[pending.token] = playerId
    sessionTokens[playerId] = pending.token
    pendingPairs[code:lower()] = nil
    net.send_chat_to("Growler VR paired. Controls follow your occupied [EA-18G] aircraft.", playerId)
  else
    net.send_chat_to("Growler VR pairing expired or invalid. Keep the overlay connecting and retry its code.", playerId)
  end
  return ""
end

local function pumpClients()
  flushMissionReplies(clock())
  if missionProbeAt and clock() >= missionProbeAt then
    missionProbeAt = nil
    queueMissionRequest(nil, {}, 0,
      'GROWLER_AEA_VR_API.status("__growler_bridge_selftest_no_pilot__")', clock())
  end
  if sessionMode then
    local now = clock()
    for playerId, state in pairs(sessions) do
      if now - state.activity > CLIENT_IDLE_TIMEOUT then
        cancelSession(playerId)
        sessions[playerId] = nil
      end
    end
    return
  end
  local accepted = listener:accept()
  if accepted then
    if (function() local n=0 for _ in pairs(clients) do n=n+1 end return n end)() >= MAX_CLIENTS then
      accepted:close()
    else
      accepted:settimeout(0)
      local acceptedAt = clock()
      clients[accepted] = { buffer = "", connectedAt = acceptedAt, lastActivityAt = acceptedAt }
    end
  end

  local now = clock()
  for client, state in pairs(clients) do
    local ok, keep = pcall(function()
      local chunk, err, partial = client:receive(4096)
      local data = chunk or partial
      if data and #data > 0 then
        state.lastActivityAt = now
        state.buffer = state.buffer .. data
        if #state.buffer > MAX_BUFFER_BYTES then return false end
        while true do
          local newline = state.buffer:find("\n", 1, true)
          if not newline then break end
          local line = state.buffer:sub(1, newline - 1):gsub("\r$", "")
          state.buffer = state.buffer:sub(newline + 1)
          if not handleRequest(client, state, line, now) then return false end
        end
      elseif err and err ~= "timeout" then
        return false
      end
      if (not state.ucid and now - state.connectedAt > AUTH_TIMEOUT)
        or now - state.lastActivityAt > CLIENT_IDLE_TIMEOUT then
        return false
      end
      return true
    end)
    if not ok or not keep then
      closeClient(client, clients)
    end
  end
  flushMissionReplies(clock())
end

local lastFrameErrorAt = 0
function GrowlerAeaVrHook:onSimulationFrame()
  local ok, err = pcall(pumpClients)
  if not ok then
    local now = clock()
    if now - lastFrameErrorAt >= 5 then
      log.write("GrowlerAEA", log.ERROR, "VR bridge frame error: " .. tostring(err))
      lastFrameErrorAt = now
    end
  end
end

DCS.setUserCallbacks(GrowlerAeaVrHook)
