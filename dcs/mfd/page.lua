-- Loaded at the end of the CJS TAC subset. Keep all existing layers intact.
local function trace(message)
    if type(log) == "table" and type(log.write) == "function" and
       pcall(log.write, "GrowlerMFD", log.INFO, message) then return end
    if type(print) == "function" then pcall(print, "GrowlerMFD " .. message) end
end
trace("page.load TAC display=" .. (tostring(MDG_init_specifics):match("[^/\\]+$") or "unknown"))
if type(MDG_init_specifics) ~= "string" or not MDG_init_specifics:match("MDI_left_specifics%.lua$") then return end

local root = "GRW_LEFT_ROOT"
addPlaceholderParam(root, {0,0}, nil, {{"parameter_in_range",0,0.5,1.5}}, {"GRW_L_TEST_ENABLED"})
addStrokeText("GRW_LEFT_TAC", "HSD", STROKE_FNT_DFLT_120, "LeftCenter", {-485,-194}, root)

local plot = "GRW_LEFT_PLOT"
addPlaceholderParam(plot, {0,0}, root, {{"parameter_in_range",0,0.5,1.5}}, {"GRW_L_TEST_PAGE"})
addStrokeText("GRW_TITLE", "EA-18G   HSD TEST", STROKE_FNT_DFLT_150, "CenterCenter", {0,292}, plot)
addStrokeCircle("GRW_OUTER", 202, {0,42}, plot)
addStrokeCircle("GRW_INNER", 101, {0,42}, plot)
addStrokeText("GRW_NORTH", "N", STROKE_FNT_DFLT_120, "CenterCenter", {0,211}, plot)
addStrokeText("GRW_CENTER", "+", STROKE_FNT_DFLT_150, "CenterCenter", {0,42}, plot)
addStrokeTextParam("GRW_TIME", nil, STROKE_FNT_DFLT_150, "CenterCenter", {0,-221}, plot,
    {{"text_using_parameter",0,0}}, {"GRW_L_TEST_SECONDS"}, {"TEST   %03.0f S"})
addStrokeText("GRW_RETURN", "HSD TO RETURN", STROKE_FNT_DFLT_120, "CenterCenter", {0,-287}, plot)
trace("page.ready left TAC elements registered")
