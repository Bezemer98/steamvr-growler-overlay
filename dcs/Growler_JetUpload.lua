-- SPDX-License-Identifier: GPL-3.0-only
-- Called as a coroutine by the bundled Growler_JetExport.lua component.
-- Uses the bundled DCS-DTC Hornet subset; see vendor/dcs-dtc/NOTICE.md.
-- Hornet control sequence reference: the-paid-actor/dcs-dtc FA18 Waypoints.cs.
return function(request,cancelled)
  local dtc=assert(loadfile(lfs.writedir()..'Scripts/GrowlerNativePanel/vendor/dcs-dtc/HornetWaypointHelpers.lua'))()
  local socket=require('socket')
  local json=assert(loadfile('Scripts/JSON.lua'))()
  local output=assert(socket.udp()); output:settimeout(0)
  local input=assert(socket.udp())
  local bound=input:setsockname('127.0.0.1',44326)
  input:settimeout(0)
  local held,heartbeat,stopped=nil,0,false
  local runtimeId,initialModel,initialExportName,wrote,identityLogged
  local function report(message,done)
    output:sendto(json:encode({token=request.token,job=request.job,message=message,done=done==true}),'127.0.0.1',44325)
  end
  local function check()
    assert(not (cancelled and cancelled()),'Transfer cancelled')
    for _=1,16 do
      local raw,ip=input:receivefrom()
      if not raw then break end
      local ok,data=pcall(function() return json:decode(raw) end)
      if ip=='127.0.0.1' and ok and type(data)=='table' and data.token==request.token and data.job==request.job then
        heartbeat=socket.gettime(); if data.active~=true then stopped=true end
      end
    end
    assert(not stopped and socket.gettime()-heartbeat<2,'Transfer heartbeat lost or cancelled')
    local aircraft=LoGetSelfData()
    -- CJS EA-18G uses the Hornet cockpit devices and subsystem commands.
    local model=aircraft and aircraft.Name
    local currentId=tonumber(LoGetPlayerPlaneId())
    local unitName=aircraft and aircraft.UnitName
    local own,lookup=nil,'API unavailable'
    if not identityLogged or type(unitName)~='string' or unitName=='' then
      if currentId and type(LoGetObjectById)=='function' then
        local ok,value=pcall(LoGetObjectById,currentId)
        lookup=ok and (type(value)=='table' and 'ok' or 'no object') or 'query failed'
        if ok and type(value)=='table' then own=value end
      end
    end
    if not identityLogged then
      identityLogged=true
      -- Log only explicit identity fields, never the authenticated request/key.
      -- Diagnostics are read-only and must not interrupt the entry coroutine.
      if log and log.write then pcall(function()
        log.write('GrowlerJetExport',log.INFO,'Identity diagnostic v1: '..json:encode({
          requestedUnitName=request.points[1].unitName,requestedMissionId=request.points[1].unitId,
          requestedPlayerName=request.points[1].playerName or false,
          exportRuntimeId=currentId or false,exportModel=model or false,
          selfUnitName=unitName or false,selfGroupName=aircraft and aircraft.GroupName or false,
          objectUnitName=own and own.UnitName or false,objectGroupName=own and own.GroupName or false,
          objectLookup=lookup}))
      end) end
    end
    assert(model=='FA-18C_hornet' or model=='EA-18G','F/A-18C or CJS EA-18G cockpit required')
    assert(currentId and currentId>0 and currentId<=1e12 and currentId%1==0,'Aircraft runtime identity unavailable')
    if (type(unitName)~='string' or unitName=='') and own then unitName=own.UnitName end
    assert(type(unitName)=='string' and unitName~='','Aircraft unit name unavailable')
    -- In multiplayer Export.UnitName may be the pilot name rather than the
    -- mission unit name. Both expected values come from authenticated status.
    local expected=request.points[1]
    local pilotMatch=type(expected.playerName)=='string' and expected.playerName~='' and unitName==expected.playerName
    assert(unitName==expected.unitName or pilotMatch,'Occupied aircraft does not match paired unit')
    -- Mission IDs are not export runtime IDs. Keep the local identity fixed
    -- throughout entry, including respawns that retain the same pilot name.
    if not runtimeId then runtimeId=currentId; initialModel=model; initialExportName=unitName end
    assert(currentId==runtimeId and model==initialModel and unitName==initialExportName,'Aircraft changed during transfer')
  end
  local function wait(seconds)
    local untilTime=socket.gettime()+seconds
    repeat check(); coroutine.yield() until socket.gettime()>=untilTime
  end
  local function press(device,command)
    check(); held={device,command}
    wrote=true
    GetDevice(device):performClickableAction(command,1)
    wait(.12)
    GetDevice(device):performClickableAction(command,0); held=nil
    wait(.16)
  end
  local function ddi(button) press(36,3010+button) end
  local function ufc(command) press(25,command) end
  local function digits(text)
    for digit in text:gmatch('.') do ufc(3018+assert(tonumber(digit))) end
  end
  local function field(text) digits(text); ufc(3029); wait(.6) end
  local function coordinate(value,isLongitude)
    local whole=math.floor(math.abs(value)*60*10000+.5)
    local degrees=math.floor(whole/600000)
    local minutes=math.floor(whole/10000)%60
    local fraction=whole%10000
    ufc(3018+(isLongitude and (value<0 and 4 or 6) or (value<0 and 8 or 2)))
    field(tostring(degrees)..string.format('%02d',minutes))
    field(string.format('%04d',fraction))
  end
  local function condition(fn,button)
    for _=1,5 do check(); if fn() then return end; ddi(button) end
    assert(fn(),'Unexpected right DDI page; transfer stopped')
  end
  local ok,err
  -- Lua 5.1 cannot yield across pcall. Run the yielding body as a nested
  -- coroutine so errors can be caught and held buttons always released.
  local body=coroutine.create(function()
    assert(bound,'Another jet upload is using the local control port')
    assert(type(request.points)=='table' and #request.points==1,'Select exactly one waypoint per transfer')
    for _,point in ipairs(request.points) do
      assert(type(point.slot)=='number' and point.slot%1==0 and point.slot>=51 and point.slot<=58,
        'Waypoint destination must be 51-58; 59 is reserved for bullseye')
    end
    assert(type(dtc.DTC_FA18C_GetRightDDI)=='function','Bundled Hornet functions unavailable')
    local expires=socket.gettime()+5
    repeat
      assert(not (cancelled and cancelled()),'Transfer cancelled')
      for _=1,16 do
        local raw,ip=input:receivefrom(); if not raw then break end
        local good,data=pcall(function() return json:decode(raw) end)
        if good and ip=='127.0.0.1' and type(data)=='table' and data.token==request.token and data.job==request.job and data.active==true then heartbeat=socket.gettime() end
      end
      coroutine.yield()
    until heartbeat>0 or socket.gettime()>expires
    check()
    report('Entering Hornet waypoints...',false)
    condition(dtc.DTC_FA18C_CheckCondition_RightMFDSUPT,18)
    ddi(2); ddi(10); ddi(6) -- HSI, DATA, A/C
    if dtc.DTC_FA18C_CheckCondition_IsLatLongNotDecimal() then ddi(15) end
    ddi(7) -- WYPT
    if dtc.DTC_FA18C_CheckCondition_IsPreciseNotSelected() then ddi(19) end
    condition(dtc.DTC_FA18C_CheckCondition_SequencesDeselected,15)
    for _,point in ipairs(request.points) do
      local found=false
      for _=1,70 do
        check()
        local number=dtc.DTC_FA18C_GetCurrentWaypoint()
        assert(type(number)=='string','Waypoint page unreadable')
        if tonumber(number)==point.slot then found=true; break end
        ddi(12)
      end
      assert(found,'Cannot select waypoint slot')
      report('Entering WPT '..point.slot..' - '..point.label,false)
      ddi(5); ufc(3010); wait(.2) -- UFC, position
      coordinate(point.latitude,false); coordinate(point.longitude,true)
      ufc(3012); wait(.2); ufc(3010) -- elevation, feet
      field(tostring(point.elevationFt))
      assert(tonumber(dtc.DTC_FA18C_GetCurrentWaypoint())==point.slot,'Waypoint page changed')
    end
    ufc(3028)
    local labels={}
    for _,p in ipairs(request.points) do labels[#labels+1]='WPT '..p.slot..' '..p.label end
    report('ENTERED (not read-back verified): '..table.concat(labels,', '),true)
  end)
  repeat
    ok,err=coroutine.resume(body)
    if not ok or coroutine.status(body)=='dead' then break end
    coroutine.yield()
  until false
  if held then pcall(function() GetDevice(held[1]):performClickableAction(held[2],0) end) end
  if not ok then
    local detail=tostring(err):match('^.-:%d+:%s*(.*)$') or tostring(err)
    if log and log.write then log.write('GrowlerJetExport',log.ERROR,tostring(err)) end
    report((wrote and 'Transfer stopped; check waypoint: ' or 'Transfer not started: ')..detail:sub(1,160),true)
  end
  input:close(); output:close()
end
