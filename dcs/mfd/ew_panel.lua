-- Scoped inside the existing native hook. Keep panel credentials and pilot identity inside this hook.
do
    local server, secret, nextPoll, attempted = nil, nil, 0, false
    local stage, replied = "init", false
    local modes = {WIDE=2, BALANCED=4, FOCUS=6}
    local goals = {Q3=4,Q4=5}
    local choices = {"WIDE","BALANCED","FOCUS","Q3","Q4"}
    local ticket, generation, high = 0, 0, 0
    local owner, context, unit, snapshot, pending
    local function report(message)
        log.write("GrowlerMFD",log.INFO,"ESM bridge "..message)
    end
    -- Opaque per-contact IDs keep inspection tied to the panel name across reordering.
    -- Drop IDs for vanished contacts. Never transport raw mission names as commands.
    local ids, serial = {}, 0
    local function contacts(live,changed,pick)
        local rows,nextIds,selected={}, {}, 0
        if changed then ids={} end
        if live then
            for i,t in ipairs(targets or {}) do
                if i>100 then break end
                local name=t.name
                if type(name)=="string" and name~="" and not nextIds[name] then
                    if not ids[name] then serial=serial+1 end
                    local id=ids[name] or serial
                    nextIds[name]=id
                    if pick==id and not hsd.jetMode and not hsd.jetBusy then
                        hsd.emitter=name
                        report("inspect id="..id)
                    end
                    if hsd.emitter==name then selected=id end
                    local track=type(t.track)=="table" and t.track or {}
                    local label=tostring(t.displayName or name):upper():gsub("[^A-Z0-9 /%-]"," "):sub(1,16)
                    local trackId=tostring(track.id or "---"):upper():gsub("[^A-Z0-9%-]",""):sub(1,6)
                    local quality=tostring(track.quality or "-"):match("^[0-5]$") or "-"
                    local bearing=type(track.bearing)=="table" and tonumber(track.bearing.deg)
                    local range=track.latitude and track.longitude and tonumber(track.rangeNm)
                    local brg=bearing and string.format("%03d",math.floor(bearing+0.5)%360) or "---"
                    local nm=range and range>=0 and range<1000 and string.format("%.1f",range) or "---"
                    rows[#rows+1]=id..":"..label..":"..trackId.." Q"..quality.."  "..brg.."  "..nm
                end
            end
        end
        ids=nextIds
        return selected.."|"..table.concat(rows,"|")
    end
    local function shutdown()
        ids={}
        ticket,owner,context,unit,snapshot,pending=0,nil,nil,nil,nil,nil
        if server then pcall(server.close,server) end
        server, secret, nextPoll = nil, nil, 0
    end
    local function start()
        attempted=true
        stage="config"
        local port, token = 0, "GRW_EW_CONFIG"
        secret=token
        assert(#secret==64 and port>=49152 and port<=65535)
        stage="udp"
        server=assert(socket.udp())
        assert(server:settimeout(0))
        stage="bind"
        assert(server:setsockname("127.0.0.1",port))
        stage="receive"
        log.write("GrowlerMFD",log.INFO,"EW panel r14 ESM sync ready")
    end
    -- A ticket belongs to one cockpit socket and one confirmed settings snapshot.
    -- Rotate it before dispatch, including on refusal. Never retry a command.
    local function handle(now,ip,port,id,proof,field,pick)
        local esm=type(state.esm)=="table" and state.esm or {}
        local mode,goal=modes[esm.task],goals[esm.goal] or 0
        local code=1
        if ready and not paused and now>=lastReply and now-lastReply<1.5
           and mode and type(state.xmit)=="boolean" then
            code=mode+(state.xmit and 1 or 0)
        else
            goal=0
        end
        local writable=code>1 and goal>0 and uiReady and type(state.commandContext)=="string"
            and state.commandContext~="" and state.unit and not hsd.jetBusy
            and state.esmSettingsVersion==4 and state.esmSettingsTransportVersion==4 and not esm.detailOmitted
        local settings=code>1 and mode*10+goal or 0
        local rebound=context~=state.commandContext or unit~=state.unit
        if rebound and context then hsd.emitter=nil end
        local changed=rebound or owner~=port
        if changed or snapshot~=settings or not writable then ticket=0 end
        context,unit,owner,snapshot=state.commandContext,state.unit,port,settings
        local result=writable and 0 or 5
        if pending then
            if changed or code==1 then result=2
            elseif lastAccepted>pending.after and esm[pending.key]==choices[pending.field] then result=4
            elseif now>=pending.deadline then result=3
            else result=1 end
            if result~=1 then
                report("field="..pending.field.." result="..result.." live="..settings)
                pending=nil
            end
        end
        local inspect
        if field==6 then
            if writable and not pending and proof~=0 and proof==ticket and id>high and not hsd.jetMode then
                inspect,high,ticket=pick,id,0
            else
                report("inspection blocked")
            end
        elseif field>0 then
            local action=field<=3 and "esm_task" or "esm_goal"
            if not writable or pending or proof==0 or proof~=ticket or id<=high then
                result=pending and 1 or 2
                report("blocked field="..field.." stale, busy or unavailable")
            else
                ticket,high=0,id
                if esm[field<=3 and "task" or "goal"]==choices[field] then
                    result=4
                elseif command(action,choices[field]) then
                    pending={field=field,key=field<=3 and "task" or "goal",after=lastAccepted,deadline=now+5}
                    result=1
                else
                    result=2
                end
                report(action.."="..choices[field].." result="..result.." live="..settings)
            end
        end
        if writable and not pending and ticket==0 then
            generation=math.max(generation+1,math.floor(now*1000))
            ticket=generation
        end
        stage="reply"
        local list=contacts(code>1,changed,inspect)
        local sent=server:sendto(string.format("%s %.0f %d %d %.0f %d %s",secret,id,code,goal,ticket,result,list),ip,port)
        if not replied then
            report("first reply="..tostring(sent~=nil).." live="..settings.." result="..result)
            replied=true
        end
        stage="receive"
    end
    local function respond()
        if not running then ticket,pending=0,nil; return end
        local now=socket.gettime()
        if now<nextPoll then return end
        nextPoll=now+0.1
        if not attempted then start() end
        if not server then return end
        for _=1,4 do
            local raw,ip,port=server:receivefrom(120)
            if not raw then break end
            local token,id,proof,field,pick=raw:match("^([a-f0-9]+) (%d+) (%d+) ([0-6]) (%d+)$")
            if ip=="127.0.0.1" and token==secret and #id==13 and #proof<=13 and #pick<=9
               and math.abs(now-tonumber(id)/1000)<1 then
                handle(now,ip,port,tonumber(id),tonumber(proof),tonumber(field),tonumber(pick))
            end
        end
    end
    local frame,stop=hook.onSimulationFrame,hook.onSimulationStop
    function hook.onSimulationFrame(...)
        frame(...)
        if not pcall(respond) then
            shutdown()
            log.write("GrowlerMFD",log.INFO,"EW panel r14 link unavailable stage="..stage)
        end
    end
    function hook.onSimulationStop(...)
        shutdown()
        attempted, replied=false, false
        return stop(...)
    end
end
