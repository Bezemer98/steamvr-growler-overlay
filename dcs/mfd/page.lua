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
local host=gate("GRW_ESM_PAGE",root,"GRW_ESM_OPEN",1)
local priority=gate("GRW_ESM_SELECTED","GRW_HSD_SOI","GRW_ESM_OPEN",1)
local page=gate("GRW_SETUP",host,"GRW_EMIT_OPEN",0)
local soi=gate("GRW_SETUP_PRIORITY",priority,"GRW_EMIT_OPEN",0)
local emit=gate("GRW_EMIT",host,"GRW_EMIT_OPEN",1)
local focus=gate("GRW_EMIT_PRIORITY",priority,"GRW_EMIT_OPEN",1)
local large=STROKE_FNT_DFLT_150
local function dynamic(index,y,parent,x)
    addStrokeTextParam("GRW_EMIT_TEXT"..index,nil,STROKE_FNT_DFLT_120,"CenterCenter",{x or 0,y},parent,
        {{"text_using_parameter",0,0}},{"GRW_EMIT_LINE"..index},{"%s"})
end
local formats="GRW_EW_FORMATS"
addPlaceholderParam(formats,{0,0},host,{{"parameter_in_range",0,-0.5,3.5}},{"GRW_EMIT_OPEN"})
dynamic(0,339,formats)
text("MAP_TAB","R HSD",PB_positions[6][1]+10,478,formats)
box("R_ACTIVE",112,42,PB_positions[6][1]+10,478,gate("GRW_R_ACTIVE_PH",formats,"GRW_R_MAP_OPEN",1))
text("EMIT_TAB","EMIT",PB_positions[16][1],-478,page)
text("SETUP_TAB","ESM",PB_positions[16][1],-478,emit)
local slots=gate("GRW_SLOTS",host,"GRW_EMIT_OPEN",2)
local activeSlots=gate("GRW_SLOTS_SOI",priority,"GRW_EMIT_OPEN",2)
text("SLOTS_TITLE","ESM  /  ASSIGN",0,386,slots,large)
text("SLOTS_OPEN","ASGN",444,-343,page)
text("SLOTS_DIRECT","ASGN",444,-343,emit)
text("SLOTS_BACK","MAIN",444,-343,slots)
text("SLOTS_EMIT","EMIT",PB_positions[16][1],-478,slots)
text("SLOTS_HINT","SCS LEFT FOR TDC",0,-271,gate("GRW_SLOTS_NEED",slots,"GRW_ESM_PRIORITY",0))
text("SLOTS_HELP","UP MAIN   RIGHT EMIT",0,-271,activeSlots)
local operate=gate("GRW_OPER",host,"GRW_EMIT_OPEN",3)
local activeOper=gate("GRW_OPER_SOI",priority,"GRW_EMIT_OPEN",3)
addPlaceholderParam("GRW_OPER_MENU",{0,0},host,{{"parameter_in_range",0,-0.5,2.5}},{"GRW_EMIT_OPEN"})
text("OPER_ENTRY","OPER",-444,307,"GRW_OPER_MENU")
text("OPER_TITLE","OPERATE",0,386,operate,large)
text("OPER_BACK","ESM",-444,307,operate)
text("OPER_ASGN","ASGN",444,-343,operate)
text("OPER_EMIT","EMIT",PB_positions[16][1],-478,operate)
local function operLine(n,x,y)
    addStrokeTextParam("GRW_OPER_TEXT"..n,nil,STROKE_FNT_DFLT_100,"CenterCenter",{x,y},operate,
        {{"text_using_parameter",0,0}},{"GRW_OPER_LINE"..n},{"%s"})
end
operLine(10,0,282)
for i,f in ipairs({{"POD",7},{"ROLE",8},{"MODE",9},{"BAND",3},{"POWER",10},{"TX",13},
                     {"CH1",20},{"CLR",19},{"CH2",17}}) do
    local x,y=((i-1)%3-1)*266,172-math.floor((i-1)/3)*162
    local pb=f[2]
    local px,py=PB_positions[pb][1],pb<=10 and 478 or -478
    if pb==3 or pb==13 then px,py=pb==3 and -449 or 449,-27 end
    text("OPER_PB"..pb,f[1],px,py,operate)
    text("OPER_NAME"..i,f[1],x,y+25,operate)
    operLine(i,x,y-22)
    box("OPER_FRAME"..i,248,112,x,y,operate)
    local hover=gate("GRW_OPER_HOVER"..i,activeOper,"GRW_OPER_CURSOR",i)
    for side=-1,1,2 do
        addStrokeLine("GRW_OPER_BAR"..i.."_"..side,78,{x+side*129,y-39},0,hover,{{"MPD_SA_SetYellowColor"}})
    end
