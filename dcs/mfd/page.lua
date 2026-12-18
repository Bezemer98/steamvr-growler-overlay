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
addPlaceholderParam(formats,{0,0},host,{{"parameter_in_range",0,-0.5,2.5}},{"GRW_EMIT_OPEN"})
dynamic(0,339,formats)
text("MAP_TAB","HSD",PB_positions[6][1],478,formats)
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
    local hover=gate("GRW_EMIT_HOVER"..i,focus,"GRW_EMIT_ROW",i)
    for side=-1,1,2 do
        addStrokeLine("GRW_EMIT_BAR"..i.."_"..side,80,{side*358,y-40},0,hover,{{"MPD_SA_SetYellowColor"}})
    end
end
text("EMIT_NEED","SCS LEFT FOR TDC",0,-274,gate("GRW_EMIT_NO_SOI",emit,"GRW_ESM_PRIORITY",0))
text("EMIT_HELP","TDC SELECT   LEFT ESM",0,-274,focus)
text("ESM_TITLE","ESM   /   SETUP",0,386,page,large)
for i,label in ipairs({"LINKED","PENDING","BLOCKED","TIMEOUT","CONFIRMED","READ ONLY","NO LINK","ENABLE FLIGHT","SELECT TRACK","DUPLICATE","OFF CLEARS TDOA  CONFIRM"}) do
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
-- HSD graphics are native DDI strokes under the same SA priority root.
local map=gate("GRW_MAP_PAGE",host,"GRW_EMIT_OPEN",3)
local live=gate("GRW_MAP_PLOT",map,"GRW_MAP_LIVE",1)
local function caption(key,x,y,parent,font)
    local name=key=="TITLE" and "GRW_MAP_HEADER" or "GRW_MAP_TEXT_"..key
    addStrokeTextParam(name,nil,font or STROKE_FNT_DFLT_120,"CenterCenter",{x,y},parent or map,
        {{"text_using_parameter",0,0}},{"GRW_MAP_"..key},{"%s"})
end
caption("TITLE",0,398,map,large)
caption("STATUS",0,348)
caption("DETAIL",0,-305,map,STROKE_FNT_DFLT_100)
caption("EXP",PB_positions[8][1],478)
caption("VIEW",PB_positions[9][1],478)
caption("DCL",PB_positions[10][1],478)
caption("DL",PB_positions[20][1],-478)
caption("GUIDE",PB_positions[19][1],-478)
for _,f in ipairs({{"ESM",6},{"INFO",4},{"FIT",7},{"IN",3},{"OUT",13},{"PREV",2},{"NEXT",12},
                    {"SYNC",17},{"EMIT",16},{"ASGN",15}}) do
    local pb=f[2]
    local x,y=PB_positions[pb][1],PB_positions[pb][2]
    if pb<=5 then x=-446 elseif pb<=10 then y=478 elseif pb<=15 then x=446 else y=-478 end
    text("MAP_PB"..pb,f[1],x,y,map)
end
-- Match the two native projections at 1.25 DDI units per panel pixel.
for offset=0,1 do
    local ring=gate("GRW_MAP_RINGS"..offset,live,"GRW_MAP_OFFSET",offset)
    local cy=offset==1 and -151.25 or 0
    for j=1,2 do
        local r=(offset==1 and 325 or 266.25)*j/2
        for i=0,63 do
            local a,b=math.pi*i/32,math.pi*(i+1)/32
            local x,y=r*math.sin(a),cy+r*math.cos(a)
            if offset==0 or (y>=-263 and cy+r*math.cos(b)>=-263) then
                addStrokeLine("GRW_MAP_RING"..offset.."_"..j.."_"..i,2*r*math.sin(math.pi/64),
                    {x,y},-90-math.deg((a+b)/2),ring)
            end
        end
    end
end
-- Static init_pos is in DDI units. Parameter controllers translate in
-- indicator space, so convert each displacement exactly once, like CJS FLIR.
local motionScale=GetScale()
local function moving(name,parent,x,y,count,i,angle)
    local params={"GRW_MAP_"..x,"GRW_MAP_"..y}
    local c={{"move_left_right_using_parameter",0,motionScale},{"move_up_down_using_parameter",1,motionScale}}
    if count then
        params[3]="GRW_MAP_"..count
        c[3]={"parameter_in_range",2,i-.5,221}
    end
    if angle then params[4]="GRW_MAP_"..angle; c[4]={"rotate_using_parameter",3,1} end
    addPlaceholderParam(name,{0,0},parent,c,params)
    return name
end
for i=1,220 do
    local ph=moving("GRW_MAP_SEG"..i,live,"LX"..i,"LY"..i,"STROKES",i,"LA"..i)
    addStrokeLine("GRW_MAP_LINE"..i,12,{0,-6},0,ph)
end
for i=1,12 do
    local point=moving("GRW_MAP_POINT"..i,live,"PX"..i,"PY"..i,"COUNT",i)
    addStrokeLine("GRW_MAP_CROSS_V"..i,14,{0,-7},0,point)
    addStrokeLine("GRW_MAP_CROSS_H"..i,14,{-7,0},-90,point)
    local ph=moving("GRW_MAP_CONTACT"..i,live,"X"..i,"Y"..i,"COUNT",i)
    caption("ID"..i,0,0,ph,STROKE_FNT_DFLT_100)
    box("MAP_PICK"..i,64,32,0,0,gate("GRW_MAP_INSPECT"..i,ph,"GRW_MAP_FLAG"..i,2))
    addStrokeLine("GRW_MAP_ACTIVE"..i,32,{-16,-16},-90,gate("GRW_MAP_ASSIGNED"..i,ph,"GRW_MAP_FLAG"..i,1))
end
for i=1,10 do
    local ph=moving("GRW_MAP_LABEL"..i,live,"TX"..i,"TY"..i,"TAGS",i)
    caption("TAG"..i,0,0,ph,STROKE_FNT_DFLT_100)
end
local assignedMap=gate("GRW_MAP_SOI",priority,"GRW_EMIT_OPEN",3)
local cross=moving("GRW_MAP_CURSOR",assignedMap,"CX","CY")
for side=-1,1,2 do
    addStrokeLine("GRW_MAP_BAR"..side,40,{side*39,-20},0,cross,{{"MPD_SA_SetYellowColor"}})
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
if type(log)=="table" then pcall(log.write,"GrowlerMFD",log.INFO,"page.load revision=17 left=SA motion_scale="..tostring(motionScale)) end
