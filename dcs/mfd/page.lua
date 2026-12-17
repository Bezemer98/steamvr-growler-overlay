-- Append only to the original CHKLST. Never intercept a PB or HOTAS event.
if type(MDG_init_specifics) ~= "string" or not MDG_init_specifics:match("MDI_left_specifics%.lua$") then return end
local root = "GRW_CHECK_ROOT"
addPlaceholderParam(root, {0,0}, nil, {{"parameter_in_range",0,0.5,1.5}}, {"GRW_L_TEST_ENABLED"})
addStrokeText("GRW_HSD_READY", "HSD TEST", STROKE_FNT_DFLT_120, "CenterCenter", {0,467}, root)
local assigned = "GRW_HSD_SOI"
addPlaceholder(assigned, {0,0}, root, {{"TDC_assignedDisplay"}})
addStrokeBox("GRW_HSD_BOX", 188, 38, "CenterCenter", {0,467}, assigned)
addStrokeText("GRW_HSD_PRIORITY", "TDC", STROKE_FNT_DFLT_120, "CenterCenter", {158,467}, assigned)
local diamond = addStrokeBox("GRW_CHECK_DIAMOND", 18, 18, "CenterCenter", {448,455}, assigned)
diamond.init_rot = {45}

-- CJS has no checklist cursor. Probe its existing position controller only
-- under real display assignment. A visible cursor may still be stationary.
local cursor = "GRW_CHECK_CURSOR"
addPlaceholder(cursor, {0,0}, assigned, {{"MPD_SA_TDCPosition",512}})
addStrokeLine("GRW_HSD_TICK_L", 52, {-31,-26}, 0, cursor)
addStrokeLine("GRW_HSD_TICK_R", 52, {31,-26}, 0, cursor)
if type(log) == "table" and type(log.write) == "function" then
    pcall(log.write, "GrowlerMFD", log.INFO, "page.load revision=9 left=CHKLST")
end
