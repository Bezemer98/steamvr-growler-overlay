-- Growler EW dispatch over the DCS multiplayer session.
local clock = DCS.getRealTime
local MAX_CLIENTS = 32
local STATUS_INTERVAL = 0.09375
local TARGETS_INTERVAL = 0.25
local MAP_INTERVAL = 0.5
local COMMAND_INTERVAL = 0.15
local CLIENT_IDLE_TIMEOUT = 120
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

local sessions = {}
local HELLO, REQUEST, REPLY = "GrowlerEWHelloV1", "GrowlerEWRequestV1", "GrowlerEWReplyV1"
local nextSession = 0
local rpcOk, rpc = pcall(require, "RPC")
local function isToken(value)
  return type(value) == "string" and #value == 32 and value:match("^%x+$") ~= nil
end

local function playerNameForUcid(ucid, id)
  local info = net.get_player_info(id)
  if not info or info.ucid ~= ucid or type(info.name) ~= "string" then return end
  if tonumber(info.side) == 0 then return info.name end
  local slot = tonumber(info.slot) or tonumber(net.get_player_info(id, "slot"))
  if not slot and type(net.get_slot) == "function" then
    local ok, _, current = pcall(net.get_slot, id)
    if ok then slot = tonumber(current) end
  end
  local occupied = occupiedSlots[id]
  if not slot and occupied and occupied.ucid == ucid then slot = occupied.slot end
  if slot and slot > 0 and type(DCS.getUnitProperty) == "function" and DCS.UNIT_NAME then
    local ok, unit = pcall(DCS.getUnitProperty, slot, DCS.UNIT_NAME)
    if ok and type(unit) == "string" and unit ~= "" then return info.name, unit, slot end
  end
  return info.name, nil, slot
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
    missionGeneration = missionGeneration, slotRevision = slotRevisions[state.playerId],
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
  local state = sessions[client]
  if state then pcall(rpc.sendEvent, client, REPLY, 1, state.generation, sequence, ok, payload) end
end

local actionValues = {
  xmit="ON OFF", targeting="MANUAL", preset="OFFENSIVE BALANCED DEFENSIVE",
  f10_markers="ON OFF", f10_debug="ON OFF", display="COMPACT FULL",
  loadout="1xALQ99 2xALQ99 3xALQ99 2xALQ249 2xALQ249_1xALQ99", power="LOW NORM HIGH",
  band="BOTH S-BAND X-BAND", offensive_bias="AUTO FORWARD LEFT RIGHT AFT",
  defensive_sector="ANY FORWARD LEFT RIGHT AFT", messages="LOW NORM DEBUG",
  esm_task="WIDE BALANCED FOCUS",esm_plan="ALL EWR SAM SHORAD SEA OTHER CUSTOM",
  esm_focus="NEXT PREVIOUS CLEAR",esm_goal="Q3 Q4",esm_watch="ADD REMOVE CLEAR",
  esm_share="OFF FLIGHT",
  esm_fix="REQUEST CANCEL",esm_sector="ALL FORWARD SELECTED",esm_heading="LEFT RIGHT TRACK",
  esm_memory="AUTO HOLD DROP",
  esm_alerts="OFF FOCUSED ALL",esm_sound="OFF ON",esm_auto_release="OFF ON",
}
local function validAction(action, value)
  if action=="pod_target" then
    local id,slot,track=value:match("^(P[369]):([12]):([A-Z%d]+)$")
    return #value<=24 and id~=nil and (track=="NONE" or track:match("^T%d+$")~=nil)
  end
  local podValues={pod_mode="BARRAGE DECEPTION",pod_role="ATTACK PROTECT",
    pod_band="VHF_UHF L_S C X KU",pod_power="LOW NORM HIGH",pod_type="ALQ99_LOW ALQ99_HIGH"}
  if podValues[action] then
    local id,choice=value:match("^(P[1-9]):([A-Z%d_]+)$")
    return #value<=24 and id~=nil and (" "..podValues[action].." "):find(" "..choice.." ",1,true)~=nil
  end
  if action=="esm_events" then return value:match("^[0-8]$")~=nil end
  if action=="esm_tdoa_finish" or action=="esm_tdoa_auto" then
    local id,choice=value:match("^(R%d+):([A-Z]+)$")
    return #value<=24 and id~=nil and (action=="esm_tdoa_finish" and (choice=="HOLD" or choice=="RELEASE") or
      action=="esm_tdoa_auto" and (choice=="ON" or choice=="OFF"))
  end
  if action=="esm_page" then return value:match("^[1-8]$")~=nil end
  if action=="esm_focus1" or action=="esm_focus2" or action=="esm_tdoa1" or action=="esm_tdoa2" or action=="esm_focus" then
    if value=="NONE" or value=="CURRENT" then return action~="esm_focus" end
    if #value<=12 and value:match("^T%d+$") then return true end
  end
  if action=="esm_watch_set" then return #value<=160 and (value=="" or value:match("^T%d+[T%d,]*$")~=nil) end
  if action=="esm_accept" or action=="esm_decline" then return #value<=12 and value:match("^R%d+$")~=nil end
  if action == "target" or action == "waypoint" then
    return #value > 0 and #value <= 256 and not value:find("%z")
  end
  if action == "clear_targets" or action == "reset_defaults" or action=="esm_reset" then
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
    or kind == "TARGETS" and (fields[4]=="PAGE" and COMMAND_INTERVAL or TARGETS_INTERVAL)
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

  local playerName, slotUnit, slotId = playerNameForUcid(state.ucid, client)
  if not playerName then
    return response(client, sequence, false, "Pilot is not connected")
  end
  if not slotUnit then
    if kind == "STATUS" then
      return response(client, sequence, true, '{"ready":false,"message":"Occupy an eligible Growler aircraft"}')
    end
    if kind == "TARGETS" then return response(client, sequence, true, '[]') end
    if kind == "MAP" or kind == "DLINK" then return response(client, sequence, true, '{"available":false}') end
    return response(client, sequence, false, "No server-confirmed aircraft")
  end
  local escapedPlayer = string.format("%q", playerName)
  local slotArg = "," .. string.format("%q",slotUnit)
  local context = table.concat({missionGeneration,slotRevisions[client] or 0,slotId,state.generation}, ":")
  local expression

  if kind == "STATUS" and #fields == 3 then
    -- Advertise the limit enforced by this hook, even with an older mission adapter.
    local prefix = '{"podAssignmentTransportVersion":1,"jammingTransportVersion":1,"esmSettingsTransportVersion":4,"targetPagingTransportVersion":1,"tacticalIntervalMs":' .. math.floor(MAP_INTERVAL * 1000) .. ','
    prefix = prefix .. '"commandContext":"' .. context .. '",'
    expression = "(function() local status = GROWLER_AEA_VR_API.status(" .. escapedPlayer
      .. slotArg .. "); return (status:gsub('^{', " .. string.format("%q",prefix) .. ", 1)) end)()"
  elseif kind == "TARGETS" and #fields == 3 then
    expression = "GROWLER_AEA_VR_API.targets(" .. escapedPlayer .. slotArg .. ")"
  elseif kind == "TARGETS" and #fields == 5 then
    local offset=tonumber(fields[5])
    if fields[4]~="PAGE" or not offset or offset%1~=0 or offset<1 or offset>180 then
      return response(client,sequence,false,"Invalid radar target page")
    end
    expression = "GROWLER_AEA_VR_API.targets(" .. escapedPlayer .. slotArg .. "," .. offset .. ")"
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
  elseif kind == "SET" and #fields == 6 then
    if fields[6] ~= context then
      return response(client, sequence, false, "Aircraft context changed")
    end
    local action = fields[4]
    local value = fields[5]
    if #action > 40 or #value > 256 then return false end
    if not validAction(action, value) then
      return response(client, sequence, false, "Invalid command")
    end
    expression = "GROWLER_AEA_VR_API.command(" .. escapedPlayer .. ","
      .. string.format("%q", action) .. "," .. string.format("%q", value) .. slotArg .. ")"
  else
    return response(client, sequence, false, "Unsupported request")
  end

  do
    local oldAdapter = kind == "TARGETS" and "[]" or
      '{"ready":false,"available":false,"ok":false,"message":"Update Growler mission adapter for DCS sessions"}'
    expression = "(function() if GROWLER_AEA_VR_API.slotIdentityVersion ~= 1 then return "
      .. string.format("%q",oldAdapter) .. " end; return " .. expression .. " end)()"
  end
  queueMissionRequest(client, state, sequence, expression, now, kind=="STATUS" and
    ("playerId="..tostring(client).." slot="..tostring(slotId or "unavailable").." unit="..tostring(slotUnit or "unresolved")) or nil,
    slotUnit, slotId, kind)
  return true
