-- Appended inside the pinned SA subset. The aircraft owns the priority diamond.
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
local cursor = enabled("GRW_HSD_CURSOR", "TDC_Root")
addStrokeLine("GRW_HSD_TICK_L", 15, {-31,0}, 90, cursor, {{"MPD_SA_SetYellowColor"}})
addStrokeLine("GRW_HSD_TICK_R", 15, {31,0}, -90, cursor, {{"MPD_SA_SetYellowColor"}})
local function gate(name,parent,param,n)
    addPlaceholderParam(name,{0,0},parent,{{"parameter_in_range",0,n-0.5,n+0.5}},{param})
    return name
end
local function text(id,value,x,y,parent,font)
    addStrokeText("GRW_"..id,value,font or STROKE_FNT_DFLT_120,"CenterCenter",{x,y},parent)
end
local function box(id,w,h,x,y,parent)
    addStrokeBox("GRW_"..id,w,h,"CenterCenter",{x,y},parent)
end
local entry=enabled("GRW_ESM_MENU","TopLevelPBs_6_10_Root")
text("ESM_ENTRY","ESM",-444,140,entry)
local page=gate("GRW_ESM_PAGE",root,"GRW_ESM_OPEN",1)
local soi=gate("GRW_ESM_SELECTED","GRW_HSD_SOI","GRW_ESM_OPEN",1)
local large=STROKE_FNT_DFLT_150
text("ESM_TITLE","ESM   /   SETUP",0,386,page,large)
text("ESM_RECEIVER","AN/ALQ-218",0,339,page)
for i,label in ipairs({"LINKED","PENDING","BLOCKED","TIMEOUT","CONFIRMED","READ ONLY","NO LINK"}) do
    text("ESM_RESULT"..i,label,0,292,gate("GRW_ESM_FEEDBACK_"..i,page,"GRW_ESM_FEEDBACK",i-1))
end
text("ESM_COLLECTION","COLLECTION MODE",0,216,page)
text("ESM_OBJECTIVE","ANALYSIS OBJECTIVE",-132,-50,page)
text("ESM_TOOLS","DATA",264,-50,page)
text("ESM_SA","SA",0,-433,page,large)
box("ESM_RETURN",83,42,0,-433,page)
text("ESM_NEED","SCS LEFT FOR TDC",0,-274,gate("GRW_ESM_NO_SOI",page,"GRW_ESM_PRIORITY",0))
text("ESM_HELP","SLEW    TDC SELECT",0,-274,soi)
text("ESM_LIVE","LIVE", -237,-350,page)
local fields={
    {"WIDE","10 / 0.75X",7,"WIDE"}, {"BAL","5 / 1X",8,"BAL"}, {"FOCUS","2 / 2X",9,"FOCUS"},
    {"Q3","LOCATION",20,"Q3"}, {"Q4","PRECISION",19,"Q4"}, {"SYNC","REFRESH",17,"SYNC"}
}
for i,f in ipairs(fields) do
    local x,y=((i-1)%3-1)*264,i<=3 and 111 or -151
    text("ESM_PB"..f[3],f[4],PB_positions[f[3]][1],i<=3 and 478 or -478,page)
    text("ESM_FIELD"..i,f[1],x,y+23,page,large)
    text("ESM_DETAIL"..i,f[2],x,y-25,page)
    if i<6 then
        local param=i<=3 and "GRW_ESM_MODE" or "GRW_ESM_GOAL"
        box("ESM_BOX"..i,216,104,x,y,gate("GRW_ESM_SET"..i,page,param,i))
    end
    local hover=gate("GRW_ESM_FOCUS"..i,soi,"GRW_ESM_CURSOR",i)
    for side=-1,1,2 do
        addStrokeLine("GRW_ESM_BAR"..i.."_"..side,74,{x+side*120,y-37},0,hover,{{"MPD_SA_SetYellowColor"}})
    end
end
local labels = {"EW NO LINK", "EW WAIT", "WIDE   TX OFF", "WIDE   TX ON",
                "BALANCED   TX OFF", "BALANCED   TX ON", "FOCUS   TX OFF", "FOCUS   TX ON"}
for i, text in ipairs(labels) do
    local gate = "GRW_EW_STATE_" .. i
    addPlaceholderParam(gate, {0,0}, root, {{"parameter_in_range",0,i-1.5,i-0.5}}, {"GRW_EW_STATUS"})
    local function statusLine(name,y,open)
        local ph=name.."_PH"
        addPlaceholderParam(ph,{0,0},gate,{{"parameter_in_range",0,open-0.5,open+0.5}},{"GRW_ESM_OPEN"})
        addStrokeText(name,text,STROKE_FNT_DFLT_120,"CenterCenter",{0,y},ph)
    end
    statusLine("GRW_EW_LABEL_"..i,-300,0)
    statusLine("GRW_ESM_REPORT_"..i,-350,1)
end
if type(log)=="table" then pcall(log.write,"GrowlerMFD",log.INFO,"page.load revision=12 left=SA") end
