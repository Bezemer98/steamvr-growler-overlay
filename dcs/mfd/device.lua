-- Left DDI input test with EA-18G profile routing.
local function trace(message)
    if type(log) == "table" and type(log.write) == "function" and
       pcall(log.write, "GrowlerMFD", log.INFO, message) then return end
    if type(print) == "function" then pcall(print, "GrowlerMFD " .. message) end
end
trace("device.load revision=6 period=0.05")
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

local function reset()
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
        elseif text:find("GRW_LEFT_TAC", 1, true) or text:find("GRW_HSD_READY", 1, true) then result = "marker_found"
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
    if command == 3005 then
        if picked:get() ~= 0 then picked:set(0) else toggle("back") end
    elseif command == 3002 then
        focus:set(1-focus:get())
        axes = {0,0}
    elseif focus:get() == 0 then
        trace("input ignored focus=0 method=" .. source .. " action=" .. names[command-3001])
        return
    elseif command == 3003 then cursor:set(pos%9+1)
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
