-- Appended inside the pinned SA subset. Leave native PBs intact.
if type(MDG_init_specifics) ~= "string" or not MDG_init_specifics:match("MDI_left_specifics%.lua$") then return end
local function enabled(name, parent)
    addPlaceholderParam(name, {0,0}, parent, {{"parameter_in_range",0,0.5,1.5}}, {"GRW_L_TEST_ENABLED"})
    return name
end
local root = enabled("GRW_HSD_ROOT")
addStrokeText("GRW_HSD_READY", "EW", STROKE_FNT_DFLT_120, "CenterCenter", {-445,455}, root)
addPlaceholder("GRW_HSD_SOI", {0,0}, root, {{"TDC_assignedDisplay"}})
addStrokeBox("GRW_HSD_BOX", 90, 38, "CenterCenter", {-434,455}, "GRW_HSD_SOI")
addStrokeText("GRW_HSD_PRIORITY", "+", STROKE_FNT_DFLT_100, "CenterCenter", {-405,455}, "GRW_HSD_SOI")

-- Inherit the SA cursor's position AND visibility, including STEP.
local cursor = enabled("GRW_HSD_CURSOR", TDC_Root)
addStrokeLine("GRW_HSD_TICK_L", 15, {-31,0}, 90, cursor, {{"MPD_SA_SetYellowColor"}})
addStrokeLine("GRW_HSD_TICK_R", 15, {31,0}, -90, cursor, {{"MPD_SA_SetYellowColor"}})
local labels = {"EW NO LINK", "EW WAIT", "WIDE   TX OFF", "WIDE   TX ON",
                "BALANCED   TX OFF", "BALANCED   TX ON", "FOCUS   TX OFF", "FOCUS   TX ON"}
for i, text in ipairs(labels) do
    local gate = "GRW_EW_STATE_" .. i
    addPlaceholderParam(gate, {0,0}, root, {{"parameter_in_range",0,i-1.5,i-0.5}}, {"GRW_EW_STATUS"})
    addStrokeText("GRW_EW_LABEL_"..i, text, STROKE_FNT_DFLT_120, "CenterCenter", {0,-300}, gate)
end
if type(log)=="table" then pcall(log.write,"GrowlerMFD",log.INFO,"page.load revision=10 left=SA") end