end

local function cancelSession(playerId)
  local state = sessions[playerId]
  if state and state.pendingMissionRequest then
    pendingMissionRequests[state.pendingMissionRequest] = nil
    state.pendingMissionRequest = nil
  end
end

do
  if type(clock) ~= "function" or not rpcOk or type(rpc) ~= "table" or type(rpc.method) ~= "table" or type(rpc.sendEvent) ~= "function"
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
      ucid=info.ucid, playerId=sender, lastSequence=0}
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
    elseif kind == "DLINK" or ((kind == "MAP" or kind == "TARGETS") and action ~= "") then
      fields[4], fields[5] = action, value
    elseif action ~= "" or value ~= "" or not ({STATUS=true,TARGETS=true,MAP=true})[kind] then
      state.lastSequence = id
      return
    end
    dispatchRequest(sender, state, fields, now)
  end
  log.write("GrowlerAEA", log.INFO, "Experimental DCS session EW RPC handlers registered")
end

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
      result = { ok = false, payload = request.kind == "SET"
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
      elseif sessions[request.client] == request.state then
        local _, unit, slot = playerNameForUcid(request.state.ucid, request.client)
        local valid = request.missionGeneration == missionGeneration
          and request.slotRevision == slotRevisions[request.client] and unit == request.slotUnit and slot == request.slotId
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
        if valid then response(request.client, request.sequence, result.ok, result.payload) end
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

local function resetPlayer(playerId)
  cancelSession(playerId)
  sessions[playerId] = nil
  occupiedSlots[playerId]=nil
  requestedSlots[playerId]=nil
  slotRevisions[playerId]=nil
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

local function pumpClients()
  flushMissionReplies(clock())
  if missionProbeAt and clock() >= missionProbeAt then
    missionProbeAt = nil
    queueMissionRequest(nil, {}, 0,
      'GROWLER_AEA_VR_API.status("__growler_bridge_selftest_no_pilot__")', clock())
  end
  local now = clock()
  for playerId, state in pairs(sessions) do
    if now - state.activity > CLIENT_IDLE_TIMEOUT then
      cancelSession(playerId)
      sessions[playerId] = nil
    end
  end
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
