-- EA-18G left HSI and right radar hosts share native CJS priority.
local function trace(message)
    if type(log) == "table" and type(log.write) == "function" and
       pcall(log.write, "GrowlerMFD", log.INFO, message) then return end
    if type(print) == "function" then pcall(print, "GrowlerMFD " .. message) end
end

local enabled = get_param_handle("GRW_L_TEST_ENABLED")
local indices = {}
for _, name in ipairs({"LMDI", "RMDI", "AMPCD", "HUD"}) do
    indices[name] = get_param_handle(name .. "_INDICATOR_INDEX")
end
local active, watching, ticks, previous, lastArgs
make_default_activity(0.1)
need_to_be_closed = false
trace("device.load revision=24 host=HSI/RDR input=ESM/JAM/MON/HSD period=0.1")

-- The panel owns command dispatch. Only confirmed snapshots drive the boxes.
local status = get_param_handle("GRW_EW_STATUS")
local udp, clock, key, seq, last, value, stage
local mode=get_param_handle("GRW_ESM_MODE")
local goal=get_param_handle("GRW_ESM_GOAL")
local feedback=get_param_handle("GRW_ESM_FEEDBACK")
local ticket, pending, untilTime, refresh
local function message(n)
    if feedback:get()~=n then trace("ESM feedback="..n) end
    feedback:set(n)
end
local function display(code,objective)
    if value~=code or goal:get()~=objective then
        trace("EW status="..code.." goal="..objective)
        status:set(code)
        value=code
        mode:set(math.floor(code/2))
        goal:set(objective)
    end
end
local rightPage=get_param_handle("GRW_R_MAP_OPEN")
local rightOpen,rightMisses,rightAssigned=false,0,false
local ESM,EMIT,DATA,JAM,MON=0,1,2,3,4
local emit=get_param_handle("GRW_EMIT_OPEN")
local row=get_param_handle("GRW_EMIT_ROW")
local selectedRow=get_param_handle("GRW_EMIT_SELECTED")
local lines={}
for i=1,17 do lines[i]=get_param_handle("GRW_EMIT_LINE"..i) end
local rows,position,selected={},1,"0"
local filterCursor=get_param_handle("GRW_FILTER_CURSOR")
local setupValues,returnPage,clearUntil,shareUntil={},ESM,0,0
local oper={cards={},index=1,monitor={},first=1}
local target={}
local left={handles={},values={},buttons={},controls={}}
local function show(key,v)
    if left.values[key]==v then return end
    local h=left.handles[key] or get_param_handle("GRW_"..key)
    left.handles[key],left.values[key]=h,v
    h:set(v)
end
local function transmitting()
    return value and value>1 and value%2==1
end
local jet={slot=51,status="NO LINK",info=get_param_handle("GRW_JET_INFO")}
function jet.display()
    local msg=jet.status
    if jet.arm then msg="OVERWRITE WPT "..jet.slot.."  PRESS CONFIRM"
    elseif jet.wait then msg="REQUESTED / HANDS OFF DDI UFC"
    elseif msg=="BUSY" then msg="TRANSFER / HANDS OFF DDI UFC"
    elseif msg=="STOPPING" then msg="CANCELLING / WAIT"
    elseif msg=="READY" then msg="SEND SEL TO WPT "..jet.slot end
    jet.info:set(msg)
end
function jet.update(status)
    if jet.status~=status then trace("EMIT jet="..status) end
    jet.status=status
    local busy=status=="BUSY" or status=="STOPPING"
    if emit:get()==EMIT then
        if busy then filterCursor:set(5)
        elseif jet.busy then filterCursor:set(0) end
    end
    jet.busy=busy
    if jet.arm and (status~="READY" or jet.arm.pick~=selected or jet.arm.ticket~=ticket) then
        jet.arm=nil
    end
    if jet.wait and status~="BUSY" and status~="STOPPING" and status~="NO LINK" then
        if status=="READY" then jet.status="NOT CONFIRMED / CHECK JET" end
    end
    jet.wait=nil
    jet.display()
end
local function disarm()
    if jet.arm then jet.arm=nil; jet.display() end
    if shareUntil>0 and feedback:get()==10 then message(0); untilTime=0 end
    clearUntil,shareUntil=0,0
