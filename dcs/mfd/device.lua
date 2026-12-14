-- Local display probe. No session, export or aircraft commands.
local enabled = get_param_handle("GRW_L_TEST_ENABLED")
local page = get_param_handle("GRW_L_TEST_PAGE")
local seconds = get_param_handle("GRW_L_TEST_SECONDS")
local index = get_param_handle("LMDI_INDICATOR_INDEX")
local active, visible, held, bound, ticks = false, false, false, false, 0
make_default_activity(0.05)
need_to_be_closed = false

local function reset()
    visible, ticks = false, 0
    page:set(0)
    seconds:set(0)
end

function release()
    active, held, bound = false, false, false
    enabled:set(0)
    reset()
end

function post_initialize()
    release()
    local ok, model = pcall(get_aircraft_type)
    active = ok and model == "EA-18G"
    if active then enabled:set(1) end
end

local function toggle()
    if visible then reset() else
        visible = true
        page:set(1)
    end
end

-- Dedicated EA-18G action can also preselect the test before opening TAC.
function SetCommand(command, value)
    if not active or command ~= 3001 then return end
    if value == 1 and not bound then toggle() end
    bound = value == 1
end

function update()
    if not active then return end
    if visible then
        ticks = ticks + 1
        if ticks % 20 == 0 then seconds:set(math.floor(ticks / 20) % 1000) end
    end
    -- Observe a rising edge only. The original clickable remains untouched.
    if type(get_cockpit_draw_argument_value) ~= "function" then return end
    local down = (get_cockpit_draw_argument_value(55) or 0) > 0.5
    local pressed = down and not held
    held = down
    if not pressed or type(list_indication) ~= "function" then return end
    local id = index:get()
    if type(id) ~= "number" or id <= 0 then return end
    local ok, text = pcall(list_indication, id)
    if ok and type(text) == "string" and text:find("GRW_LEFT_TAC", 1, true) then toggle() end
end
