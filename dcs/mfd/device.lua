-- Left DDI input test with EA-18G profile routing.
local function trace(message)
    if type(log) == "table" and type(log.write) == "function" and
       pcall(log.write, "GrowlerMFD", log.INFO, message) then return end
    if type(print) == "function" then pcall(print, "GrowlerMFD " .. message) end
end
trace("device.load revision=7 period=0.05")
local enabled = get_param_handle("GRW_L_TEST_ENABLED")
local page = get_param_handle("GRW_L_TEST_PAGE")
local seconds = get_param_handle("GRW_L_TEST_SECONDS")
local index = get_param_handle("LMDI_INDICATOR_INDEX")
local active, visible, held, bound, ticks = false, false, false, false, 0
local focus = get_param_handle("GRW_HSD_FOCUS")
local cursor = get_param_handle("GRW_HSD_CURSOR")
local picked = get_param_handle("GRW_HSD_PICK")
local isolated = get_param_handle("GRW_HSD_BEZEL")
local downKeys, axes, misses = {}, {0,0}, 0
local names = {"focus","step","select","back","left","right","up","down"}
local argumentFailed, firstUpdate = false, true
make_default_activity(0.05)
need_to_be_closed = false

-- Only the resolved EA-18G layer sends the routed commands. Resolve original
-- IDs from the installed module, keeping native press/release ownership paired.
local original, owners, axisHeld, hidden = {}, {}, {}, {}
local function loadRoutes()
    dofile(LockOn_Options.script_path.."devices.lua")
    dofile(LockOn_Options.script_path.."command_defs.lua")
    local h = hotas_commands
    local cmds = {
        h.STICK_SENSOR_CONTROL_LEFT,
        h.THROTTLE_DESIGNATOR_CONTROLLER_LEFT,
        h.THROTTLE_DESIGNATOR_CONTROLLER_RIGHT,
        h.THROTTLE_DESIGNATOR_CONTROLLER_UP,
        h.THROTTLE_DESIGNATOR_CONTROLLER_DOWN,
        h.THROTTLE_DESIGNATOR_CONTROLLER_DEPRESS,
        h.THROTTLE_DESIGNATOR_CONTROLLER_HOR_AXIS,
        h.THROTTLE_DESIGNATOR_CONTROLLER_VERT_AXIS
    }
    for i=1,8 do original[3100+i]={devices.HOTAS,assert(cmds[i])} end
end

local warned, samples = {}, {}
local received = 0
local routedNames = {"SCS-left","TDC-left","TDC-right","TDC-up","TDC-down","TDC-depress","TDC-X","TDC-Y"}
local probeNames = {[3111]="probe-SCS-left",[3116]="probe-TDC-depress",[3117]="probe-TDC-X",[3118]="probe-TDC-Y"}

-- Never log identifiers, raw display contents or a stream of centered axis events.
local function recordInput(code,value)
    received = received+1
    local sample = samples[code]
    if not sample then
        sample = {count=0}
        samples[code] = sample
    end
    sample.count = sample.count+1
    local axis = code==3107 or code==3108 or code==3010 or code==3011 or code==3117 or code==3118
    local state = value
    if axis then
        if math.abs(value)<0.18 then state=0
        elseif math.abs(value)>=0.35 then state=value>0 and 1 or -1
        else state=sample.state or 0 end
    end
    if sample.state ~= state then
        sample.state = state
        local name = probeNames[code] or routedNames[code-3100] or names[code-3001] or
            ({[3001]="toggle",[3010]="axisX",[3011]="axisY"})[code] or "unknown"
        trace("rx code="..code.." action="..name.." value="..string.format("%.3f",value)..
            " count="..sample.count.." page="..page:get().." focus="..focus:get())
    end
end

local function forward(code,value)
    local route = original[code]
    if not route then return end
    local ok = false
    if type(dispatch_action) == "function" then
        ok = pcall(dispatch_action,route[1],route[2],value)
    elseif type(GetDevice) == "function" then
        ok = pcall(function() GetDevice(route[1]):performClickableAction(route[2],value) end)
    end
    if ok and not warned[code] then
        trace("native dispatch requested code="..code.." device="..route[1].." command="..route[2])
        warned[code]="sent"
    elseif not ok and warned[code] ~= "failed" then
        warned[code] = "failed"
        trace("route failed code=" .. code .. " check native controls")
    end
end

