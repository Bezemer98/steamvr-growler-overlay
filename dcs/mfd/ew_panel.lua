-- Scoped inside the existing native hook. Keep panel credentials and pilot identity inside this hook.
do
    local server, secret, nextPoll, attempted = nil, nil, 0, false
    local stage, replied = "init", false
    local modes = {WIDE=2, BALANCED=4, FOCUS=6}
    local goals = {Q3=4,Q4=5}
    local choices = {"WIDE","BALANCED","FOCUS","Q3","Q4"}
    local ticket, generation, high = 0, 0, 0
    local owner, context, unit, snapshot, pending
    local outcome, receiverStatus, jetRequest, jetResult, jetUntil, jetStarted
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
    local function clean(text,n)
        return tostring(text or "-"):upper():gsub("[^A-Z0-9 /%.%-]"," "):sub(1,n)
    end
    -- The HSD and MON can inspect a track outside the EMIT filters.
    -- Keep its summary separate so list paging and waypoint rules stay intact.
    local function contacts(live,changed,pick)
        local rows,nextIds,selected={}, {}, 0
        local summary="-,-,-,-"
        if changed then ids={} end
        if live then
            for i,t in ipairs(targets or {}) do
                if i>100 then break end
                local name=t.name
                if type(name)=="string" and name~="" and not nextIds[name] then
                    if not ids[name] then serial=serial+1 end
                    local id=ids[name] or serial
                    nextIds[name]=id
                    local listed=visible(t)
                    if listed and pick==id and not hsd.jetMode and not hsd.jetBusy then
                        hsd.emitter,hsd.focus,hsd.dlinkInspect=name,name,nil
                        report("inspect id="..id)
                    end
                    local track=type(t.track)=="table" and t.track or {}
                    local label=clean(t.displayName or name,16):gsub("%."," ")
                    if label=="" then label="-" end
                    local trackId=tostring(track.id or "---"):upper():gsub("[^A-Z0-9%-]",""):sub(1,9)
                    local quality=tostring(track.quality or "-"):match("^[0-5]$") or "-"
                    if hsd.emitter==name then
                        selected=id
                        summary=table.concat({label,trackId,quality,clean(t.band and t.band:gsub("_","/"),8)},",")
                    end
                    if listed then
                        local bearing=type(track.bearing)=="table" and tonumber(track.bearing.deg)
                        local range=track.latitude and track.longitude and tonumber(track.rangeNm)
                        local brg=bearing and string.format("%03d",math.floor(bearing+0.5)%360) or "---"
                        local nm=range and range>=0 and range<1000 and string.format("%.1f",range) or "---"
                        rows[#rows+1]=id..":"..label..":"..trackId.." Q"..quality.."  "..brg.."  "..nm
                    end
                end
            end
        end
        ids=nextIds
        local peers=live and tonumber((state.esm or {}).available) or "-"
        return selected.."|"..table.concat(rows,"|").."&"..summary..","..peers..","..(state.barrageMinQuality or 3)
    end
    -- Project with the installed native tactical plugin. Send only clipped display
    -- geometry and opaque IDs to the cockpit, never mission coordinates.
    local mapIds,previousPlot={},nil
    local function pixel(v)
        return math.max(0,math.min(999,math.floor(v+0.5)))
    end
    -- The GUI normally annotates contacts while drawing its visible map.
    -- Build the same view on copies when the GUI is hidden.
    local function snapshotMap()
        local picks,byName={},{}
        for _,target in ipairs(targets or {}) do
            byName[target.name]=target
            if target.selected and type(state.selectedTargets)~="table" then picks[target.name]=true end
        end
        for _,name in ipairs(state.selectedTargets or {}) do picks[name]=true end
        local view={contacts={}}
        for k,v in pairs(mapData) do if k~="contacts" then view[k]=v end end
        for _,c in ipairs(mapData.contacts or {}) do
            local item={}
            for k,v in pairs(c) do item[k]=v end
            local target=byName[c.name] or {}
            item.displayName=c.displayName or target.displayName
            item.harmCode=target.harmCodes or c.harmCode
            if state.targetingMode=="MANUAL" then item.selected=picks[c.name]==true end
            item.jamming=tactical.jamming(state.xmit and state.jammedSams or {},c.name)
            view.contacts[#view.contacts+1]=item
        end
        return view,picks
    end
    local function mapControl(field,pick)
        if not tactical or not mapData or not mapData.available then return end
        if field==21 then
            for _,c in ipairs(mapData.contacts or {}) do
                if mapIds[c.name]==pick then
                    hsd.focus,hsd.emitter,hsd.dlinkInspect=c.name,c.name,nil
                    report("HSD inspect id="..pick)
                    return
                end
            end
        elseif field==22 then hsd.rangeIndex=math.max(1,hsd.rangeIndex-1)
        elseif field==23 then hsd.rangeIndex=math.min(#tactical.ranges,hsd.rangeIndex+1)
        elseif field==24 then hsd.expandName=nil; hsd.rangeIndex=tactical.fit(snapshotMap())
        elseif field==25 then
            if hsd.expandName then hsd.expandName=nil else hsd.expandName=hsd.focus end
        elseif field==26 then hsd.decentered=not hsd.decentered
        elseif field==27 then hsd.declutter=cycle({"MIN","NORMAL","ALL"},hsd.declutter)
        elseif field==28 then
            hsd.dlinkScope=cycle({"FLIGHT","GLOBAL","OFF"},hsd.dlinkScope)
            hsd.dlink,hsd.dlinkInspect,hsd.dlinkMotion={},nil,nil
        elseif field==29 then hsd.esmGuide=not hsd.esmGuide
        elseif field==30 then
            local peers=(hsd.dlink or {}).wingmen or {}
            local index=1
            for i,peer in ipairs(peers) do
                if peer.id==hsd.dlinkInspect then index=i+1; break end
            end
            hsd.dlinkInspect=peers[index] and peers[index].id
        end
    end
    local function plot(now,budget)
        if not tactical or not mapData or not mapData.available then mapIds={}; return "WAIT" end
        local view,picks=snapshotMap()
        local dl=hsd.dlink or {}
        if not dl.available or dl.scope~=hsd.dlinkScope or hsd.dlinkScope=="OFF" then dl={} end
        -- A hidden native window clears map focus when its feed goes idle.
        if not hsd.focus then hsd.focus=hsd.emitter end
        local scene=tactical.scene(view,tactical.ranges[hsd.rangeIndex],hsd.focus,hsd.expandName,
            now,dl,hsd.dlinkInspect,picks,hsd.declutter,hsd.decentered,hsd.esmGuide)
        if not scene.available then mapIds={}; return "WAIT" end
        if not scene.expanded then hsd.expandName=nil end
        local markers,nextIds,segments={}, {}, {}
        local detail="NO SELECTION"
        for _,m in ipairs(scene.markers) do
            local id=mapIds[m.name]
            if not id then serial=serial+1; id=serial end
            nextIds[m.name]=id
            local track=m.track or {}
            local selected=m.name==hsd.focus
            local label=clean(track.id or m.harmCode or m.displayName,5)
            if m.bearingOnly then label="B"..label elseif m.offscale then label=">"..label end
            local effect=m.jamming
            if selected then
                detail=string.format("%s %s Q%s %03d %s %s",clean(m.displayName,12),clean(track.id,6),
                    clean(track.quality,1),math.floor(m.bearingDeg+.5)%360,
                    m.bearingOnly and "BRG ONLY" or string.format("%.1fNM",m.rangeNm),
                    state.xmit and clean(effect.label,12) or "TX OFF")
            end
            markers[#markers+1]=string.format("%d,%d,%d,%d,%s",id,pixel(m.x),pixel(m.y),
                selected and 2 or (m.selected or picks[m.name]) and 1 or 0,label)
        end
        mapIds=nextIds
        -- Static rings are drawn once by the DDI. Prioritize ownship and data link
        -- over lower priority uncertainty/leader strokes in the bounded pool.
        for priority=1,2 do
            for _,l in ipairs(scene.lines) do
                local primary=l.role=="own" or l.role=="dlink" or l.role=="guide"
                if l.role~="grid" and primary==(priority==1) and #segments<170 then
                    segments[#segments+1]=string.format("%03d%03d%03d%03d",
                        pixel(l.x1),pixel(l.y1),pixel(l.x2),pixel(l.y2))
                end
            end
        end
        local meta=string.format("%g,%d,%s,%s,%d,%d,%d,%d",scene.rangeNm,
            scene.decentered and 1 or 0,hsd.declutter,hsd.dlinkScope,hsd.esmGuide and 1 or 0,
            scene.expanded and 1 or 0,math.floor((mapData.ownship.headingDeg or 0)+.5)%360,
            scene.ownOutside and 1 or 0)
        local status=meta:match("^(.-),%d+,%d$").." contacts="..#markers
        if status~=previousPlot then report("HSD scene "..status.." lines="..#segments); previousPlot=status end
        -- DDI callsigns use the tactical projection even at MIN declutter.
        -- Keep them out of the emitter ID pool and never transmit world coordinates.
        local labels,peerNames={},{}
        local p=scene.projection
        for i,peer in ipairs(dl.wingmen or {}) do
            if i>4 then break end
            peerNames[peer.label]=true
            if p and peer.northM and peer.eastM then
                local a=math.rad(p.heading)
                local n=(peer.northM-scene.center.northM)/p.metresPerPixel
                local e=(peer.eastM-scene.center.eastM)/p.metresPerPixel
                local x=p.x+e*math.cos(a)-n*math.sin(a)
                local y=p.y-n*math.cos(a)-e*math.sin(a)
                local forward=scene.decentered and not scene.expanded
                local inside=x>=16 and x<=604 and y>=(forward and 49 or 18) and y<=(forward and 438 or 444)
                if scene.expanded then inside=n*n+e*e<=213*213 end
                if inside then
                    labels[#labels+1]=string.format("%d,%d,F/%s",pixel(x),pixel(y-32),clean(peer.label,8))
                end
            end
        end
        for _,l in ipairs(scene.labels) do
            local cardinal=l.text:match("^[NESW]$")
            if #labels<10 and l.text~=scene.dlinkSummary and not peerNames[l.text] and (cardinal or (l.role=="own" and l.text~="YOU" and l.text~="OWN AIRCRAFT OUTSIDE EXPAND")) then
                local x=l.x+(cardinal and 5 or (l.width or 0)/2)
                if cardinal or (x>=45 and x<=575 and l.y>0 and l.y<432) then
                    labels[#labels+1]=string.format("%d,%d,%s",pixel(x),pixel(l.y+9),clean(l.text,10))
                end
            end
        end
        for _,peer in ipairs(dl.wingmen or {}) do
            if peer.id==hsd.dlinkInspect then
                detail="DL "..clean(peer.label,18)..(peer.tx and "  TX ON" or "  STBY")
            end
        end
        local header=meta.."|"..clean(detail,49).."|"..table.concat(markers,";").."|"..
            table.concat(labels,";").."|"
        -- Keep the HSD selectable on a dense EMIT feed. Drop only whole,
        -- lower-priority strokes at the end of the bounded display packet.
        local limit=math.floor((budget-#header)/12)
        if limit<0 then return "WAIT" end
        return header..table.concat(segments,"",1,math.min(limit,#segments))
    end
    local function shutdown()
        outcome,receiverStatus=nil,nil
        jetRequest,jetResult,jetUntil=nil,nil,nil
        hsd.mfdUntil=nil
        mapIds,previousPlot={},nil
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
        log.write("GrowlerMFD",log.INFO,"EW panel r24 ESM sync ready")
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
            if t.name==hsd.emitter and type(t.track)=="table" then
                local id=t.track.id
                if type(id)=="string" and id:match("^T%d+$") then return id end
            end
        end
        return nil
    end
    -- Only the native hook sees the emitter name. The relay and mission
    -- independently resolve and validate one fresh estimate at dispatch.
    local function jetReady()
        if hsd.jetBusy then return hsd.jetCancelPending and "STOPPING" or "BUSY" end
        if hsd.jetMode then return "EXIT PANEL JET MODE" end
        if not state.waypointExport or state.waypointEstimateVersion~=1 or hsd.jetAvailable~=true then
            return "JET EXPORT OFFLINE"
        end
        local track=inspected()
        if not track then return "SELECT TRACK" end
        for i,t in ipairs(targets) do
            if i>100 then break end
            if t.name==hsd.emitter then
                if not visible(t) then return "CHECK EMIT FILTERS" end
                local tr=t.track
                if not tr.northM or not tr.latitude or not tr.longitude or (tr.quality or 0)<2 then
                    return "NEED Q2 LOCATION"
                end
                if (tr.age or 999)>15 then return "STALE TRACK" end
                return "READY"
            end
        end
        return "SELECT TRACK"
    end
    local function jetControl(field,pick)
        if field==48 then
            if not hsd.jetBusy or hsd.jetCancelPending then return end
            send("jet_cancel")
            hsd.jetCancelPending=true
            report("JET cancel requested")
        else
            local why=jetReady()
            if why~="READY" or pick==0 or ids[hsd.emitter]~=pick then
                report("JET rejected eligibility="..why)
                return
            end
            hsd.jetStart=51+field-40
            send("jet_send","",{hsd.emitter})
            hsd.jetBusy,hsd.jetRequest=true,sequence
            hsd.jetCancelPending,hsd.jetMessage=false,"Preparing waypoint transfer..."
            jetRequest,jetStarted=sequence,false
            report("JET dispatch track="..inspected().." slot="..hsd.jetStart)
        end
        render()
    end
    local function jetStatus(now)
        if hsd.jetBusy then
            -- Do not mistake an old completion message for a dropped send.
            if jetRequest and lastAccepted>=jetRequest then jetStarted=true end
            return jetReady()
        end
        if jetRequest then
            local msg=hsd.jetMessage or ""
            jetResult=jetStarted and msg:match("^ENTERED") and "ENTERED / VERIFY IN JET" or "STOPPED / CHECK JET"
            report("JET result="..jetResult.." slot="..hsd.jetStart)
            jetUntil,jetRequest=now+6,nil
        end
        if jetUntil and now<jetUntil then return jetResult end
        return jetReady()
    end
    local function watchKey(e)
        local ids={}
        for _,id in ipairs(e.watchIds or {}) do ids[#ids+1]=id end
        table.sort(ids)
        return table.concat(ids,",")
    end
    -- One list and one ticket for both DDIs. Bind pod order and assignments,
    -- but let temperature and live channel reports change between clicks.
    local function podData(identity)
        if not jamming or state.jammingVersion~=1 or state.jammingTransportVersion~=1 then return "-" end
        local cards={}
        for i,p in ipairs(state.jammingPods or {}) do
            if i>3 then break end
            local fields={p.id,p.type,p.role,p.mode,p.band,p.power,tostring(p.capacity)}
            if not identity then fields[7]=string.format("%.0f",tonumber(p.heat) or 0) end
            for n=1,2 do
                local ch=(p.channels or {})[n] or {}
                local id=ch[1] or ""
                local text=id~="" and id or p.role=="PROTECT" and "AUTO" or "EMPTY"
                if not identity then
                    text=text.." "..clean(ch[3] or "STANDBY",16)
                    fields[10+n]=clean(ch[4],1)
                end
                fields[7+n]=n>p.capacity and "N/A" or text
            end
            fields[10]=identity and tostring(state.xmit) or
                ((tonumber(state.lockoutSeconds) or 0)>0 and "LOCK "..math.ceil(state.lockoutSeconds) or clean(p.state or "READY",16))
            cards[i]=table.concat(fields,",")
        end
        return #cards>0 and table.concat(cards,";") or "-"
    end
    -- Recall is inspection only. The ticket binds pod order, capacity and IDs.
    local function recall(index)
        if index<1 or index>6 or hsd.jetMode then return 2 end
        local pod=(state.jammingPods or {})[math.ceil(index/2)]
        local slot=(index-1)%2+1
        if not pod or pod.role~="ATTACK" or slot>pod.capacity then return 2 end
        local id=((pod.channels or {})[slot] or {})[1]
        if not id or not id:match("^T%d+$") then return 8 end
        for i,t in ipairs(targets or {}) do
            if i>100 then break end
            if t.track and t.track.id==id then
                hsd.emitter,hsd.focus,hsd.dlinkInspect=t.name,t.name,nil
                report("MON recall "..pod.id.." CH"..slot.." "..id)
                return 4
            end
        end
        return 12
    end
    local function signature(e,settings,mode,goal)
        return settings.."/"..tostring(mode).."/"..goal.."/"..watchKey(e).."/"..tostring(inspected())
            .."/"..podData(true).."/"..tostring(e.eventEpoch)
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
    local function operate(job,index,now)
        if not jamming or not jamming.editable() or index<1 or index>3 then return 2 end
        if jamming.pending or jamming.popup then return 2 end
        local pod=(state.jammingPods or {})[index]
        if not pod then return 2 end
        job.pod=pod.id
        local f=job.field
        if f==35 then
            if state.xmit then return 2 end
            return dispatch(job,"xmit","ON",now)
        end
        if f<=34 then
            local key=({"role","mode","band","power"})[f-30]
            local choices=({{"ATTACK","PROTECT"},{"BARRAGE","DECEPTION"},
                            jamming.bands[pod.type],{"LOW","NORM","HIGH"}})[f-30]
            if not choices or (f==31 and pod.mode~="DECEPTION") then return 2 end
            local v=cycle(choices,pod[key])
            if not jamming.allowed(pod,"pod_"..key,v) then return 2 end
            job.key=key
            return dispatch(job,"pod_"..key,pod.id..":"..v,now)
        end
        local slot=(f-36)%2+1
        if state.podAssignmentVersion~=1 or state.podAssignmentTransportVersion~=1
            or pod.role~="ATTACK" or slot>pod.capacity then return 2 end
        local id="NONE"
        if f<38 then
            id=inspected()
            if not id then return 8 end
            local target
            for _,t in ipairs(targets) do if t.name==hsd.emitter then target=t; break end end
            if not target then return 8 end
            local reason=jamming.reason(pod,target,slot)
            if reason then
                report("OPER blocked "..reason)
                return reason:match("^IN ") and 9 or reason:match("^BAND") and 11
                    or reason=="STALE" and 12 or reason=="QUALITY REQUIRED" and 13 or 2
            end
        end
        job.slot=slot
        local ch=(pod.channels or {})[slot] or {}
        if (ch[1] or "")==(id=="NONE" and "" or id) then return 4 end
        local result=dispatch(job,"pod_target",pod.id..":"..slot..":"..id,now)
        if result==1 then
            jamming.pending={pod=pod.id,slot=slot,track=id,time=now,identity=jamming.identity(pod)}
        end
        return result
    end
    local function confirmed(job,e)
        if job.action=="xmit" then return (state.xmit and "ON" or "OFF")==job.want end
        if not job.pod then return current(e,job.field)==job.want end
        local p=jamming.pod(job.pod)
        if not p then return false end
        if job.slot then
            local id=((p.channels or {})[job.slot] or {})[1] or ""
            return p.id..":"..job.slot..":"..(id=="" and "NONE" or id)==job.want
        end
        return p.id..":"..p[job.key]==job.want
    end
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
    local function handle(now,ip,port,id,proof,field,pick,onMap)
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
        if rebound and context then hsd.emitter,hsd.focus=nil,nil end
        local identity=signature(esm,settings,mode,goal)
        local changed=rebound or owner~=port
        if changed then jetRequest,jetResult,jetUntil=nil,nil,nil end
        local cancelable=hsd.jetBusy and not hsd.jetCancelPending and code>1
        if changed or code==1 then outcome=nil end
        local sim=esm.testReceiver
        local status=code==1 and "offline" or string.format("partners=%s sharing=%s sim=%s slots=%s",
            tostring(esm.available),tostring(esm.sharing),sim and tostring(sim.live) or "absent",tostring(esm.tdoaUsed))
        if changed or status~=receiverStatus then report("TDOA "..status); receiverStatus=status end
        if changed or snapshot~=identity or not (writable or cancelable) then ticket=0 end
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
            elseif lastAccepted>pending.after and confirmed(pending,esm) then result=4
            else result=1 end
            if result~=1 then
                report("field="..pending.field.." result="..result.." live="..settings)
                if outcome then outcome.result,outcome.at=result,now end
                pending=nil
            end
        end
        if changed or code==1 then mapIds={} end
        if onMap~=(hsd.mfdUntil~=nil) then report("HSD feed="..tostring(onMap)) end
        hsd.mfdUntil=onMap and now+1.25 or nil
        local inspect
        -- A scheduled poll can overtake a command reply in the cockpit.
        -- Recover its result with fresh state, never replay a SET or ticket.
        if field==0 then
            if result==0 and outcome and proof==outcome.id and now>=outcome.at and now-outcome.at<6 then
                result=outcome.result
                report("recovered request="..string.format("%.0f",proof).." result="..result)
            end
        elseif field>=40 and field<=48 then
            local allowed=field==48 and cancelable or field<48 and writable
            if allowed and not pending and proof~=0 and proof==ticket and id>high then
                high,ticket=id,0
                jetControl(field,pick)
            else
                report("JET blocked stale or unavailable field="..field)
            end
        elseif field>=21 and field<=30 then
            if onMap and writable and not pending and proof~=0 and proof==ticket and id>high then
                high,ticket=id,0
                mapControl(field,pick)
                report("HSD control="..field.." pick="..pick)
            end
        elseif field==6 then
            if writable and not pending and proof~=0 and proof==ticket and id>high and not hsd.jetMode then
                inspect,high,ticket=pick,id,0
            else
                report("inspection blocked")
            end
        else
            local remember=not changed and code>1 and not pending and (not outcome or id>outcome.id)
            if not writable or pending or proof==0 or proof~=ticket or id<=high then
                result=pending and 1 or 2
                report("blocked field="..field.." stale, busy or unavailable")
            else
                ticket,high=0,id
                if field==50 then result=recall(pick)
                elseif field==49 then
                    -- A STOP request can never start transmission.
                    result=state.xmit and dispatch({field=field},"xmit","OFF",now) or 2
                elseif field>=31 then result=operate({field=field},pick,now)
                else result=request(esm,field,pick,now) end
                report("field="..field.." result="..result.." live="..settings)
            end
            if remember then outcome={id=id,result=result,at=now} end
        end
        if (writable or cancelable) and not pending and ticket==0 then
            generation=math.max(generation+1,math.floor(now*1000))
            ticket=generation
        end
        stage="reply"
        local list=contacts(code>1,changed,inspect)
        if inspect or field==18 or field==19 or field==21 or field==50 then
            settings=table.concat(values(esm),",")
            snapshot=signature(esm,settings,mode,goal)
        end
        local cards=code>1 and podData(false) or "-"
        list=list.."!"..cards.."~"..(code>1 and jetStatus(now) or "NO LINK")
        if onMap then
            local ok,data=pcall(function()
                if code==1 or hsd.jetBusy then return "WAIT" end
                return plot(now,7899-#list)
            end)
            if not ok then
                if previousPlot~="ERROR" then report("HSD scene failed"); previousPlot="ERROR" end
                data="WAIT"
            end
            if #list+#data<7900 then list=list.."#"..data else list=list.."#WAIT" end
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
        if not running then ticket,pending,outcome=0,nil,nil; return end
        local now=socket.gettime()
        if now<nextPoll then return end
        nextPoll=now+0.1
        if not attempted then start() end
        if not server then return end
        for _=1,4 do
            local raw,ip,port=server:receivefrom(120)
            if not raw then break end
            local token,id,proof,field,pick,onMap=raw:match("^([a-f0-9]+) (%d+) (%d+) (%d%d?) (%d+) ([01])$")
            if ip=="127.0.0.1" and token==secret and #id==13 and #proof<=13 and #pick<=9 and tonumber(field)<=50
               and math.abs(now-tonumber(id)/1000)<1 then
                handle(now,ip,port,tonumber(id),tonumber(proof),tonumber(field),tonumber(pick),onMap=="1")
            end
        end
    end
    local frame,stop=hook.onSimulationFrame,hook.onSimulationStop
    function hook.onSimulationFrame(...)
        frame(...)
        if not pcall(respond) then
            shutdown()
            log.write("GrowlerMFD",log.INFO,"EW panel r24 link unavailable stage="..stage)
        end
    end
    function hook.onSimulationStop(...)
        shutdown()
        attempted, replied=false, false
        return stop(...)
    end
end