end
local controls={
    {"FOCUS 1",8,7,"F1"},{"FOCUS 2",9,8,"F2"},{"RELEASE",18,9,"CLR"},
    {"TDOA 1",10,3,"T1"},{"WATCH",17,10,"WATCH"},{"TDOA 2",11,13,"T2"},
    {"THREAT",12,20,"TYPE"},{"SECTOR",13,19,"SECT"},{"SHARE",14,17,"SHR"}
}
for i,f in ipairs(controls) do
    local x,y=((i-1)%3-1)*269,170-math.floor((i-1)/3)*168
    local pb=f[3]
    local px,py
    if pb==3 then px,py=-448,-27 elseif pb==13 then px,py=448,-27
    else px,py=PB_positions[pb][1],pb<=10 and 478 or -478 end
    text("SLOT_PB"..pb,f[4],px,py,slots)
    text("SLOT_NAME"..i,f[1],x,y+26,slots)
    dynamic(f[2],y-24,slots,x)
    box("SLOT_FRAME"..i,220,106,x,y,slots)
    local hover=gate("GRW_SLOT_HOVER"..i,activeSlots,"GRW_SETUP_CURSOR",i)
    for side=-1,1,2 do
        addStrokeLine("GRW_SLOT_BAR"..i.."_"..side,78,{x+side*122,y-39},0,hover,{{"MPD_SA_SetYellowColor"}})
    end
end
for i=1,2 do
    local x=PB_positions[21-i][1]
    dynamic(i+14,-478,emit,x)
    box("FILTER"..i,145,44,x,-478,gate("GRW_FILTER_HOVER"..i,focus,"GRW_FILTER_CURSOR",i))
end
local function jetLine(name,x,y)
    addStrokeTextParam("GRW_JET_TEXT_"..name,nil,STROKE_FNT_DFLT_100,"CenterCenter",{x,y},emit,
        {{"text_using_parameter",0,0}},{"GRW_JET_"..name},{"%s"})
end
jetLine("LABEL",431,140)
jetLine("BUTTON",431,-27)
text("JET_CANCEL","CANCEL",431,-194,emit,STROKE_FNT_DFLT_100)
jetLine("INFO",0,-304)
for i=3,5 do
    box("JET_HOVER"..i,130,44,431,140-(i-3)*167,gate("GRW_JET_FOCUS"..i,focus,"GRW_FILTER_CURSOR",i))
end
text("EMIT_TITLE","EMIT   /   INSPECT",0,386,emit,large)
text("EMIT_PREV","PREV",PB_positions[7][1],478,emit)
text("EMIT_NEXT","NEXT",PB_positions[9][1],478,emit)
text("EMIT_SYNC","SYNC",PB_positions[17][1],-478,emit)
dynamic(7,290,emit)
text("EMIT_COLUMNS","TRACK  QUAL  BRG  EST NM",0,243,emit)
for i=1,3 do
    local y=(2-i)*160
    text("EMIT_PB"..i,"SEL",-447,y,emit)
    dynamic(2*i-1,y+24,emit)
    dynamic(2*i,y-24,emit)
    box("EMIT_BOX"..i,680,116,0,y,gate("GRW_EMIT_PICK"..i,emit,"GRW_EMIT_SELECTED",i))
    local rowFocus=gate("GRW_EMIT_ROW_FOCUS"..i,focus,"GRW_FILTER_CURSOR",0)
    local hover=gate("GRW_EMIT_HOVER"..i,rowFocus,"GRW_EMIT_ROW",i)
    for side=-1,1,2 do
        addStrokeLine("GRW_EMIT_BAR"..i.."_"..side,80,{side*358,y-40},0,hover,{{"MPD_SA_SetYellowColor"}})
    end
end
local idle=gate("GRW_JET_IDLE",emit,"GRW_JET_BUSY",0)
text("EMIT_NEED","SCS LEFT FOR TDC",0,-255,gate("GRW_EMIT_NO_SOI",idle,"GRW_ESM_PRIORITY",0))
text("EMIT_HELP","TDC SELECT   LEFT RTN",0,-255,gate("GRW_EMIT_HELP_SOI",focus,"GRW_JET_BUSY",0))
text("JET_WARN","DATA TRANSFER IN PROGRESS",0,-255,gate("GRW_JET_WARN_PH",emit,"GRW_JET_BUSY",1))
text("ESM_TITLE","ESM   /   SETUP",0,386,page,large)
for i,label in ipairs({"LINKED","PENDING","BLOCKED","TIMEOUT","CONFIRMED","READ ONLY","NO LINK","ENABLE FLIGHT","SELECT TRACK","DUPLICATE","OFF CLEARS TDOA  CONFIRM","BAND MISMATCH","STALE TRACK","QUALITY REQUIRED"}) do
    text("OPER_RESULT"..i,label,0,-268,gate("GRW_OPER_FEEDBACK_"..i,operate,"GRW_ESM_FEEDBACK",i-1))
    text("SLOT_RESULT"..i,label,0,283,gate("GRW_SLOT_FEEDBACK_"..i,slots,"GRW_ESM_FEEDBACK",i-1))
    text("ESM_RESULT"..i,label,0,292,gate("GRW_ESM_FEEDBACK_"..i,page,"GRW_ESM_FEEDBACK",i-1))
end
text("ESM_COLLECTION","COLLECTION MODE",0,216,page)
text("ESM_OBJECTIVE","ANALYSIS OBJECTIVE",-132,-50,page)
text("ESM_TOOLS","DATA",264,-50,page)
text("ESM_SA","SA",0,-433,host,large)
box("ESM_RETURN",83,42,0,-433,host)
text("ESM_NEED","SCS LEFT FOR TDC",0,-274,gate("GRW_ESM_NO_SOI",page,"GRW_ESM_PRIORITY",0))
text("ESM_HELP","SLEW    TDC SELECT",0,-274,soi)
text("ESM_LIVE","LIVE", -237,-350,host)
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
if type(log)=="table" then pcall(log.write,"GrowlerMFD",log.INFO,"page.load revision=21 left=SA") end
