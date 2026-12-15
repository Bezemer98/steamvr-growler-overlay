-- Local display probe. No session, export or aircraft commands.
local function trace(message)
    if type(log) == "table" and type(log.write) == "function" and
       pcall(log.write, "GrowlerMFD", log.INFO, message) then return end
    if type(print) == "function" then pcall(print, "GrowlerMFD " .. message) end
end
trace("device.load revision=2 period=0.05")
local enabled = get_param_handle("GRW_L_TEST_ENABLED")
local page = get_param_handle("GRW_L_TEST_PAGE")
local seconds = get_param_handle("GRW_L_TEST_SECONDS")
local index = get_param_handle("LMDI_INDICATOR_INDEX")
local active, visible, held, bound, ticks = false, false, false, false, 0
local argumentFailed, firstUpdate = false, true
make_default_activity(0.05)
need_to_be_closed = false

local function reset()
    visible, ticks = false, 0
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
local function checkTac(method)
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
        elseif text:find("GRW_LEFT_TAC", 1, true) then result = "marker_found"
        else result = "marker_absent" end
    end
    trace("checkTac method=" .. method .. " index=" .. tostring(id) .. " result=" .. result)
    return result == "marker_found"
end

local function toggle(method)
    if visible then reset() else
        visible = true
        page:set(1)
    end
    trace("toggle method=" .. method .. " page=" .. tostring(page:get()))
end

-- Dedicated EA-18G action can also preselect the test before opening TAC.
function SetCommand(command, value)
    if not active or command ~= 3001 then return end
    if value == 1 and not bound then
        trace("SetCommand binding=3001 down")
        checkTac("binding")
        toggle("binding")
    elseif value ~= 1 and bound then
        trace("SetCommand binding=3001 up")
    end
    bound = value == 1
end

function update()
    if not active then return end
    if firstUpdate then
        firstUpdate = false
        trace("update started left_index=" .. tostring(index:get()))
    end
    if visible then
        ticks = ticks + 1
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
