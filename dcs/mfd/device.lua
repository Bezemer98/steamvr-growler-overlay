-- EA-18G left SA and right radar hosts share native CJS priority.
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
trace("device.load revision=21 host=SA/RDR input=ESM/OPER/HSD period=0.1")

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
local emit=get_param_handle("GRW_EMIT_OPEN")
local row=get_param_handle("GRW_EMIT_ROW")
local selectedRow=get_param_handle("GRW_EMIT_SELECTED")
local lines={}
for i=0,18 do lines[i]=get_param_handle("GRW_EMIT_LINE"..i) end
local rows,position,selected={},1,"0"
local setupCursor=get_param_handle("GRW_SETUP_CURSOR")
local filterCursor=get_param_handle("GRW_FILTER_CURSOR")
local setupValues,returnPage,clearUntil,shareUntil={},0,0,0
local oper={cards={},index=1,lines={},cursor=get_param_handle("GRW_OPER_CURSOR")}
for i=1,10 do oper.lines[i]=get_param_handle("GRW_OPER_LINE"..i) end
function oper.draw()
    local card=oper.cards[oper.index]
    local v={"NO POD","-","-","-","-","-","-","CLEAR","-","CHECK POD LINK"}
    if card then
        v={card[1].." "..oper.index.."/"..#oper.cards,card[3],card[4],card[5]:gsub("_","/"),
           card[4]=="DECEPTION" and "FIXED" or card[6],value%2==1 and "ON" or "OFF",
           card[8],clearUntil>0 and "ARMED" or "CLEAR",card[9],
           card[2]:gsub("_"," ").."   HEAT "..card[7].."%   "..card[10]}
    end
    for i,line in ipairs(v) do oper.lines[i]:set(line) end
end
local jet={slot=51,status="NO LINK",warning=get_param_handle("GRW_JET_BUSY"),
           label=get_param_handle("GRW_JET_LABEL"),
           button=get_param_handle("GRW_JET_BUTTON"),info=get_param_handle("GRW_JET_INFO")}
function jet.display()
    jet.label:set("WPT "..jet.slot)
    jet.warning:set((jet.busy or jet.wait) and 1 or 0)
    jet.button:set((jet.busy or jet.wait) and "WAIT" or jet.arm and "CONFIRM" or "SEND F18")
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
    if emit:get()==1 then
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
    lines[18]:set("CLEAR")
    oper.lines[8]:set("CLEAR")
