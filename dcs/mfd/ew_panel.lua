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
    local types={"ALL","EWR","SAM","SHORAD","SEA","OTHER"}
    local plans={"ALL","EWR","SAM","SHORAD","SEA","OTHER","CUSTOM"}
    local function cycle(options,current)
        for i,v in ipairs(options) do if v==current then return options[i%#options+1] end end
        return options[1]
    end
    local function visible(t)
        return (not hsd.filter or hsd.filter=="ALL" or (t.category or "OTHER")==hsd.filter)
            and (not tonumber(t.rangeNm) or tonumber(t.rangeNm)<=(hsd.emitterRange or 100))
    end
    local function contacts(live,changed,pick)
        local rows,nextIds,selected={}, {}, 0
        if changed then ids={} end
        if live then
            for i,t in ipairs(targets or {}) do
                if i>100 then break end
                local name=t.name
                if visible(t) and type(name)=="string" and name~="" and not nextIds[name] then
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
        log.write("GrowlerMFD",log.INFO,"EW panel r15 ESM sync ready")
    end
    local actions={"esm_focus1","esm_focus2","esm_tdoa1","esm_tdoa2","esm_plan","esm_sector","esm_share"}
    local function values(e)
        local f,t=e.focusSlots or {},e.tdoaSlots or {}
        return {f[1] or "-",f[2] or "-",(t[1] or {}).id or "-",(t[2] or {}).id or "-",
            e.plan or "-",e.sector or "-",e.sharing or "-",hsd.filter or "ALL",hsd.emitterRange or 100,
            #(e.watchIds or {})}
    end
    local function inspected()
        for i,t in ipairs(targets or {}) do
            if i>100 then break end
            if t.name==hsd.emitter and visible(t) and type(t.track)=="table" then
                local id=t.track.id
                if type(id)=="string" and id:match("^T%d+$") then return id end
            end
        end
        return nil
    end
    local function watchKey(e)
        local ids={}
        for _,id in ipairs(e.watchIds or {}) do ids[#ids+1]=id end
        table.sort(ids)
        return table.concat(ids,",")
    end
    local function signature(e,settings,mode,goal)
        return settings.."/"..tostring(mode).."/"..goal.."/"..watchKey(e).."/"..tostring(inspected())
    end
    local function current(e,field)
        if field<=3 then return e.task end
        if field<=5 then return e.goal end
        if field==20 then return watchKey(e) end
        return values(e)[field>=14 and field-13 or field-6]
    end
    local function dispatch(job,action,v,now)
        report(action.."="..v.." field="..job.field)
        if not command(action,v) then return 2 end
        job.after,job.deadline,job.action,job.want=lastAccepted,now+5,action,v
        pending=job
        return 1
    end
    -- The relay accepts track IDs on the current four-option page only.
    -- Advance once per acknowledged page, never resend a timed-out SET.
    local function locate(job,e,now)
        if inspected()~=job.track or hsd.jetMode then return 2 end
        -- EVENTS and track choices share a bounded status payload.
        if (e.eventPage or 0)>0 then
            if job.closedEvents then return 2 end
            job.closedEvents=true
            return dispatch(job,"esm_events","0",now)
        end
        for _,opt in ipairs(e.options or {}) do
            if opt.id==job.track then
                if job.field==20 then
                    local family=opt.family
                    if not family or not family:match("^T%d+$") then return 2 end
                    local watch,found={},false
                    for _,id in ipairs(e.watchIds or {}) do
                        if id==family then found=true else watch[#watch+1]=id end
                    end
                    if not found then watch[#watch+1]=family end
                    if #watch>8 then return 2 end
                    table.sort(watch)
                    return dispatch(job,"esm_watch_set",table.concat(watch,","),now)
                end
                return dispatch(job,actions[job.field-6],job.track,now)
            end
        end
        job.visited[e.choicesPage or 1]=true
        for i=1,math.min(8,math.ceil((e.choicesTotal or 0)/4)) do
            if not job.visited[i] then return dispatch(job,"esm_page",tostring(i),now) end
        end
        return 2
    end
    local function request(e,field,pick,now)
        local job={field=field,initial=snapshot}
        if field<=5 then
            if current(e,field)==choices[field] then return 4 end
            return dispatch(job,field<=3 and "esm_task" or "esm_goal",choices[field],now)
        end
        local v=values(e)
        if field==18 or field==19 then
            if field==18 then
                if not state.transmitterFilters then return 2 end
                hsd.filter=cycle(types,v[8])
            else hsd.emitterRange=v[9]==20 and 100 or v[9]-20 end
            targetPage=1
            return 4
        end
        if field>=11 and field<=13 then
            local options=field==11 and plans or field==12 and {"ALL","FORWARD","SELECTED"} or {"OFF","FLIGHT"}
            if v[field-6]=="-" then return 2 end
            return dispatch(job,actions[field-6],cycle(options,v[field-6]),now)
        end
        local slot=field>=14 and field-13 or field-6
        if field~=20 then
            if v[slot]=="-" or hsd.jetMode then return 2 end
            if field>=14 then
                if v[slot]=="NONE" then return 4 end
                return dispatch(job,actions[slot],"NONE",now)
            end
            if field>=9 and v[7]~="FLIGHT" then return 7 end
        end
        local track=inspected()
        if not track or pick==0 or ids[hsd.emitter]~=pick then return 8 end
        if field~=20 then
            if v[slot]==track then return 4 end
            if v[slot%2==1 and slot+1 or slot-1]==track then return 9 end
        end
        job.track,job.visited=track,{}
        return locate(job,e,now)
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
        local settings=code>1 and table.concat(values(esm),",") or "-,-,-,-,-,-,-,-,-,0"
        local rebound=context~=state.commandContext or unit~=state.unit
        if rebound and context then hsd.emitter=nil end
        local identity=signature(esm,settings,mode,goal)
        local changed=rebound or owner~=port
        if changed or snapshot~=identity or not writable then ticket=0 end
        context,unit,owner,snapshot=state.commandContext,state.unit,port,identity
        local result=writable and 0 or 5
        if pending then
            if changed or code==1 then result=2
            elseif now>=pending.deadline then result=3
            elseif pending.action=="esm_page" or pending.action=="esm_events" then
                local actual=pending.action=="esm_page" and esm.choicesPage or esm.eventPage
                if not writable or identity~=pending.initial then result=2
                elseif lastAccepted>pending.after and tostring(actual)==pending.want then
                    result=locate(pending,esm,now)
                else result=1 end
            elseif lastAccepted>pending.after and current(esm,pending.field)==pending.want then result=4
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
            if not writable or pending or proof==0 or proof~=ticket or id<=high then
                result=pending and 1 or 2
                report("blocked field="..field.." stale, busy or unavailable")
            else
                ticket,high=0,id
                result=request(esm,field,pick,now)
                report("field="..field.." result="..result.." live="..settings)
            end
        end
        if writable and not pending and ticket==0 then
            generation=math.max(generation+1,math.floor(now*1000))
            ticket=generation
        end
        stage="reply"
        local list=contacts(code>1,changed,inspect)
        if inspect or field==18 or field==19 then
            settings=table.concat(values(esm),",")
            snapshot=signature(esm,settings,mode,goal)
        end
        list=settings.." "..list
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
            local token,id,proof,field,pick=raw:match("^([a-f0-9]+) (%d+) (%d+) (%d%d?) (%d+)$")
            if ip=="127.0.0.1" and token==secret and #id==13 and #proof<=13 and #pick<=9 and tonumber(field)<=20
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
            log.write("GrowlerMFD",log.INFO,"EW panel r15 link unavailable stage="..stage)
        end
    end
    function hook.onSimulationStop(...)
        shutdown()
        attempted, replied=false, false
        return stop(...)
    end
end
