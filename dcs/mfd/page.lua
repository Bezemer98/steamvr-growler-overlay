-- Appended inside the pinned TAC and SA subsets. Leave native PBs intact.
if type(MDG_init_specifics) ~= "string" or not MDG_init_specifics:match("MDI_left_specifics%.lua$") then return end
local function enabled(name, parent)
    addPlaceholderParam(name, {0,0}, parent, {{"parameter_in_range",0,0.5,1.5}}, {"GRW_L_TEST_ENABLED"})
    return name
end
if growlerSurface == "TAC" then
    local saButton = PB_positions[13]
    addStrokeText("GRW_LEFT_TAC", "HSD", STROKE_FNT_DFLT_120, "CenterCenter", {saButton[1]-85,saButton[2]},
        enabled("GRW_TAC_ROOT"), {{"MPD_MENU_FormatLabelShow", MDG_DISPL_FMT_LEV1.SA}})
elseif growlerSurface == "SA" then
    local root = enabled("GRW_HSD_ROOT")
    addStrokeText("GRW_HSD_READY", "HSD", STROKE_FNT_DFLT_120, "CenterCenter", {-445,455}, root)
    addPlaceholder("GRW_HSD_SOI", {0,0}, root, {{"TDC_assignedDisplay"}})
    addStrokeBox("GRW_HSD_BOX", 90, 38, "CenterCenter", {-434,455}, "GRW_HSD_SOI")
    addStrokeText("GRW_HSD_PRIORITY", "+", STROKE_FNT_DFLT_100, "CenterCenter", {-405,455}, "GRW_HSD_SOI")

    -- Inherit the SA cursor's position AND visibility, including STEP.
    local cursor = enabled("GRW_HSD_CURSOR", TDC_Root)
    addStrokeLine("GRW_HSD_TICK_L", 15, {-31,0}, 90, cursor, {{"MPD_SA_SetYellowColor"}})
    addStrokeLine("GRW_HSD_TICK_R", 15, {31,0}, -90, cursor, {{"MPD_SA_SetYellowColor"}})
end
if type(log) == "table" and type(log.write) == "function" then
    pcall(log.write, "GrowlerMFD", log.INFO, "page.load revision=8 left=" .. growlerSurface)
end