-- From the pinned CJS clickabledata.lua. PB18..20 skip connector numbers.
local connectors = {54,55,56,57,58,59,60,61,62,63,64,65,66,67,68,69,70,72,73,75}
local function hideBezel()
    local count = 0
    for n,id in ipairs(connectors) do
        if n ~= 2 then
            local ok,ref = pcall(get_clickable_element_reference,"pnt_"..id)
            if ok and ref and pcall(function() ref:hide(true) end) then
                hidden[n] = ref
                count = count+1
            else
                trace("bezel hide failed PB="..n.." connector=pnt_"..id)
            end
        end
    end
    isolated:set(count == 19 and 1 or 0)
    trace("bezel hidden=" .. count .. "/19")
end

local function restoreBezel()
    for n,ref in pairs(hidden) do
        if pcall(function() ref:hide(false) end) then hidden[n]=nil
        else trace("bezel restore failed PB="..n) end
    end
end

-- JAM is a child of the left HSD. Rows are mode, band, power, role, return.
-- Only this client-side UI talks to the panel. Never open a second relay session.
local jam = {}
local function jamParam(key) return get_param_handle("GRW_JAM_"..key) end
local link,cell,feedback,editBox = jamParam("LINK"),jamParam("CELL"),jamParam("MSG"),jamParam("EDIT")
local cards = {}
for i=1,3 do
    cards[i]={}
    for j=1,9 do cards[i][j]=jamParam(i.."_"..j) end
