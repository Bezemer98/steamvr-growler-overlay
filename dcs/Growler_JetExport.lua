-- SPDX-License-Identifier: GPL-3.0-only
-- Growler Hornet waypoint component. See vendor/dcs-dtc/NOTICE.md and LICENSE.
-- Runs in the client Export.lua context, separately from the native GUI hook.
-- Accepts authenticated waypoint data only; never executes received Lua.
if _G.GROWLER_JET_EXPORT_LOADED then return end
local function boot()
  package.path=package.path..';./LuaSocket/?.lua'
  package.cpath=package.cpath..';./LuaSocket/?.dll'
  local socket=require('socket')
  local json=assert(loadfile('Scripts/JSON.lua'))()
  local base=lfs.writedir()..'Scripts/GrowlerNativePanel/'
  local file=assert(io.open(base..'local.key','r'),'Growler waypoint key missing; rerun native installer')
  local token=file:read('*a'):gsub('%s',''); file:close()
  assert(#token==64 and token:match('^[a-f0-9]+$'),'Invalid Growler waypoint key')
  local run=assert(loadfile(base..'Growler_JetUpload.lua'))()
  assert(loadfile(base..'vendor/dcs-dtc/HornetWaypointHelpers.lua'),'Bundled Hornet helpers missing')()
  local listener,reader,output,task,request
  local cancelled=false
  local seen,order={},{}
  local function logError(message)
    if log and log.write then log.write('GrowlerJetExport',log.ERROR,tostring(message)) end
  end
  local function report(data,message)
    if output then output:sendto(json:encode({token=token,job=data.job,message=message,done=true}),'127.0.0.1',44325) end
  end
  local function valid(data)
    if type(data)~='table' or data.token~=token or type(data.job)~='string' or #data.job~=32
       or not data.job:match('^[a-f0-9]+$') or type(data.points)~='table' or #data.points<1 or #data.points>8 then return false end
    local function number(n,low,high)
      return type(n)=='number' and n==n and n>=low and n<=high
    end
    local count=0
    for key in pairs(data.points) do
      if type(key)~='number' or key%1~=0 or key<1 or key>#data.points then return false end
      count=count+1
    end
    if count~=#data.points then return false end
    for i,p in ipairs(data.points) do
      if type(p)~='table' or not number(p.slot,51,58) or p.slot%1~=0
         or not number(p.unitId,1,1e12) or p.unitId%1~=0
         or type(p.unitName)~='string' or #p.unitName<1 or #p.unitName>256
         or (p.playerName~=nil and (type(p.playerName)~='string' or #p.playerName<1 or #p.playerName>256))
         or not number(p.latitude,-90,90) or not number(p.longitude,-180,180)
         or not number(p.elevationFt,0,25000) or p.elevationFt%1~=0
         or type(p.label)~='string' or #p.label<1 or #p.label>12 or not p.label:match('^[A-Z0-9]+$') then return false end
      if i>1 and (p.slot~=data.points[i-1].slot+1 or p.unitId~=data.points[1].unitId
         or p.unitName~=data.points[1].unitName or p.playerName~=data.points[1].playerName) then return false end
    end
    return true
  end
  local function closeReader()
    if reader then reader.socket:close(); reader=nil end
  end
  local function accept(data)
    if type(data)=='table' and data.token==token and data.kind=='status' and type(data.job)=='string'
       and #data.job==32 and data.job:match('^[a-f0-9]+$') then
      output:sendto(json:encode({token=token,probe=data.job,available=true,identityMode='unit-or-pilot-runtime',
        message='Waypoint export connected'}),'127.0.0.1',44325)
      return
    end
    if not valid(data) then
      if type(data)=='table' and data.token==token and type(data.job)=='string'
         and #data.job==32 and data.job:match('^[a-f0-9]+$') then
        report(data,'Waypoint request incompatible; update client files and restart the relay')
      end
      return
    end
    if seen[data.job] then return end
    seen[data.job]=true; order[#order+1]=data.job
    if #order>64 then seen[table.remove(order,1)]=nil end
    if task then report(data,'Another Growler waypoint upload is running'); return end
    request=data; cancelled=false
    task=coroutine.create(function() run(data,function() return cancelled end) end)
  end
  local function tick()
    if not listener then return end
    if not reader then
      local client=listener:accept()
      if client then client:settimeout(0); reader={socket=client,buffer='',expires=socket.gettime()+2} end
    end
    if reader then
      local line,err,partial=reader.socket:receive('*l')
      reader.buffer=reader.buffer..(line or partial or '')
      if #reader.buffer>8192 then closeReader()
      elseif line then
        local raw=reader.buffer; closeReader()
        local ok,data=pcall(function() return json:decode(raw) end)
        if ok then accept(data) end
      elseif err=='closed' or socket.gettime()>reader.expires then closeReader() end
    end
    if task then
      local ok,err=coroutine.resume(task)
      if not ok then report(request,'Waypoint component failed; check the jet and dcs.log'); logError(err) end
      if not ok or coroutine.status(task)=='dead' then task=nil; request=nil end
    end
  end
  local function stop()
    cancelled=true
    if task then
      -- Resume cancellation through the uploader's cleanup to release a held
      -- cockpit button, even when the normal frame callbacks have stopped.
      for _=1,4 do
        local ok=coroutine.resume(task)
        if not ok or coroutine.status(task)=='dead' then break end
      end
      task=nil; request=nil
    end
    closeReader()
    if listener then listener:close(); listener=nil end
    if output then output:close(); output=nil end
  end
  local previousStart,previousFrame,previousStop=LuaExportStart,LuaExportBeforeNextFrame,LuaExportStop
  local function previous(fn) if type(fn)=='function' then local ok,err=pcall(fn); if not ok then logError(err) end end end
  LuaExportStart=function()
    previous(previousStart)
    stop(); seen={}; order={}
    local ok,err=pcall(function()
      output=assert(socket.udp()); output:settimeout(0)
      listener=assert(socket.bind('127.0.0.1',44327,2)); listener:settimeout(0)
      if log and log.write then log.write('GrowlerJetExport',log.INFO,'Waypoint listener ready on 127.0.0.1:44327') end
    end)
    if not ok then stop(); logError(err) end
  end
  LuaExportBeforeNextFrame=function()
    previous(previousFrame)
    local ok,err=pcall(tick)
    if not ok then stop(); logError(err) end
  end
  LuaExportStop=function() stop(); previous(previousStop) end
  _G.GROWLER_JET_EXPORT_LOADED=true
  if log and log.write then log.write('GrowlerJetExport',log.INFO,'Bundled waypoint export loaded; waiting for simulation start') end
end
local ok,err=pcall(boot)
if not ok and log and log.write then log.write('GrowlerJetExport',log.ERROR,tostring(err)) end
