-- Local display probe. No session, export or aircraft commands.
local function trace(message)
    if type(log) == "table" and type(log.write) == "function" and
       pcall(log.write, "GrowlerMFD", log.INFO, message) then return end
    if type(print) == "function" then pcall(print, "GrowlerMFD " .. message) end
end
trace("device.load revision=3 period=0.05")
local enabled = get_param_handle("GRW_L_TEST_ENABLED")
local page = get_param_handle("GRW_L_TEST_PAGE")
local seconds = get_param_handle("GRW_L_TEST_SECONDS")
local index = get_param_handle("LMDI_INDICATOR_INDEX")
local active, visible, held, bound, ticks = false, false, false, false, 0
local focus = get_param_handle("GRW_HSD_FOCUS")
local cursor = get_param_handle("GRW_HSD_CURSOR")
local picked = get_param_handle("GRW_HSD_PICK")
local downKeys, axes, misses = {}, {0,0}, 0
local names = {"focus","step","select","back","left","right","up","down"}
local argumentFailed, firstUpdate = false, true
make_default_activity(0.05)
need_to_be_closed = false

local function reset()
    visible, ticks, misses = false, 0, 0
    downKeys, axes = {}, {0,0}
    focus:set(0)
    cursor:set(5)
    picked:set(0)
    page:set(0)
    seconds:set(0)
end

local function clear()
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
    if active then enabled:set(1) end
    trace("post_initialize aircraft=" .. (ok and tostring(model) or "unknown") ..
          " enabled=" .. tostring(active) .. " argument_api=" .. type(get_cockpit_draw_argument_value) ..
          " indication_api=" .. type(list_indication))
end

-- Query only on input. Never log the indication contents.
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
        focus:set(1)
        page:set(1)
    end
    trace("toggle method=" .. method .. " page=" .. tostring(page:get()))
end

-- Local input proof. One move per button press or centered axis excursion.
local function interact(command, source)
    local pos = cursor:get()
    local x, y = (pos-1)%3, math.floor((pos-1)/3)
    if command == 3005 then
        if picked:get() ~= 0 then picked:set(0) else toggle("back") end
    elseif command == 3002 then
        focus:set(1-focus:get())
    elseif focus:get() == 0 then
        trace("input ignored focus=0 method=" .. source)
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

function SetCommand(command, value)
    if not active or type(value) ~= "number" then return end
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
        if math.abs(value) < 0.25 then axes[axis] = 0 end
        if axes[axis] ~= 0 or math.abs(value) < 0.6 then return end
        axes[axis] = 1
        local direction = axis == 1 and (value > 0 and 3007 or 3006)
            or (value > 0 and 3008 or 3009)
        if checkTac("axis") then interact(direction, axis == 1 and "axisX" or "axisY") end
    elseif command >= 3002 and command <= 3009 then
        if value ~= 1 then downKeys[command] = nil
        elseif not downKeys[command] then
            downKeys[command] = true
            if checkTac("button") then interact(command,"button") end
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
            trace("update counter=" .. tostring(seconds:get()) .. " ticks=" .. ticks)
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