end
local function jamDraw()
    local at=cell:get()
    for i,card in ipairs(cards) do
        local p=jam.pods[i] or {}
        for j,h in ipairs(card) do
            local preview=jam.edit and j>=3 and j<=6 and (j-3)*3+i==at
            h:set(preview and jam.edit or p[j] or 0)
        end
    end
    editBox:set(jam.edit and at or 0)
    feedback:set(jam.pending and 2 or jam.edit and 1 or jam.notice or
        (at==13 and 7 or #jam.pods==0 and 8 or 0))
end

local function jamClose()
    if jam.udp then pcall(function() jam.udp:close() end) end
    jam={pods={}}
    link:set(0)
    cell:set(1)
    jamDraw()
end

local function jamBack()
    jamClose()
    page:set(1)
    cursor:set(2)
    trace("jam return HSD")
end

local function jamOpenSocket()
    -- Use only modules available in this DCS Lua environment.
    jam.stage="read-link"
    local path=LockOn_Options.script_path.."../../../../../Scripts/GrowlerNativePanel/mfd7.link"
    local file=assert(io.open(path,"r"))
    local port,key=file:read("*n","*l")
    file:close()
    jam.secret=assert(key:match("^ ([a-f0-9]+)$"))
    assert(#jam.secret==64 and port>=49152 and port<=65535)
    jam.stage="lua-socket"
    local loaded,socket=pcall(require,"socket")
    if not loaded then socket=require("socket.core") end
    jam.stage="udp"
    jam.now=assert(socket.gettime)
    jam.udp=assert(socket.udp())
    assert(jam.udp:settimeout(0))
    assert(jam.udp:setpeername("127.0.0.1",port))
    jam.stage="ready"
end

local function jamTest()
    jamClose()
    link:set(3)
    jam.pods={{3,3,1,3,2,1,18,1,2},{6,1,1,2,1,1,32,0,2},{9,2,2,4,2,2,12,1,1}}
    jamDraw()
    trace("jam TEST local only - reopen to check link")
end

local function jamOpen()
    jamClose()
    page:set(2)
    jam.opened=ticks
    local ok=pcall(jamOpenSocket)
    trace("jam open socket="..tostring(ok).." stage="..tostring(jam.stage)..
        " require="..type(require).." io="..type(io))
    if not ok then jamTest() end
end

local function jamSend(at,opt)
    local stamp=math.max(math.floor(jam.now()*1000),(jam.sent or 0)+1)
    local msg=string.format("M7 %s %.0f %.0f %d %d %d",jam.secret,stamp,jam.version or 0,
        at and (at-1)%3+1 or 0,at and math.floor((at-1)/3)+1 or 0,opt or 0)
    jam.sent=stamp
    return jam.udp:send(msg) and stamp
end

local function jamRead(raw)
    if #raw>=512 then return end
    local key,stamp,rev,status,data=raw:match("^J7 (%x+) (%d+) (%d+) (%u+) ([%d,;]*)$")
    stamp,rev=tonumber(stamp),tonumber(rev)
    if key~=jam.secret or not stamp or not rev or stamp<=(jam.last or 0) or stamp>jam.sent
        or math.abs(jam.now()*1000-stamp)>1000 then return end
    local pods={}
    for s in data:gmatch("[^;]+") do
        if #pods>=3 or not s:match("^%d%d?,[0-3],[0-2],[0-5],[0-3],[0-2],%d%d?%d?,%d,%d$") then return end
        local p={}
        for value in s:gmatch("%d+") do p[#p+1]=tonumber(value) end
        pods[#pods+1]=p
    end
    jam.last=stamp
    if status=="WAIT" then
        if not jam.wait then trace("jam panel replied WAIT"); jam.wait=true end
        if jam.live then jamClose(); link:set(2); trace("jam unavailable - reopen") end
        return
    end
    if status~="LIVE" and status~="SENT" and status~="REJECT" then return end
    if not jam.live then trace("jam LIVE pods="..#pods) end
    link:set(1)
    jam.live=true
    jam.fresh=ticks
    if jam.version~=rev then
        jam.edit=nil
        if jam.version then jam.notice=nil end
    end
    jam.version=rev
    jam.pods=pods
    local pending=jam.pending
    if pending and stamp>=pending.stamp then
        local p=pods[pending.col]
        if status=="REJECT" or not p or p[1]~=pending.id then
            jam.pending=nil
            jam.notice=5
            trace("jam edit rejected or pod changed")
        elseif p[pending.field]==pending.value then
            jam.pending=nil
            jam.notice=4
            trace("jam edit confirmed by panel")
        end
    end
    jamDraw()
end

local function jamUpdate()
    if not jam.udp then return end
    if not jam.live and ticks-jam.opened>=30 then
        if not jam.wait then trace("jam panel no reply") end
        jamTest()
        return
    end
    if jam.live and ticks-jam.fresh>=30 then
        jamClose()
        link:set(2)
        trace("jam stale - reopen")
        return
    end
    for _=1,4 do
        local raw=jam.udp:receive(512)
        if not raw then break end
        jamRead(raw)
        if not jam.udp then return end
    end
    if jam.pending and ticks-jam.pending.tick>=60 then
        jam.pending=nil
        jam.notice=6
        jamDraw()
        trace("jam timeout - no retry")
    end
    if ticks%4==0 then jamSend() end
end

local bandChoices={{1,2},{3,4,5},{2,3,4}}
local function jamChoices(p,row)
    if not p or p[2]==0 or p[row+2]==0 then return end
    if row==1 and p[6]==1 then return {1,2} end
    if row==2 then return bandChoices[p[2]] end
    if row==3 and p[3]==1 then return {1,2,3} end
    if row==4 and p[3]==2 then return {1,2} end
end

local function jamInput(command,source)
    local at=cell:get()
    local col,row=(at-1)%3+1,math.floor((at-1)/3)+1
    local p=jam.pods[col]
    jam.notice=nil
    if command==3005 or (at==13 and command==3004) then
        if jam.edit then jam.edit=nil else jamBack(); return end
    elseif jam.edit then
        if command==3004 then
            local value=jam.edit
            jam.edit=nil
            if value~=p[row+2] then
                if link:get()==3 then
                    p[row+2]=value
                    jam.notice=4
                elseif jam.live and ticks-jam.fresh<20 then
                    local ok,stamp=pcall(jamSend,at,value)
                    if ok and stamp then
                        jam.pending={col=col,field=row+2,id=p[1],value=value,stamp=stamp,tick=ticks}
                        trace("jam edit sent once col="..col.." row="..row)
                    else jam.notice=5 end
                else jam.notice=5 end
            end
        elseif command==3006 or command==3007 then
            local choices=jamChoices(p,row) or {}
            for i,v in ipairs(choices) do
                if v==jam.edit then jam.edit=choices[(i-1+(command==3007 and 1 or -1))%#choices+1]; break end
            end
        else jam.edit=nil end
    elseif command==3004 then
        if not jam.pending and jamChoices(p,row) then jam.edit=p[row+2] else jam.notice=3 end
    elseif command==3003 then cell:set(at%13+1)
    elseif command==3006 and col>1 then cell:set(at-1)
    elseif command==3007 and col<3 and at<13 then cell:set(at+1)
    elseif command==3008 and row>1 then cell:set(at==13 and (jam.lastCell or 10) or at-3)
    elseif command==3009 and row<5 then
        if row==4 then jam.lastCell=at; cell:set(13) else cell:set(at+3) end
    end
    jamDraw()
    trace("jam input method="..source.." action="..names[command-3001].." cell="..cell:get()..
        " link="..link:get().." edit="..tostring(jam.edit).." msg="..feedback:get())
end

local function reset()
    jamClose()
    restoreBezel()
    isolated:set(0)
    visible, ticks, misses = false, 0, 0
    downKeys, axes = {}, {0,0}
    focus:set(0)
    cursor:set(5)
    picked:set(0)
    page:set(0)
    seconds:set(0)
end

local function clear()
    for code,owner in pairs(owners) do
        if owner=="native" then forward(code,0) end
    end
    for code in pairs(axisHeld) do forward(code,0) end
    owners, axisHeld, original = {}, {}, {}
    warned, samples, received = {}, {}, 0
    active, held, bound = false, false, false
    argumentFailed, firstUpdate = false, true
    enabled:set(0)
    reset()
end

function release()
    trace("release active=" .. tostring(active) .. " ticks=" .. ticks)
    clear()
end

function post_initialize()
    clear()
    local ok, model = pcall(get_aircraft_type)
    active = ok and model == "EA-18G"
    if active then
        local loaded, err = pcall(loadRoutes)
        if not loaded then trace("route definitions failed "..tostring(err)) end
        trace("routes loaded="..tostring(loaded).." dispatch="..type(dispatch_action)..
              " clickable="..type(get_clickable_element_reference))
        enabled:set(1)
    end
    trace("post_initialize aircraft=" .. (ok and tostring(model) or "unknown") ..
          " enabled=" .. tostring(active) .. " argument_api=" .. type(get_cockpit_draw_argument_value) ..
          " indication_api=" .. type(list_indication))
end

-- Query on input and while watching the open grid. Never log the indication contents.
local function checkTac(method, quiet)
    local id = index:get()
    local result
    if type(list_indication) ~= "function" then
        result = "api_unavailable"
    elseif type(id) ~= "number" or id <= 0 then
        result = "invalid_index"
    else
        local ok, text = pcall(list_indication, id)
        if not ok then result = "read_failed"
        elseif type(text) ~= "string" or text == "" then result = "empty"
        elseif text:find("GRW_LEFT_TAC", 1, true) or text:find("GRW_HSD_READY", 1, true)
            or text:find("GRW_JAM_READY", 1, true) then result = "marker_found"
        else result = "marker_absent" end
    end
    if not quiet then
        trace("checkTac method=" .. method .. " index=" .. tostring(id) .. " result=" .. result)
    end
    return result == "marker_found"
end

local function toggle(method)
    if visible then reset() else
        visible = true
        for code in pairs(axisHeld) do forward(code,0) end
        axisHeld = {}
        hideBezel()
        focus:set(0)
        page:set(1)
    end
    trace("toggle method=" .. method .. " page=" .. tostring(page:get()).." rx="..received)
end

-- Local input proof. One move per button press or centered axis excursion.
local function interact(command, source)
    local pos = cursor:get()
    local x, y = (pos-1)%3, math.floor((pos-1)/3)
    if page:get()==2 and command~=3002 then
        if focus:get()==1 or command==3005 then jamInput(command,source) end
        return
    end
    if command == 3005 then
        if picked:get() ~= 0 then picked:set(0) else toggle("back") end
    elseif command == 3002 then
        focus:set(1-focus:get())
        axes = {0,0}
    elseif focus:get() == 0 then
        trace("input ignored focus=0 method=" .. source .. " action=" .. names[command-3001])
        return
    elseif command == 3003 then cursor:set(pos%9+1)
    elseif command == 3004 and pos==2 then jamOpen()
    elseif command == 3004 then picked:set(pos)
    elseif command == 3006 and x > 0 then cursor:set(pos-1)
    elseif command == 3007 and x < 2 then cursor:set(pos+1)
    elseif command == 3008 and y > 0 then cursor:set(pos-3)
    elseif command == 3009 and y < 2 then cursor:set(pos+3) end
    trace("input method=" .. source .. " action=" .. names[command-3001] ..
        " focus=" .. focus:get() .. " cursor=" .. cursor:get() .. " selected=" .. picked:get())
end

-- Capture only while the grid is open. Do not send a release to a
-- different device if a button is held across an HSD transition.
local translated = {[3102]=3006,[3103]=3007,[3104]=3008,[3105]=3009,
                    [3106]=3004,[3107]=3010,[3108]=3011,
                    [3116]=3004,[3117]=3010,[3118]=3011}
local function routeInput(code,value)
    if code == 3117 or code == 3118 then
        if visible then return translated[code] end
        return
    end
    if code == 3107 or code == 3108 then
        if visible then return translated[code] end
        axisHeld[code] = value ~= 0 or nil
        forward(code,value)
        return
    end
    if value == 0 then
        local owner = owners[code]
        owners[code]=nil
        if owner == "native" then forward(code,0)
        elseif owner == "hsd" then return translated[code] end
        return
    end
    if owners[code] then return end
    if not visible then
        if probeNames[code] then
            owners[code]="ignored"
            return
        end
        owners[code]="native"
        forward(code,value)
        return
    end
    owners[code]="hsd"
    if code == 3101 or code == 3111 then
        local method = probeNames[code] or "SCS-left"
        if checkTac(method) then
            if focus:get() == 0 then axes = {0,0} end
            focus:set(1)
            trace("input method="..method.." HSD focus=1 cursor="..cursor:get())
        end
    else
        return translated[code]
    end
end

function SetCommand(command, value)
    if not active or type(value) ~= "number" then return end
    if value ~= value then return end
    recordInput(command,value)
    local routed = original[command] ~= nil or probeNames[command] ~= nil
    if routed then
        command = routeInput(command,value)
        if not command then return end
    end
    if command == 3001 then
        if value == 1 and not bound then
            trace("SetCommand binding=3001 down")
            if visible or checkTac("binding") then toggle("binding") end
        elseif value ~= 1 and bound then
            trace("SetCommand binding=3001 up")
        end
        bound = value == 1
        return
    end
    if not visible then return end
    if command == 3010 or command == 3011 then
        local axis = command-3009
        if math.abs(value) < 0.18 then axes[axis] = 0 end
        if axes[axis] ~= 0 or math.abs(value) < 0.35 then return end
        axes[axis] = 1
        local direction = axis == 1 and (value > 0 and 3007 or 3006)
            or (value > 0 and 3008 or 3009)
        if checkTac("axis") then interact(direction, (routed and "TDC-" or "") .. (axis == 1 and "axisX" or "axisY")) end
    elseif command >= 3002 and command <= 3009 then
        if value ~= 1 then downKeys[command] = nil
        elseif not downKeys[command] then
            downKeys[command] = true
            if checkTac("button") then interact(command,routed and "TDC" or "button") end
        end
    end
end

function update()
    if not active then return end
    if firstUpdate then
        firstUpdate = false
        trace("update started left_index=" .. tostring(index:get()))
    end
    if visible then
        ticks = ticks + 1
        -- Stop on departure from TAC. Allow one missed sample during page changes.
        if ticks % 5 == 0 then
            misses = checkTac("watch", true) and 0 or misses+1
            if misses >= 2 then
                trace("watch left TAC marker lost, closing HSD")
                reset()
                return
            end
        end
        if page:get()==2 and not pcall(jamUpdate) then
            jamClose()
            link:set(2)
            trace("jam link error - reopen")
        end
        if ticks % 20 == 0 then seconds:set(math.floor(ticks / 20) % 1000) end
        if ticks == 20 or ticks % 1200 == 0 then
            trace("update counter=" .. tostring(seconds:get()) .. " ticks=" .. ticks ..
                " focus="..focus:get().." cursor="..cursor:get().." selected="..picked:get().." rx="..received)
        end
    end
    -- Observe a rising edge only. The original clickable remains untouched.
    if argumentFailed or type(get_cockpit_draw_argument_value) ~= "function" then return end
    local ok, value = pcall(get_cockpit_draw_argument_value, 55)
    if not ok then
        argumentFailed = true
        trace("update argument=55 read_failed PB2 disabled until reload")
        return
    end
    local down = type(value) == "number" and value > 0.5
    local pressed = down and not held
    if down ~= held then trace("update PB2 argument=55 value=" .. tostring(value)) end
    held = down
    if pressed and checkTac("PB2") then toggle("PB2") end
end