end
function oper.update(raw)
    local cards={}
    local old=oper.cards[oper.index]
    local index
    for part in (raw or ""):gmatch("[^;]+") do
        if #cards==3 then break end
        local c={}
        for word in part:gmatch("[^,]+") do c[#c+1]=word end
        if #c==10 then
            cards[#cards+1]=c
            if old and old[1]==c[1] then index=#cards end
        end
    end
    if emit:get()==3 and old then
        local new=cards[index]
        if not new or old[2]~=new[2] or old[3]~=new[3] or old[4]~=new[4] or old[5]~=new[5]
            or old[8]~=new[8] or old[9]~=new[9] then disarm() end
    end
    oper.cards,oper.index=cards,index or 1
    oper.draw()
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
    setupCursor:set(1)
    filterCursor:set(0)
    returnPage=0
    disarm()
end
local function drawList()
    local first=position-(position-1)%3
    local picked="SEL  NONE"
    for _,item in ipairs(rows) do
        if item.id==selected then picked="SEL  "..item.label.."  "..item.detail:match("^%S+") end
    end
    lines[0]:set(picked)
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
    local pick,body=data:match("^(%d+)|(.*)$")
    if not pick then return end
    for part in body:gmatch("[^|]+") do
        local id,label,detail=part:match("^(%d+):([A-Z0-9 /%-]*):([A-Z0-9 .%-]+)$")
        if not id or #label>16 or #detail>26 or #incoming>=100 then return end
        incoming[#incoming+1]={id=id,label=label,detail=detail}
    end
    if pick~=selected or #incoming~=#rows then trace("EMIT count="..#incoming.." selected="..pick) end
    rows,selected=incoming,pick
    position=math.max(1,math.min(position,#rows))
    for i,item in ipairs(rows) do if item.id==old then position=i end end
    drawList()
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
    listUpdate("0|")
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
            listUpdate(rows or contacts or list)
            oper.update(pods)
            jet.update(jetState or "NO LINK")
            if rightOpen then renderPlot(geometry) end
            if pending and result==1 then pending.deadline=now+6 end
            if pending and result==0 then
                -- An unacknowledged datagram may have been lost. Only poll.
                result=1
            elseif pending and result~=1 then
                trace("ESM response field="..pending.index.." result="..result)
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
        listUpdate("0|")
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
local cursor=get_param_handle("GRW_ESM_CURSOR")
local open, assigned, field, misses
local owners, axes, warnings = {}, {}, {}
local function liveMode()
    return value and value>=2 and math.floor(value/2) or 0
end
local function sync()
    refresh=true
    field=liveMode()>0 and liveMode() or 2
    cursor:set(field)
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
    oper.cursor:set(1)
    oper.update()
    owners,axes,warnings={},{},{}
    emit:set(0)
    page:set(0)
    priority:set(0)
    sync()
    enabled:set(active and 1 or 0)
    trace("routes dispatch="..type(dispatch_action).." GetDevice="..type(GetDevice)..
          " entry=PB4 exit=PB18 SCS=native sync=panel")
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
        if has("GRW_HSD_READY") or has("GRW_HSD_PRIORITY") then
            local state = has("GRW_HSD_PRIORITY") and "HSD+priority" or "HSD"
            if has("TDC_diamond_box") then state = state .. "+diamond" end
            if has("GRW_HSD_TICK") then state = state .. "+cursor" end
            if has("SC Box") then state = state .. "+step" end
            local selected=has("GRW_HSD_PRIORITY")
            local entry=has("GRW_ESM_ENTRY") and not has("FRND_1_")
            if has("GRW_ESM_TITLE") or has("GRW_EMIT_TITLE") or has("GRW_SLOTS_TITLE") or has("GRW_OPER_TITLE") then
                state=state.."+fullscreen"
                if entry or has("TDC_Line_Right") or has("aircraft_Track_UP") or has("DCNTR_1_") then
                    state=state.."+stock_visible"
                end
            end
            return state, true, selected, entry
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
    if pb==13 then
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
    emit:set(0)
    page:set(0)
    open=false
    if not rightAssigned then transfer(false) end
    trace("ESM exit reason="..reason.." restore=SA")
end

local function observe(onSA,selected)
    local radar,rSelected
    if rightOpen then
        local state
        state,radar,rSelected=inspect("RMDI")
        rightMisses=radar and 0 or rightMisses+1
        if rightMisses>=2 then closeRight("host_lost "..state) end
    end
    if open then
        misses=onSA and 0 or misses+1
        if misses>=2 then leave("host_lost") end
    end
    local left=open and onSA==true and selected==true
    local right=rightOpen and radar==true and rSelected==true
    transfer(left~=right,right and not left)
    return radar
end

local function switch(toEmit)
    disarm()
    filterCursor:set(0)
    if toEmit then returnPage=emit:get() end
    emit:set(toEmit and 1 or returnPage)
    refresh=true
    trace("format="..(toEmit and "EMIT" or returnPage==3 and "OPER" or returnPage==2 and "SLOTS" or "ESM").." field="..field.." position="..position)
end
local function slots()
    disarm()
    filterCursor:set(0)
    returnPage=emit:get()==2 and 0 or 2
    emit:set(returnPage)
    refresh=true
    trace("format="..(returnPage==2 and "SLOTS" or "ESM"))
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
function oper.toggle()
    disarm()
    filterCursor:set(0)
    emit:set(emit:get()==3 and 0 or 3)
    refresh=true
    trace("format="..(emit:get()==3 and "OPER" or "ESM").." pods="..#oper.cards)
end
local function move(dx,dy,source)
    if emit:get()==3 then
        local n=oper.cursor:get()
        if dx<0 and n%3==1 then oper.toggle(); return end
        if dx>0 and n%3==0 then switch(true); return end
        local x=math.max(0,math.min(2,(n-1)%3+dx))
        local y=math.max(0,math.min(2,math.floor((n-1)/3)+dy))
        oper.cursor:set(1+x+y*3)
        trace("OPER slew cell="..oper.cursor:get())
        return
    end
    if emit:get()==2 then
        local n=setupCursor:get()
        if dy<0 and n<=3 then slots(); return end
        if dx>0 and n%3==0 then switch(true); return end
        local x=math.max(0,math.min(2,(n-1)%3+dx))
        local y=math.max(0,math.min(2,math.floor((n-1)/3)+dy))
        setupCursor:set(1+x+y*3)
        trace("ESM slots slew field="..setupCursor:get())
        return
    end
    if emit:get()==1 then
        if jet.busy or jet.wait then return end
        disarm()
        local f=filterCursor:get()
        if f>0 then
            if dy>0 then filterCursor:set(0)
            elseif dx<0 and f==1 then switch(false)
            else filterCursor:set(math.max(1,math.min(5,f+dx))) end
        elseif dy<0 and position==1 then filterCursor:set(1)
        elseif dx>0 and math.ceil(position/3)*3>=#rows then filterCursor:set(3)
        elseif dx<0 then switch(false) elseif dx>0 then scroll(3) else scroll(dy) end
        return
    end
    if dx<0 and field%3==1 then oper.toggle(); return end
    if dy>0 and field>=4 then slots(); return end
    if dx>0 and field%3==0 then switch(true); return end
    local col=(field-1)%3
    local gridRow=math.floor((field-1)/3)
    field=1+math.max(0,math.min(2,col+dx))+3*math.max(0,math.min(1,gridRow+dy))
    cursor:set(field)
    trace("ESM slew source="..source.." field="..field)
end
local function choose(index,source,pick)
    if index<=6 then field=index; cursor:set(index) end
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
        pending={index=index,id=seq,deadline=now+6}
        message(1)
        trace("ESM requested field="..index.." request="..string.format("%.0f",seq))
    else
        message(2)
        untilTime,refresh=now+1.5,true
        trace("ESM send failed")
    end
end

oper.buttons={[7]=1,[8]=2,[9]=3,[3]=4,[10]=5,[13]=6,[20]=7,[19]=8,[17]=9}
function oper.press(n,source)
    if not n then return end
    oper.cursor:set(n)
    local card=oper.cards[oper.index]
    if not card or pending or not last or not clock then
        trace("OPER blocked cell="..n.." pending="..tostring(pending~=nil).." pods="..#oper.cards)
        refresh=true
        return
    end
    local armed=clearUntil>0 and clock()<clearUntil
    disarm()
    if n==1 then
        oper.index=oper.index%#oper.cards+1
        oper.draw()
        trace("OPER pod="..oper.cards[oper.index][1])
    elseif n==8 then
        if not armed then clearUntil=clock()+6 end
        oper.draw()
        trace("OPER clear armed="..tostring(not armed))
    else
        local action=({0,31,32,33,34,35,36,0,37})[n]
        if armed and action>=36 then action=action+2 end
        trace("OPER pod="..card[1].." action="..action.." source="..source)
        choose(action,source,oper.index)
    end
end

local setupButtons={[7]=1,[8]=2,[9]=3,[3]=4,[10]=5,[13]=6,[20]=7,[19]=8,[17]=9}
local setupActions={7,8,0,9,20,10,11,12,13}
local function setupPress(n,source)
    setupCursor:set(n)
    if not udp or not last or pending or ticket==0 then refresh=true; return end
    local now=clock()
    local action=setupActions[n]
    if n==3 then
        local armed=clearUntil>now
        disarm()
        if not armed then
            clearUntil=now+6
            lines[18]:set("ARMED")
        end
        trace("ESM release armed="..tostring(not armed))
        return
    end
    if clearUntil>now and action>=7 and action<=10 then action=action+7 end
    if action==13 and setupValues[7]=="FLIGHT" and shareUntil<=now then
        disarm()
        shareUntil=now+4
        message(10)
        untilTime=shareUntil
        trace("ESM confirm sharing off")
        return
    end
    disarm()
    choose(action,source)
end
local mapButtons={[3]=22,[13]=23,[7]=24,[8]=25,[9]=26,[10]=27,[20]=28,[19]=29,[4]=30}
local function mapPress(pb)
    if pb==17 then refresh=true; return end
    local action=mapButtons[pb]
    local pick
    if pb==2 or pb==12 or not pb then
        local best=55*55
        local index
        for i,m in ipairs(plot.markers) do
            if m.selected then index=i end
            local distance=math.min((plot.x-m.x)^2+(plot.y-m.y)^2,
                                          (plot.x-m.lx)^2+(plot.y-m.ly)^2)
            if distance<best then best=distance; pick=m.id end
        end
        if pb and #plot.markers>0 then
            local nextIndex=((index or (pb==2 and 1 or 0))-1+(pb==2 and -1 or 1))%#plot.markers+1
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
    local _,onSA,selected=inspect("LMDI")
    observe(onSA,selected)
end
local fields={[7]=1,[8]=2,[9]=3,[20]=4,[19]=5,[17]=6}
local function press(code)
    local pb=code>=3201 and code<=3220 and code-3200
    local rp=code>=3401 and code<=3420 and code-3400
    if not active or (rp and not rightOpen) or (pb and not open and pb~=4) then return false end
    if not open and not rightOpen and not pb then return false end
    local state,onSA,selected,entry=inspect("LMDI")
    if not open and pb==4 then
        trace("ESM PB4 host="..state.." entry="..tostring(entry))
        if not entry then return false end
        open,misses=true,0
        sync()
        page:set(1)
        observe(onSA,selected)
        trace("ESM enter PB4 live="..tostring(value).." field="..field)
        return true
    end
    local radar=observe(onSA,selected)
    if rp then
        if not radar then return false end
        if rp==6 or rp==18 then closeRight("PB"..rp) else mapPress(rp) end
        return true
    end
    if pb and not onSA then return false end
    if open and onSA and emit:get()==1 then
        if pb and pb>=12 and pb<=14 then
            if not jet.busy then filterCursor:set(0) end
            jet.press(pb)
            return true
        end
        if jet.busy or jet.wait then
            if assigned and not rightAssigned and code==3106 and filterCursor:get()==5 then jet.press(14) end
            return pb or (assigned and not rightAssigned and code>=3102 and code<=3106)
        end
        if pb then disarm() end
    end
    if pb==18 then leave("PB18"); return true end
    if pb then
        if pb==5 then oper.toggle()
        elseif pb==6 then toggleMap()
        elseif pb==16 then switch(emit:get()~=1)
        elseif pb==15 then slots()
        elseif emit:get()==3 then oper.press(oper.buttons[pb],"PB"..pb)
        elseif emit:get()==2 then
            if setupButtons[pb] then setupPress(setupButtons[pb],"PB"..pb) end
        elseif emit:get()==1 then
            filterCursor:set(0)
            if pb>=2 and pb<=4 then inspectRow(5-pb,"PB"..pb)
            elseif pb==7 or pb==9 then scroll(pb==7 and -3 or 3)
            elseif pb==20 or pb==19 then choose(38-pb,"PB"..pb)
            elseif pb==17 then refresh=true end
        elseif fields[pb] then choose(fields[pb],"PB"..pb)
        else trace("ESM blocked PB"..pb.." host="..state) end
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
    elseif code==3106 and emit:get()==3 then oper.press(oper.cursor:get(),"TDC")
    elseif code==3106 and emit:get()==2 then setupPress(setupCursor:get(),"TDC")
    elseif code==3106 and emit:get()==1 and filterCursor:get()>=3 then jet.press(9+filterCursor:get())
    elseif code==3106 and emit:get()==1 and filterCursor:get()>0 then choose(17+filterCursor:get(),"TDC")
    elseif code==3106 and emit:get()==1 then inspectRow((position-1)%3+1,"TDC")
    elseif code==3106 then choose(field,"TDC")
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
        local _,onSA,selected=inspect("LMDI")
        observe(onSA,selected)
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
        local source=mouse and "mouse" or (code>=3201 and "binding" or "HOTAS")
        trace("down code="..code.." owner="..owners[code].." source="..source)
        if owners[code]=="native" then native(code,v) end
    elseif owners[code] then
        trace("up code="..code.." owner="..owners[code])
        if owners[code]=="native" then native(code,0) end
        owners[code]=nil
    end
end

function update()
    if not active then return end
    ticks = ticks + 1
    if not pcall(poll) then close(); trace("EW poll failed") end
    if ticks == 1 then
        trace("indices LMDI=" .. tostring(indices.LMDI:get()) .. " RMDI=" .. tostring(indices.RMDI:get()) ..
              " AMPCD=" .. tostring(indices.AMPCD:get()) .. " HUD=" .. tostring(indices.HUD:get()))
    end
    if type(get_cockpit_draw_argument_value) == "function" then
        local args = "PB4="..sample(57).." PB18="..sample(72).." PB13=" .. sample(66) .. " stick476=" .. sample(476) .. " throttle490=" .. sample(490)
        if args ~= lastArgs then trace("animation " .. args) end
        lastArgs = args
    end
    if not open and not rightOpen and ticks ~= 1 and ticks % (watching and 2 or 5) ~= 0 then return end
    local left, onSA, hasPriority = inspect("LMDI")
    observe(onSA,hasPriority)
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
    if onSA or watching or rightOpen then
        markers = markers .. " RMDI=" .. inspect("RMDI") .. " AMPCD=" .. inspect("AMPCD") ..
                  " HUD=" .. inspect("HUD")
    end
    if (open or rightOpen) and ticks%100==0 then
        trace("ESM heartbeat field="..field.." priority="..tostring(assigned).." live="..value.." rightOpen="..tostring(rightOpen).." rightPriority="..tostring(rightAssigned)..
            " emit="..emit:get().." count="..#rows.." position="..position.." selected="..selected)
    end
    if previous ~= markers or ticks % 150 == 0 then trace("markers " .. markers) end
    previous, watching = markers, onSA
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
    trace("release revision=21")
end
