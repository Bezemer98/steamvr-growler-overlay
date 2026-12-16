-- Inserted inside the installed Growler panel's boot() by the MFD installer.
-- The panel remains the only relay client. The cockpit supplies UI indices only.
do
  local function note(s) log.write('GrowlerMFD',log.INFO,'panel r7 '..s) end
  local fields={'mode','band','power','role'}
  local values={
    {'BARRAGE','DECEPTION'}, {'VHF_UHF','L_S','C','X','KU'},
    {'LOW','NORM','HIGH'}, {'ATTACK','PROTECT'}
  }
  local types={'ALQ99_LOW','ALQ99_HIGH','ALQ249_MID'}
  local function index(t,v)
    for i,name in ipairs(t) do if name==v then return i end end
    return 0
  end
  local function integer(v,max)
    return math.max(0,math.min(max,math.floor((tonumber(v) or 0)+0.5)))
  end
  local link,secret,version,lastStamp,lastPollAt,identity,pending,stage
  local function close()
    if link then pcall(function() link:close() end) end
    link,secret,identity,pending=nil,nil,nil,nil
    lastStamp,lastPollAt=0,0
  end
  local function start(now)
    stage='read-link'
    local file=assert(io.open(base..'mfd7.link','r'))
    local port,key=file:read('*n','*l')
    file:close()
    secret=assert(key:match('^ ([a-f0-9]+)$'))
    assert(#secret==64 and port>=49152 and port<=65535)
    stage='bind'
    link=assert(socket.udp())
    assert(link:setsockname('127.0.0.1',port))
    assert(link:settimeout(0))
    version=math.floor(now*1000)
    lastStamp=version
    stage='poll'
    note('bridge ready loopback only')
  end
  local function snapshot(now)
    local ok=running and uiReady and jamming.editable() and not jamming.popup
        and not jamming.pending and now-lastReply<1.5 and type(state.jammingPods)=='table'
        and type(state.commandContext)=='string' and state.commandContext~=''
    local pods=ok and state.jammingPods or {}
    local rows,ids={},{}
    for i=1,math.min(3,#pods) do
      local p=pods[i]
      local station=tonumber(tostring(p.id):match('^P(%d%d?)$'))
      if not station or station<1 then return nil end
      local row={station,index(types,p.type)}
      for j,f in ipairs(fields) do row[#row+1]=index(values[j],p[f]) end
      ids[i]=table.concat(row,',')
      row[7],row[8],row[9]=integer(p.heat,100),integer(p.used,9),integer(p.capacity,9)
      rows[i]=table.concat(row,',')
    end
    local sig=table.concat({session,tostring(state.commandContext),tostring(state.slotId),
      tostring(state.unit),tostring(state.missionGeneration),tostring(ok),table.concat(ids,';')},'|')
    if sig~=identity then
      version=version+1
      identity=sig
    end
    if pending and (version~=pending.version or now-pending.at>3) then pending=nil end
    return pods,table.concat(rows,';'),ok
  end
  local function frame(now)
    if not link then start(now) end
    if now-lastPollAt<0.04 then return end
    lastPollAt=now
    for _=1,4 do
      local msg,addr,port=link:receivefrom(256)
      if not msg then break end
      if addr=='127.0.0.1' and #msg<256 then
        local key,stamp,rev,col,row,opt=msg:match('^M7 (%x+) (%d+) (%d+) ([0-3]) ([0-4]) ([0-5])$')
        stamp=tonumber(stamp)
        if key==secret and stamp and stamp>lastStamp and math.abs(now*1000-stamp)<750 then
          lastStamp=stamp
          stage='snapshot'
          local pods,data,ok=snapshot(now)
          if not pods then return end
          local status=ok and 'LIVE' or 'WAIT'
          col,row,opt=tonumber(col),tonumber(row),tonumber(opt)
          if col>0 and ok then
            stage='edit'
            local p,field=pods[col],fields[row]
            local choice=field and values[row][opt]
            local action=field and 'pod_'..field
            status='REJECT'
            if p and choice and not pending and tonumber(rev)==version and p[field]~=choice
                and jamming.allowed(p,action,choice) then
              -- Consume the version before dispatch. Never replay a lost edit.
              version=version+1
              pending={version=version,at=now}
              if command(action,p.id..':'..choice) then status='SENT' end
            end
            note('edit col='..col..' row='..row..' result='..status)
          end
          stage='reply'
          link:sendto(string.format('J7 %s %.0f %.0f %s %s',secret,stamp,version,status,data),addr,port)
          stage='poll'
        end
      end
    end
  end
  local originalFrame,originalStop=hook.onSimulationFrame,hook.onSimulationStop
  local failed=false
  close()
  function hook.onSimulationFrame()
    originalFrame()
    if running and not failed and not pcall(frame,socket.gettime()) then
      failed=true
      close()
      note('bridge unavailable stage='..tostring(stage)..' - panel continues independently')
    end
  end
  function hook.onSimulationStop()
    close()
    failed=false
    originalStop()
  end
end
