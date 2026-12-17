-- Passive EA-18G observer. CJS owns every input, priority change and cursor.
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
trace("device.load revision=8 host=SA input=native period=0.1")

function post_initialize()
    local ok, model = pcall(get_aircraft_type)
    active = ok and model == "EA-18G"
    watching, ticks, previous, lastArgs = false, 0, nil, nil
    enabled:set(active and 1 or 0)
    trace("post_initialize aircraft=" .. (ok and tostring(model) or "unknown") ..
          " enabled=" .. tostring(active) .. " indication_api=" .. type(list_indication) ..
          " argument_api=" .. type(get_cockpit_draw_argument_value))
end

-- Some versions export only text. Missing symbols are inconclusive. Never
-- derive display priority from this diagnostic stream or log display data.
local function inspect(name)
    local id = indices[name]:get()
    if type(id) ~= "number" or id < 0 or id > 255 or id % 1 ~= 0 then return "bad_index" end
    if type(list_indication) ~= "function" then return "unavailable" end
    local ok, text = pcall(list_indication, id)
    if not ok then return "read_failed" end
    if type(text) ~= "string" or text == "" then return "empty" end
    local function has(marker) return text:find(marker, 1, true) ~= nil end
    if name == "LMDI" then
        if has("GRW_HSD_READY") or has("GRW_HSD_PRIORITY") then
            local state = has("GRW_HSD_PRIORITY") and "HSD+priority" or "HSD"
            if has("TDC_diamond_box") then state = state .. "+diamond" end
            if has("GRW_HSD_TICK") then state = state .. "+cursor" end
            if has("SC Box") then state = state .. "+step" end
            return state, true
        end
        if has("GRW_LEFT_TAC") then return "TAC" end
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

function update()
    if not active then return end
    ticks = ticks + 1
    if ticks == 1 then
        trace("indices LMDI=" .. tostring(indices.LMDI:get()) .. " RMDI=" .. tostring(indices.RMDI:get()) ..
              " AMPCD=" .. tostring(indices.AMPCD:get()) .. " HUD=" .. tostring(indices.HUD:get()))
    end
    if type(get_cockpit_draw_argument_value) == "function" then
        local args = "PB13=" .. sample(66) .. " stick476=" .. sample(476) .. " throttle490=" .. sample(490)
        if args ~= lastArgs then trace("animation " .. args) end
        lastArgs = args
    end
    if ticks ~= 1 and ticks % (watching and 2 or 5) ~= 0 then return end
    local left, onSA = inspect("LMDI")
    local markers = "LMDI=" .. left
    if onSA or watching then
        markers = markers .. " RMDI=" .. inspect("RMDI") .. " AMPCD=" .. inspect("AMPCD") ..
                  " HUD=" .. inspect("HUD")
    end
    if previous ~= markers or ticks % 150 == 0 then trace("markers " .. markers) end
    previous, watching = markers, onSA
end

function release()
    active = false
    enabled:set(0)
    trace("release revision=8")
end