end
local normal={JAMMED=true,REACQ=true,SUPPRESSING=true,READY=true,STANDBY=true}
function oper.update(raw)
    local cards,monitor={},{}
    local old=oper.cards[oper.index]
    local index
    oper.rebuild,oper.held,oper.alerts=nil,nil,0
    for part in (raw or ""):gmatch("[^;]+") do
        if #cards==3 then break end
        local c={}
        for word in part:gmatch("[^,]+") do c[#c+1]=word end
        if #c==12 then
            local card={id=c[1],kind=c[2]:gsub("_"," "),role=c[3],method=c[4],
                band=c[5]:gsub("_","/"),power=c[6],heat=c[7],state=c[10],channels={}}
            cards[#cards+1]=card
            if old and old.id==card.id then index=#cards end
            for slot=1,2 do
                local id,state=c[7+slot]:match("^(%S+) (.+)$")
                if id then
                    local automatic=card.role=="PROTECT"
                    local ch={id=id,state=state,quality=c[10+slot],pod=card,slot=slot,
                        pick=(#cards-1)*2+slot,assigned=not automatic and id~="EMPTY"}
                    card.channels[slot]=ch
                    if ch.assigned or automatic then
                        monitor[#monitor+1]=ch
                        if ch.assigned and id==target.track then oper.held=card.id.." CH"..slot end
                        -- REACQ is an expected window even when a fresh fix is unavailable.
                        ch.rebuild=ch.assigned and state:match("^Q%d REQUIRED$")~=nil
                        ch.alert=state=="COOLING" or state=="TARGET LOST" or
                            (transmitting() and ch.assigned and not normal[state])
                        if ch.alert then oper.alerts=oper.alerts+1 end
                        if ch.rebuild and not oper.rebuild then oper.rebuild=ch end
                    end
                end
            end
        end
    end
    if emit:get()==JAM and old and clearUntil>0 then
        local new=cards[index]
        if not new or old.kind~=new.kind or old.role~=new.role or old.method~=new.method or old.band~=new.band then
            disarm()
        else
            for i=1,2 do
                if (old.channels[i] or {}).id~=(new.channels[i] or {}).id then disarm() end
            end
        end
    end
    oper.cards,oper.index,oper.monitor=cards,index or 1,monitor
    if oper.first>#monitor then oper.first=1 end
end
local function setupUpdate(data)
    local v={}
    for part in data:gmatch("[^,]+") do
        if not part:match("^[A-Z0-9%-]+$") or #part>9 then return false end
        v[#v+1]=part
    end
    if #v~=10 then return false end
    if table.concat(setupValues,",")~=data then
        if #setupValues>0 then trace("ESM setup="..data) end
        disarm()
    end
    setupValues=v
    for i=1,8 do lines[7+i]:set(v[i]) end
    lines[16]:set(v[9].." NM")
    lines[17]:set(v[10].." / 8")
    return true
end
local function resetSetup()
    setupUpdate("-,-,-,-,-,-,-,-,-,0")
    filterCursor:set(0)
    returnPage=ESM
    disarm()
end
local function drawList()
    local first=position-(position-1)%3
    lines[7]:set(#rows>0 and string.format("%d / %d    %d CONTACTS",math.ceil(position/3),math.ceil(#rows/3),#rows)
                 or (value and value>1 and "NO CONTACTS" or "NO DATA"))
    selectedRow:set(0)
    row:set(#rows>0 and position-first+1 or 0)
    for i=1,3 do
        local item=rows[first+i-1]
        lines[2*i-1]:set(item and item.label or " ")
        lines[2*i]:set(item and item.detail or " ")
        if item and item.id==selected then selectedRow:set(i) end
    end
end
local function listUpdate(data)
    local old=rows[position] and rows[position].id
    local incoming={}
    local pick,body,label,track,q,band,peers,minQ=data:match(
        "^(%d+)|(.*)&([A-Z0-9 /%-]+),([A-Z0-9%-]+),([0-5%-]),([A-Z0-9 /%-]+),([%d%-]+),([0-5])$")
    if not pick or #label>16 or #track>9 or #band>8 then return false end
    for part in body:gmatch("[^|]+") do
        local id,label,detail=part:match("^(%d+):([A-Z0-9 /%-]*):([A-Z0-9 .%-]+)$")
        if not id or #label>16 or #detail>26 or #incoming>=100 then return false end
        incoming[#incoming+1]={id=id,label=label,detail=detail}
    end
    if pick~=selected or #incoming~=#rows then trace("EMIT count="..#incoming.." selected="..pick) end
    if pick~=selected or target.track~=track then disarm() end
    target={label=label,track=track,q=q,band=band,peers=peers,minQ=minQ}
    rows,selected=incoming,pick
    position=math.max(1,math.min(position,#rows))
    for i,item in ipairs(rows) do if item.id==old then position=i end end
    drawList()
    return true
end
-- HSD uses display coordinates only. All projection and track eligibility
-- stay in the native tactical plugin. Lazily bind the fixed drawing pool.
local plot={markers={},x=0,y=0,handles={},previous=nil}
local function put(name,v)
    local h=plot.handles[name]
    if not h then h=get_param_handle("GRW_MAP_"..name); plot.handles[name]=h end
    h:set(v)
end
local function resetPlot()
    plot.markers,plot.previous={},nil
    put("LIVE",0)
    put("COUNT",0)
    put("STROKES",0)
    put("TITLE","HSD   /   WAIT")
    put("STATUS","WAITING FOR MAP")
    put("DETAIL"," ")
    put("DL","DL")
    put("GUIDE","GUIDE")
    put("VIEW","VIEW")
    put("DCL","DCL")
    put("EXP","EXP")
end
local function slew(dx,dy)
    plot.x=math.max(-395,math.min(395,plot.x+dx))
    plot.y=math.max(-382,math.min(382,plot.y+dy))
    put("CX",plot.x); put("CY",plot.y)
end
local function renderPlot(raw)
    if not raw or raw=="WAIT" then resetPlot(); return end
    if raw==plot.previous then return end
    local meta,detail,markers,labels,strokes=raw:match("^([^|]+)|([A-Z0-9 /%.%-]+)|([^|]*)|([^|]*)|(%d*)$")
    if not meta or #strokes>2040 or #strokes%12~=0 then resetPlot(); return end
    local range,forward,dcl,dl,guide,expand,hdg,outside=meta:match("^([%d%.]+),([01]),(%u+),(%u+),([01]),([01]),(%d+),([01])$")
    if not range then resetPlot(); return end
    local offset=forward=="1" and expand=="0"
    local scale=offset and 1.48 or 1.74
    local cy,radius=offset and -179.08 or 0,offset and 384.8 or 370.62
    local function xy(x,y)
        x,y=(x-310)*scale,(231-y)*scale
        local edge=math.max(1,math.abs(x)/390,math.abs(y)/375)
        return x/edge,y/edge
    end
    local items={}
    for part in markers:gmatch("[^;]+") do
        local id,x,y,flag,label=part:match("^(%d+),(%d+),(%d+),([012]),([A-Z0-9> /%.%-]+)$")
        if not id or #items>=12 or tonumber(x)>620 or tonumber(y)>462 then resetPlot(); return end
        x,y=xy(x,y)
        local i=#items+1
        items[i]={id=tonumber(id),x=x,y=y,selected=flag=="2"}
        put("PX"..i,x); put("PY"..i,y)
        put("FLAG"..i,tonumber(flag)); put("ID"..i,label)
    end
    -- Panel click targets can be just 30 pixels apart. Keep a cross at
    -- the original projected marker and give its DDI text a separate row.
    for i,m in ipairs(items) do
        local x=math.max(-325,math.min(325,m.x))
        local fallback
        for _,dy in ipairs({29,-29,66,-66,103,-103}) do
            local y=m.y+dy
            local free=math.abs(y)<=365
            for _,other in ipairs(items) do
                if math.abs(other.x-x)<42 and math.abs(other.y-y)<24 then free=false end
                if other.ly and math.abs(other.lx-x)<76 and math.abs(other.ly-y)<36 then free=false end
            end
            if free then
                fallback=fallback or y
                local distance=math.sqrt(x*x+(y-cy)^2)
                if math.abs(distance-radius)>26 and math.abs(distance-radius/2)>26 then
                    m.ly=y
                    break
                end
            end
        end
        m.lx,m.ly=x,m.ly or fallback or m.y
        put("X"..i,m.lx); put("Y"..i,m.ly)
    end
    local count=0
    for part in labels:gmatch("[^;]+") do
        local x,y,label=part:match("^(%d+),(%d+),([A-Z0-9 /%.%-]+)$")
        if not x or count>=10 then resetPlot(); return end
        x,y=xy(x,y)
        if label:match("^[NSEW]$") then
            local angle=math.atan2(y-cy,x)
            x,y=(radius-23)*math.cos(angle),cy+(radius-23)*math.sin(angle)
        end
        count=count+1
        local friend=label:sub(1,2)=="F/"
        if friend then x=math.max(-315,math.min(315,x)); y=math.max(-350,math.min(350,y)) end
        put("FRIEND"..count,friend and 1 or 0)
        put("TX"..count,x); put("TY"..count,y); put("TAG"..count,label)
    end
    put("TAGS",count)
    local n=0
    for ax,ay,bx,by in strokes:gmatch("(%d%d%d)(%d%d%d)(%d%d%d)(%d%d%d)") do
        local x,y=xy(ax,ay)
        local u,v=xy(bx,by)
        local dx,dy=u-x,v-y
        local length=math.sqrt(dx*dx+dy*dy)
        if length>1 then
            local angle=math.atan2(-dx,dy)
            local count=math.max(1,math.ceil(length/12))
            for j=1,count do
                if n>=220 then break end
                local fraction=count==1 and .5 or (6+(j-1)*(length-12)/(count-1))/length
                local px,py=x+dx*fraction,y+dy*fraction
                if math.abs(px)<395 and math.abs(py)<380 then
                    n=n+1
                    put("LX"..n,px); put("LY"..n,py); put("LA"..n,angle)
                end
            end
        end
        if n>=220 then break end
    end
    if #items~=#plot.markers or not plot.previous then
        trace("HSD display contacts="..#items.." strokes="..n.." range="..range)
        for i,m in ipairs(items) do
            trace(string.format("HSD marker=%d id=%d x=%.1f y=%.1f",i,m.id,m.x,m.y))
        end
    end
    plot.markers,plot.previous=items,raw
    put("COUNT",#items); put("STROKES",n)
    put("TITLE","HSD  "..range.." NM   HDG "..string.format("%03d",tonumber(hdg)))
    put("STATUS",outside=="1" and "OWN OUTSIDE EXPAND" or
        (#items.." TRACKS   "..(expand=="1" and "EXP X4" or forward=="1" and "HDG UP" or "NORTH UP")))
    put("DETAIL",detail:sub(1,48))
    put("DL",dl); put("GUIDE",guide=="1" and "G ON" or "G OFF")
    put("VIEW",forward=="1" and "DCNTR" or "N UP")
    put("DCL",dcl); put("EXP",expand=="1" and "RTN" or "EXP")
    put("OFFSET",offset and 1 or 0)
    put("LIVE",1)
end
local function close()
    if udp then pcall(udp.close,udp) end
    udp,last,key,ticket,pending,untilTime,refresh=nil,nil,nil,0,nil,0,false
    display(0,0)
    listUpdate("0|&-,-,-,-,-,3")
    oper.update()
    resetPlot()
    resetSetup()
    jet.update("NO LINK")
    feedback:set(6)
end
local function connect()
    stage="config"
    local port, token = 0, "GRW_EW_CONFIG"
    key = token
    assert(#key==64 and port>=49152 and port<=65535)
    stage="require"
    local ok, socket=pcall(require,"socket")
    if not ok then socket=require("socket.core") end
    stage="clock"
    clock=assert(socket.gettime)
    seq=math.floor(clock()*1000)
    stage="udp"
    udp=assert(socket.udp())
    assert(udp:settimeout(0))
    stage="peer"
    assert(udp:setpeername("127.0.0.1",port))
    trace("EW sync ready")
end
local function send(now,index,pick)
    seq=math.max(seq+1,math.floor(now*1000))
    -- Poll for the outcome of an outstanding write without dispatching it again.
    local proof=index==0 and (pending and pending.id or 0) or ticket
    return udp:send(string.format("%s %.0f %.0f %d %d %d",key,seq,proof,index,pick or 0,rightOpen and 1 or 0))
end
local function poll()
    if not udp then return end
    local now=clock()
    if (clearUntil>0 and now>clearUntil) or (shareUntil>0 and now>shareUntil) then disarm() end
    if jet.arm and now>=jet.arm.expires then disarm() end
    for _=1,4 do
        local packet=udp:receive(8192)
        if not packet then break end
        local token,id,code,objective,proof,result,setup,list=packet:match("^([a-f0-9]+) (%d+) ([1-7]) ([045]) (%d+) (%d%d?) ([A-Z0-9,%-]+) (.+)$")
        if token==key and #id==13 and #proof<=13 and tonumber(id)==seq and math.abs(now-seq/1000)<1 and setupUpdate(setup) then
            last,ticket,result=now,tonumber(proof),tonumber(result)
            display(tonumber(code),tonumber(objective))
            local contacts,geometry=list:match("^([^#]+)#(.+)$")
            local payload,jetState=(contacts or list):match("^([^~]+)~([A-Z0-9 /]+)$")
            local rows,pods=(payload or contacts or list):match("^([^!]+)!(.+)$")
            if not listUpdate(rows or contacts or list) then
                -- Drop an incomplete snapshot without losing the polling socket.
                ticket,last=0,now-2
                break
            end
            oper.update(pods)
            jet.update(jetState or "NO LINK")
            if rightOpen then renderPlot(geometry) end
            if pending and result==1 then pending.deadline=now+6 end
            if pending and result==0 then
                -- An unacknowledged datagram may have been lost. Only poll.
                result=1
            elseif pending and result~=1 then
                trace("ESM response field="..pending.index.." result="..result)
                if result==4 and emit:get()==JAM and pending.index==35 and transmitting() then
                    left.switch(MON)
                end
                if result==4 and pending.rebuild and emit:get()==MON then left.switch(ESM) end
                pending=nil
            end
            if (result>=2 and result<=4) or result>=7 then untilTime=now+1.5 end
            if result~=0 or now>=untilTime then message(result) end
            break
        end
    end
    if pending and (now>=pending.deadline or now<pending.deadline-6) then
        trace("ESM timeout field="..pending.index.." refresh only")
        pending,ticket,refresh,untilTime=nil,0,true,now+1.5
        message(3)
    end
    if last and (now-last>1.5 or now<last) then
        ticket,last,untilTime=0,nil,0
        display(0,0)
        listUpdate("0|&-,-,-,-,-,3")
        oper.update()
        resetPlot()
        resetSetup()
        jet.update("NO LINK")
        message(6)
    end
    if refresh or ticks%4==1 or (rightOpen and ticks%4==3) then
        refresh=false
        local sent=send(now,0)
        if not last and (ticks==1 or ticks%300==1) then
            trace("EW poll sent="..tostring(sent~=nil).." awaiting valid reply")
        end
    end
end

local page=get_param_handle("GRW_ESM_OPEN")
local priority=get_param_handle("GRW_ESM_PRIORITY")
local open, assigned, field, misses
local owners, axes, warnings = {}, {}, {}
local function focus(pb)
    field=pb
    show("LEFT_CURSOR",emit:get()==EMIT and 0 or pb)
end

function post_initialize()
    local ok, model = pcall(get_aircraft_type)
    active = ok and model == "EA-18G"
    watching, ticks, previous, lastArgs = false, 0, nil, nil
    close()
    if active and not pcall(connect) then
        close()
        trace("EW unavailable stage="..stage)
    end
    open,assigned,misses=false,false,0
    rightOpen,rightMisses,rightAssigned=false,0,false
    rightPage:set(0)
    oper.first=1
    left.hold=nil
    owners,axes,warnings={},{},{}
    emit:set(ESM)
    page:set(0)
    priority:set(0)
    focus(4)
    show("HSI_ACL",0)
    show("HSI_UPDATE",0)
    left.draw()
    enabled:set(active and 1 or 0)
    trace("routes dispatch="..type(dispatch_action).." GetDevice="..type(GetDevice)..
          " entry=PB1/PB7 exit=PB18 SCS=native sync=panel")
    trace("post_initialize aircraft=" .. (ok and tostring(model) or "unknown") ..
          " enabled=" .. tostring(active) .. " indication_api=" .. type(list_indication) ..
          " argument_api=" .. type(get_cockpit_draw_argument_value))
end

-- Some versions export only text. Missing symbols are inconclusive. Never
-- infer priority from a switch. Require the native assigned-display child.
local function inspect(name)
    local id = indices[name]:get()
    if type(id) ~= "number" or id < 0 or id > 255 or id % 1 ~= 0 then return "bad_index" end
    if type(list_indication) ~= "function" then return "unavailable" end
    local ok, text = pcall(list_indication, id)
    if not ok then return "read_failed" end
    if type(text) ~= "string" or text == "" then return "empty" end
    local function has(marker) return text:find(marker, 1, true) ~= nil end
    if name=="RMDI" and has("GRW_R_READY") then
        local selected=has("GRW_R_PRIORITY")
        local state=selected and "RDR+priority" or "RDR"
        if has("GRW_MAP_HEADER") then
            state=state.."+HSD"
            if has("GRW_MAP_TEXT_ID") then state=state.."+tracks" end
            if has("GRW_MAP_TEXT_TAG") then state=state.."+labels" end
            if has("GRW_MAP_LINE") then state=state.."+strokes" end
        end
        return state,true,selected
    end
    if name == "LMDI" then
        if has("GRW_HSI_READY") or has("GRW_HSI_PRIORITY") then
            local selected=has("GRW_HSI_PRIORITY")
            local state=selected and "HSI+priority" or "HSI"
            if has("TDC_diamond_box") then state=state.."+diamond" end
            local acl=has("ACL_1_")
            show("HSI_ACL",acl and 1 or 0)
            local update=has("UPDT_1_")
            show("HSI_UPDATE",update and 1 or 0)
            local entry=not acl and has("GRW_ESM_ENTRY") and 1
                or acl and not update and has("GRW_EW_ALT") and 7
                or acl and update and has("GRW_EW_HOLD") and "hold"
            if has("GRW_LEFT_TITLE") then
                state=state.."+fullscreen"
                if entry or has("aircraft_Track_UP") or has("HSI_Main_Root_PB_1_5") then
                    state=state.."+stock_visible"
                end
            end
            return state,true,selected,entry
        end
    end
    if name == "HUD" then
        if has("TDC_priority_symbol") then return "dot" end
    elseif has("TDC_diamond_box") then
        return "diamond"
    end
    return "no_marker"
end

-- Model animations can be absent or miss short taps. Log changes only.
local function sample(id)
    local ok, v = pcall(get_cockpit_draw_argument_value, id)
    if not ok or type(v) ~= "number" then return "?" end
    return string.format("%.1f", v)
end

-- IDs pinned by the installer. Preserve input values, including axis tuning.
local originals={[3102]=3021,[3103]=3022,[3104]=3019,[3105]=3020,
                 [3106]=3023,[3107]=3044,[3108]=3043,[3109]=3013}
local function native(code,v)
    local pb=code>=3201 and code<=3220
    local id,cmd=pb and 35 or 13,pb and (3010+code-3200) or originals[code]
    if code>=3401 and code<=3420 then id,cmd=36,3010+code-3400 end
    if not cmd then return end
    local ok,result=false,nil
    if type(dispatch_action)=="function" then
        ok,result=pcall(dispatch_action,id,cmd,v)
    elseif type(GetDevice)=="function" then
        ok,result=pcall(function() return GetDevice(id):performClickableAction(cmd,v) end)
    end
    local sent=ok and result~=false
    if warnings[code]~=sent then
        trace("forward code="..code.." native="..id.."/"..cmd.." requested="..tostring(sent))
        warnings[code]=sent
    end
end

local function transfer(on,right)
    right=right==true
    if assigned==on and rightAssigned==right then return end
    if assigned then disarm() end
    assigned,rightAssigned=on,right
    priority:set(on and not right and 1 or 0)
    trace("TDC owner="..(right and "HSD" or on and "ESM" or "native").." source=TDC_assignedDisplay")
    for code,a in pairs(axes) do
        if on then
            if not a.localInput and a.v~=0 then native(code,0) end
            a.armed=math.abs(a.v)<0.18
        elseif a.v~=0 then native(code,a.v) end
        a.localInput=on
    end
end

local function closeRight(reason)
    rightOpen=false
    rightPage:set(0)
    if rightAssigned then transfer(false) end
    resetPlot()
    refresh=true
    trace("HSD exit reason="..reason.." restore=RDR")
end

function jet.press(pb)
    if pb==14 and not jet.busy then disarm(); return end
    if jet.wait or jet.status=="STOPPING" or (jet.busy and pb~=14) then return end
    if pb==12 then
        disarm()
        jet.slot=jet.slot==58 and 51 or jet.slot+1
        jet.display()
        return
    end
    if not udp or not last or pending or ticket==0 then refresh=true; disarm(); return end
    local now=clock()
    if now<last or now-last>=1 then refresh=true; disarm(); return end
    if pb==15 then
        if selected=="0" or jet.status~="READY" then refresh=true; disarm(); return end
        local arm=jet.arm
        if not arm or now>=arm.expires or arm.pick~=selected or arm.ticket~=ticket then
            jet.arm={pick=selected,ticket=ticket,expires=now+5}
            trace("EMIT jet confirm required slot="..jet.slot.." id="..selected)
            jet.display()
            return
        end
        disarm()
        if rightOpen then closeRight("waypoint upload") end
    end
    local action=pb==14 and 48 or 40+(jet.slot-51)
    local ok,sent=pcall(send,now,action,tonumber(selected))
    ticket=0
    jet.wait=ok and sent~=nil
    trace("EMIT jet field="..action.." sent="..tostring(jet.wait))
    jet.display()
end

local function leave(reason)
    disarm()
    filterCursor:set(0)
    emit:set(ESM)
    page:set(0)
    open=false
    if not rightAssigned then transfer(false) end
    trace("ESM exit reason="..reason.." restore=HSI")
end

local function observe(onHSI,selected)
    local radar,rSelected
    if rightOpen then
        local state
        state,radar,rSelected=inspect("RMDI")
        rightMisses=radar and 0 or rightMisses+1
        if rightMisses>=2 then closeRight("host_lost "..state) end
    end
    if open then
        misses=onHSI and 0 or misses+1
        if misses>=2 then leave("host_lost") end
    end
    local left=open and onHSI==true and selected==true
    local right=rightOpen and radar==true and rSelected==true
    transfer(left~=right,right and not left)
    return radar
end

local modes={"WIDE","BAL","FOCUS"}
local titles={[ESM]="BUILD   /   ESM",[JAM]="ATTACK   /   JAM",[MON]="MAINTAIN   /   MON",
              [DATA]="ESM   /   DATA",[EMIT]="EMIT   /   INSPECT"}
local feedbackText={[0]="LINKED","PENDING","BLOCKED","TIMEOUT","CONFIRMED","READ ONLY","NO LINK",
    "ENABLE FLIGHT","SELECT TRACK","DUPLICATE","OFF CLEARS TDOA  CONFIRM","BAND MISMATCH",
    "STALE TRACK","QUALITY REQUIRED"}

local function control(pb,label)
    left.buttons[pb]=label
    left.controls[#left.controls+1]=pb
end

local function buildView()
    local objective=goal:get()==4 and "Q3" or goal:get()==5 and "Q4" or "--"
    control(4,"F1"); control(2,"F2"); control(12,"TD1"); control(14,"TD2")
    control(20,modes[mode:get()] or "MODE")
    control(17,objective)
    control(19,clearUntil>0 and "ARM" or "CLR")
    local track=target.track
    local tdoa=selected~="0" and (setupValues[3]==track or setupValues[4]==track)
    local q=tonumber(target.q)
    local aim=tdoa and 5 or tonumber(objective:sub(2))
    show("QUALITY","Q"..target.q)
    show("QUALITY_LEVEL",q or 0)
    show("OBJECTIVE",(tdoa and "TDOA Q5" or "GOAL "..objective))
    show("GOAL_LEVEL",aim or 0)
    local hint=selected=="0" and "INSPECT ON HSD" or not q and "WAIT FOR TRACK"
        or aim and (q>=aim and "GOAL MET" or "BUILD TRACK") or "WAIT"
    show("BUILD_HINT",hint)
    show("BUILD_STATUS",clearUntil>0 and "CLEAR / SELECT SLOT" or
        oper.held and (oper.held.." HELD") or "TDOA PARTNERS  "..target.peers)
end

local function jamView()
    local card=oper.cards[oper.index]
    local hint="CHECK POD LINK"
    local title,method,band,info="NO POD"," "," "," "
    local channels={" "," "}
    if card then
        local attack=card.role=="ATTACK"
        local barrage=card.method=="BARRAGE"
        control(4,"POD")
        if attack then control(3,"BAND"); control(2,"MODE") end
        if not barrage then control(12,"ROLE") end
        if barrage then control(14,"PWR") end
        local occupied=false
        for slot,ch in ipairs(card.channels) do
            if attack then control(slot==1 and 20 or 17,"CH"..slot) end
            if ch.assigned then occupied=true end
            local label=attack and ch.id or "AUTO"
            channels[slot]="CH"..slot.."   "..label..(label=="EMPTY" and "" or "   "..ch.state)
        end
        if occupied then control(19,clearUntil>0 and "ARM" or "CLR") end
        title=card.id.."   "..card.kind.."   "..oper.index.."/"..#oper.cards
        method=card.role.."   "..card.method
        band=card.band.." BAND   "..(barrage and card.power.." PWR" or "FIXED PWR")
        info="HEAT "..card.heat.."%   "..card.state
        local minQ=barrage and target.minQ or "4"
        hint=not attack and "AUTOMATIC PROTECTION" or clearUntil>0 and "CLEAR / SELECT CHANNEL"
            or selected=="0" and "INSPECT ON HSD" or oper.held and (oper.held.." ASSIGNED")
            or target.band~="-" and target.band~=card.band and "CHECK BAND"
            or (tonumber(target.q) or 0)<tonumber(minQ) and ("Q"..minQ.." REQUIRED")
            or "SELECT CHANNEL"
    end
    show("POD_TITLE",title)
    show("POD_METHOD",method)
    show("POD_BAND",band)
    show("POD_STATE",info)
    show("POD_HINT",hint)
    for i=1,2 do show("CHANNEL"..i,channels[i]) end
end

local function monitorView()
    local count=#oper.monitor
    for i=1,3 do
        local ch=oper.monitor[oper.first+i-1]
        local line,detail=" "," "
        if ch then
            local id=ch.assigned and ch.id or "AUTO"
            if ch.assigned then control(5-i,"SEL") end
            line=ch.pod.id.." CH"..ch.slot.."   "..id.."   "..ch.pod.heat.."% HEAT"
            local prefix=ch.assigned and ("Q"..ch.quality) or "PROTECT"
            detail=prefix.."   "..ch.state
        end
        show("MON_LINE"..i,line)
        show("MON_DETAIL"..i,detail)
        show("MON_ALERT"..i,ch and ch.alert and 1 or 0)
    end
    local hint=count==0 and "NO ACTIVE CHANNELS" or oper.alerts>0 and (oper.alerts.." CHECK") or "NORMAL"
    if oper.rebuild then
        control(19,"ESM")
        hint=oper.rebuild.id.."  REBUILD / PB19"
    end
    if count>3 then
        control(20,oper.first==1 and "NEXT" or "PREV")
        hint=hint.."   "..(oper.first==1 and "1/2" or "2/2")
    end
    show("MON_HINT",hint)
end

-- One set of available controls drives both bezel labels and left HOTAS.
function left.draw()
    local view=emit:get()
    left.buttons,left.controls={},{}
    local title=titles[view]
    if view==ESM then buildView()
    elseif view==JAM then
        jamView()
        if (oper.cards[oper.index] or {}).role=="PROTECT" then title="PROTECT   /   JAM" end
    elseif view==MON then monitorView()
    elseif view==DATA then
        control(4,"TYPE"); control(3,"SECT"); control(2,"SHR")
        control(12,"WATCH"); control(14,"FILT"); control(15,"RNG")
        control(17,"SYNC")
    elseif view==EMIT then
        control(7,"PREV"); control(9,"NEXT")
        for i=1,3 do if rows[position-(position-1)%3+i-1] then control(5-i,"SEL") end end
        control(20,setupValues[8]); control(19,setupValues[9].." NM")
        control(12,"WPT "..jet.slot); control(14,"CANCEL")
        control(15,jet.arm and "CONFIRM" or "SEND F18")
        control(17,"SYNC")
    end
    if filterCursor:get()==6 and not transmitting() then filterCursor:set(0) end
    if transmitting() then control(13,"STOP")
    elseif view==JAM and #oper.cards>0 then control(13,"TX") end
    if view~=EMIT then
        control(7,"ESM"); control(8,"JAM"); control(9,"MON")
    end
    control(10,"DATA")
    control(16,(view==EMIT or view==DATA) and "RTN" or "EMIT")
    control(6,"HSD")
    local locked=view==EMIT and (jet.busy or jet.wait)
    show("TRANSFER_LOCK",locked and 1 or 0)
    if locked then
        left.buttons={[14]="CANCEL"}
        title="WAYPOINT TRANSFER"
    elseif view~=EMIT and not left.buttons[field] then
        -- Never default TDC depress to aircraft STOP on an empty monitor.
        focus(left.controls[1]==13 and 8 or left.controls[1])
    end
    for pb=1,20 do show("PB"..pb,left.buttons[pb] or " ") end
    show("LEFT_TITLE",title)
    show("LEFT_TX",transmitting() and "TX ON" or value>1 and "TX OFF" or "TX --")
    show("LEFT_FEEDBACK",locked and "INPUT LOCKED" or feedbackText[feedback:get()] or "WAIT")
    show("LEFT_SEL",selected=="0" and "SEL  NONE" or
        target.track.."  "..target.label.."  Q"..target.q.."  "..target.band)
end

function left.switch(view)
    disarm()
    filterCursor:set(view==EMIT and jet.busy and 5 or 0)
    if view~=DATA and view~=EMIT then returnPage=view end
    if view==MON then oper.first=1 end
    emit:set(view)
    focus(0)
    left.draw()
    refresh=true
    trace("format="..titles[view])
end
local function scroll(step)
    position=math.max(1,math.min(#rows,position+step))
    drawList()
    trace("EMIT scroll position="..position)
end
local function inspectRow(i,source)
    local index=position-(position-1)%3+i-1
    local item=rows[index]
    if not item then return end
    position=index
    drawList()
    if pending or ticket==0 or not last then trace("EMIT blocked busy or offline"); return end
    local now=clock()
    if now<last or now-last>=1 then refresh=true; return end
    local ok,sent=pcall(send,now,6,tonumber(item.id))
    ticket=0
    trace("EMIT inspect source="..source.." id="..item.id.." sent="..tostring(ok and sent~=nil))
end
local function move(dx,dy,source)
    if emit:get()==EMIT then
        if jet.busy or jet.wait then return end
        disarm()
        local f=filterCursor:get()
        if f>0 then
            if dy>0 then filterCursor:set(0)
            elseif dx<0 and f==1 then left.switch(returnPage)
            else filterCursor:set(math.max(1,math.min(transmitting() and 6 or 5,f+dx))) end
        elseif dy<0 and position==1 then filterCursor:set(1)
        elseif dx>0 and math.ceil(position/3)*3>=#rows then filterCursor:set(3)
        elseif dx<0 then left.switch(returnPage) elseif dx>0 then scroll(3) else scroll(dy) end
        return
    end
    for i,pb in ipairs(left.controls) do
        if field==pb then
            focus(left.controls[(i-1+dx+dy)%#left.controls+1])
            break
        end
    end
    trace("ESM slew source="..source.." field="..field)
end
local function choose(index,source,pick)
    trace("ESM select source="..source.." field="..index.." mode="..mode:get()..
          " goal="..goal:get().." live="..tostring(value))
    if index==6 then refresh=true; trace("ESM refresh only"); return end
    if pending or ticket==0 or not last then
        trace("ESM blocked pending or unavailable")
        refresh=true
        return
    end
    local now=clock()
    if now-last>=1 or now<last then
        trace("ESM blocked stale snapshot")
        ticket,refresh=0,true
        return
    end
    if mode:get()==index or goal:get()==index then
        message(4)
        untilTime=now+1.5
        return
    end
    local ok,sent=pcall(send,now,index,pick or tonumber(selected))
    ticket=0
    if ok and sent then
        pending={index=index,id=seq,deadline=now+6,rebuild=index==50 and source=="REBUILD"}
        message(1)
        trace("ESM requested field="..index.." request="..string.format("%.0f",seq))
    else
        message(2)
        untilTime,refresh=now+1.5,true
        trace("ESM send failed")
    end
end

local slotActions={[4]=7,[2]=8,[12]=9,[14]=10}
local dataActions={[4]=11,[3]=12,[2]=13,[12]=20,[14]=18,[15]=19,[17]=6}
local jamActions={[12]=31,[2]=32,[3]=33,[14]=34,[20]=36,[17]=37}
local tabs={[7]=ESM,[8]=JAM,[9]=MON}
local function activate(pb,source)
    local view=emit:get()
    if not left.buttons[pb] then return end
    if view~=EMIT then focus(pb) end
    if pb==16 then
        left.switch((view==EMIT or view==DATA) and returnPage or EMIT)
    elseif pb==10 then left.switch(view==DATA and returnPage or DATA)
    elseif tabs[pb] and view~=EMIT then left.switch(tabs[pb])
    elseif pb==13 then
        disarm()
        if transmitting() then choose(49,source,0)
        elseif view==JAM then choose(35,source,oper.index) end
    elseif view==EMIT then
        if pb==12 or pb==14 or pb==15 then jet.press(pb); return end
        disarm()
        if pb>=2 and pb<=4 then inspectRow(5-pb,source)
        elseif pb==7 or pb==9 then scroll(pb==7 and -3 or 3)
        elseif pb==20 or pb==19 then choose(38-pb,source)
        elseif pb==17 then refresh=true end
    elseif view==MON then
        if pb==20 then oper.first=oper.first==1 and 4 or 1; return end
        local ch=pb==19 and oper.rebuild or oper.monitor[oper.first+4-pb]
        if ch and ch.assigned then
            choose(50,pb==19 and "REBUILD" or source,ch.pick)
        end
    elseif pb==19 and (view==ESM or view==JAM) then
        if not last or pending or ticket==0 then refresh=true; return end
        local armed=clearUntil>clock()
        disarm()
        if not armed then clearUntil=clock()+6 end
    elseif view==ESM then
        local action=slotActions[pb]
        if action and clearUntil>0 and clock()<clearUntil then action=action+7 end
        if pb==20 then action=mode:get()%3+1 end
        if pb==17 then action=goal:get()==4 and 5 or 4 end
        disarm()
        if action then choose(action,source) end
    elseif view==JAM then
        local action=jamActions[pb]
        if action and action>=36 and clearUntil>0 and clock()<clearUntil then action=action+2 end
        disarm()
        if pb==4 then
            oper.index=oper.index%#oper.cards+1
            trace("JAM pod="..oper.cards[oper.index].id)
        elseif action then choose(action,source,oper.index) end
    elseif view==DATA then
        local action=dataActions[pb]
        if action==13 and setupValues[7]=="FLIGHT" and last and shareUntil<=clock() then
            disarm()
            shareUntil=clock()+4
            message(10)
            untilTime=shareUntil
            return
        end
        disarm()
        if action then choose(action,source) end
    end
end
local mapButtons={[3]=22,[2]=23,[7]=24,[8]=25,[9]=26,[10]=27,[20]=28,[19]=29,[4]=30}
local function mapPress(pb)
    if pb==17 then refresh=true; return end
    local action=mapButtons[pb]
    local pick
    if pb==13 or pb==12 or not pb then
        local best=55*55
        local index
        for i,m in ipairs(plot.markers) do
            if m.selected then index=i end
            local distance=math.min((plot.x-m.x)^2+(plot.y-m.y)^2,
                                          (plot.x-m.lx)^2+(plot.y-m.ly)^2)
            if distance<best then best=distance; pick=m.id end
        end
        if pb and #plot.markers>0 then
            local nextIndex=((index or (pb==13 and 1 or 0))-1+(pb==13 and -1 or 1))%#plot.markers+1
            pick=plot.markers[nextIndex].id
        end
        if not pick then trace("HSD no contact under cursor"); return end
        action=21
    end
    if not action or not udp or not last or pending or ticket==0 then return end
    local now=clock()
    if now-last>=1 or now<last then refresh=true; return end
    local ok,sent=pcall(send,now,action,pick)
    ticket=0
    trace("HSD command="..action.." id="..tostring(pick).." sent="..tostring(ok and sent~=nil))
end
local function toggleMap()
    if rightOpen then closeRight("left PB6"); return end
    local state,radar=inspect("RMDI")
    if not radar then trace("HSD blocked: select right RDR ATTK main, host="..state); return end
    resetPlot()
    plot.x,plot.y=0,0
    slew(0,0)
    rightOpen,rightMisses=true,0
    rightPage:set(1)
    refresh=true
    trace("HSD enter left PB6 right host="..state.." slew=900/s")
    local _,onHSI,selected=inspect("LMDI")
    observe(onHSI,selected)
end
local function enterEW(selected)
    open,misses=true,0
    left.switch(transmitting() and MON or ESM)
    page:set(1)
    observe(true,selected)
end
local function press(code)
    local pb=code>=3201 and code<=3220 and code-3200
    local rp=code>=3401 and code<=3420 and code-3400
    if not active or (rp and not rightOpen) or (pb and not open and pb~=1 and pb~=7) then return false end
    if not open and not rightOpen and not pb then return false end
    local state,onHSI,selected,entry=inspect("LMDI")
    if not open and pb then
        trace("ESM PB"..pb.." host="..state.." entry="..tostring(entry))
        if entry=="hold" and pb==7 then left.hold=ticks; return true end
        if entry~=pb then return false end
        enterEW(selected)
        trace("ESM enter PB"..pb.." live="..tostring(value).." field="..field)
        return true
    end
    local radar=observe(onHSI,selected)
    if rp then
        if not radar then return false end
        if rp==6 or rp==18 then closeRight("PB"..rp) else mapPress(rp) end
        return true
    end
    if pb and not onHSI then return false end
    if open and onHSI and emit:get()==EMIT and (jet.busy or jet.wait) then
        if pb==14 or (assigned and not rightAssigned and code==3106 and filterCursor:get()==5) then jet.press(14) end
        return pb or (assigned and not rightAssigned and code>=3102 and code<=3106)
    end
    if pb==18 then leave("PB18"); return true end
    if pb then
        if pb==6 then disarm(); toggleMap()
        else
            filterCursor:set(0)
            activate(pb,"PB"..pb)
        end
        return true
    end
    if not assigned then return false end
    if rightAssigned and code>=3102 and code<=3106 then
        if code==3106 then mapPress()
        else slew(code==3102 and -48 or code==3103 and 48 or 0,code==3104 and 48 or code==3105 and -48 or 0) end
    elseif code==3102 then move(-1,0,"left")
    elseif code==3103 then move(1,0,"right")
    elseif code==3104 then move(0,-1,"up")
    elseif code==3105 then move(0,1,"down")
    elseif code==3106 and emit:get()==EMIT then
        local f=filterCursor:get()
        if f>0 then activate(({20,19,12,15,14,13})[f],"TDC")
        else inspectRow((position-1)%3+1,"TDC") end
    elseif code==3106 and field==6 then toggleMap()
    elseif code==3106 then activate(field,"TDC")
    elseif code==3109 then
        -- Preserve the shared nose-wheel steering button on the ground.
        local ok,wow=pcall(function() return get_base_data():getWOW_LeftMainLandingGear() end)
        if not ok or wow~=0 then return false end
        if rightAssigned then closeRight("undesignate") else leave("undesignate") end
    else return false end
    return true
end

local function axis(code,v)
    local a=axes[code]
    if not a then
        a={armed=true,localInput=assigned,v=0}
        axes[code]=a
        trace("axis first code="..code.." local="..tostring(assigned))
    end
    local edge=math.abs(v)>=0.35 and math.abs(a.v)<0.35
    if edge and (open or rightOpen) then
        local _,onHSI,selected=inspect("LMDI")
        observe(onHSI,selected)
    end
    if edge or (math.abs(v)<0.18 and math.abs(a.v)>=0.18) then
        trace("axis code="..code.." value="..string.format("%.2f",v).." local="..tostring(assigned))
    end
    a.v=v
    if not assigned then native(code,v); return end
    if rightAssigned then a.armed=a.armed or math.abs(v)<0.18; return end
    if math.abs(v)<0.18 then
        a.armed=true
    elseif a.armed and math.abs(v)>=0.35 then
        a.armed=false
        local sign=v>0 and 1 or -1
        if code==3107 then move(sign,0,"X") else move(0,-sign,"Y") end
    end
end

-- Keep each press paired with its release across display and priority changes.
function SetCommand(code,v)
    if code==3107 or code==3108 then axis(code,v); return end
    local mouse=(code>=3301 and code<=3320) or (code>=3501 and code<=3520)
    if mouse then code=code-100 end
    if not originals[code] and (code<3201 or code>3220) and (code<3401 or code>3420) then return end
    if v>0 then
        if owners[code] then return end
        owners[code]=press(code) and ((code>=3401 or (code<3201 and rightAssigned)) and "HSD" or "ESM") or "native"
        if open then left.draw() end
        local source=mouse and "mouse" or (code>=3201 and "binding" or "HOTAS")
        trace("down code="..code.." owner="..owners[code].." source="..source)
        if owners[code]=="native" then native(code,v) end
    elseif owners[code] then
        if code==3207 and left.hold then
            left.hold=nil
            local _,_,_,entry=inspect("LMDI")
            if not open and entry=="hold" then native(code,1); native(code,0) end
        end
        trace("up code="..code.." owner="..owners[code])
        if owners[code]=="native" then native(code,0) end
        owners[code]=nil
    end
end

function update()
    if not active then return end
    ticks = ticks + 1
    if left.hold then
        local _,_,selected,entry=inspect("LMDI")
        if open or entry~="hold" then left.hold=nil
        elseif ticks-left.hold>=8 then left.hold=nil; enterEW(selected) end
    end
    if not pcall(poll) then close(); trace("EW poll failed") end
    if open then left.draw() end
    if ticks == 1 then
        trace("indices LMDI=" .. tostring(indices.LMDI:get()) .. " RMDI=" .. tostring(indices.RMDI:get()) ..
              " AMPCD=" .. tostring(indices.AMPCD:get()) .. " HUD=" .. tostring(indices.HUD:get()))
    end
    if type(get_cockpit_draw_argument_value) == "function" then
        local args = "PB1="..sample(54).." PB18="..sample(72).." PB13=" .. sample(66) .. " stick476=" .. sample(476) .. " throttle490=" .. sample(490)
        if args ~= lastArgs then trace("animation " .. args) end
        lastArgs = args
    end
    if not open and not rightOpen and ticks ~= 1 and ticks % (watching and 2 or 5) ~= 0 then return end
    local left, onHSI, hasPriority = inspect("LMDI")
    observe(onHSI,hasPriority)
    if rightAssigned then
        local function rate(code)
            local a=axes[code]
            if not a or not a.armed or math.abs(a.v)<0.12 then return 0 end
            return 90*a.v*(0.25+0.75*math.abs(a.v))
        end
        slew(rate(3107),-rate(3108))
    end
    if (open or rightOpen) and ticks%2~=0 then return end
    local markers = "LMDI=" .. left
    if onHSI or watching or rightOpen then
        markers = markers .. " RMDI=" .. inspect("RMDI") .. " AMPCD=" .. inspect("AMPCD") ..
                  " HUD=" .. inspect("HUD")
    end
    if (open or rightOpen) and ticks%100==0 then
        trace("ESM heartbeat field="..field.." priority="..tostring(assigned).." live="..value.." rightOpen="..tostring(rightOpen).." rightPriority="..tostring(rightAssigned)..
            " emit="..emit:get().." count="..#rows.." position="..position.." selected="..selected)
    end
    if previous ~= markers or ticks % 150 == 0 then trace("markers " .. markers) end
    previous, watching = markers, onHSI
end

function release()
    for code,owner in pairs(owners) do if owner=="native" then native(code,0) end end
    for code,a in pairs(axes) do if not a.localInput and a.v~=0 then native(code,0) end end
    owners,axes={},{}
    if rightOpen then closeRight("release") end
    if open then leave("release") end
    close()
    active = false
    enabled:set(0)
    trace("release revision=24")
end
