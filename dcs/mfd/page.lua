-- Appended only to HSI main. AMPCD outline/DMC passes also load that file.
if type(MDG_init_specifics)~="string" or not MDG_init_specifics:match("MDI_left_specifics%.lua$") then return end
local function gate(name,parent,param,n)
    addPlaceholderParam(name,{0,0},parent,{{"parameter_in_range",0,n-0.5,n+0.5}},{param})
    return name
end
local small,medium,large=STROKE_FNT_DFLT_100,STROKE_FNT_DFLT_120,STROKE_FNT_DFLT_150
local function text(id,value,x,y,parent,font)
    addStrokeText("GRW_"..id,value,font or medium,"CenterCenter",{x,y},parent)
end
local function readout(key,x,y,parent,font)
    addStrokeTextParam("GRW_"..key,nil,font or medium,"CenterCenter",{x,y},parent,
        {{"text_using_parameter",0,0}},{"GRW_"..key},{"%s"})
end
local function box(id,w,h,x,y,parent)
    addStrokeBox("GRW_"..id,w,h,"CenterCenter",{x,y},parent)
end
local function bars(id,w,x,y,parent)
    for side=-1,1,2 do
        addStrokeLine("GRW_BAR"..id.."_"..side,40,{x+side*w,y-20},0,parent,{{"MPD_HSI_GRID_SetYellowColor"}})
    end
end

local root=gate("GRW_HSI_ROOT",nil,"GRW_L_TEST_ENABLED",1)
text("HSI_READY","EW",-455,438,root)
addPlaceholder("GRW_HSI_SOI",{0,0},root,{{"TDC_assignedDisplay"}})
text("HSI_PRIORITY","+",-412,438,"GRW_HSI_SOI")
-- Inherit the stock main-menu visibility. MODE, VEC and ACL own their PB1.
local entry=gate("GRW_HSI_MENU","HSI_Main_Root_PB_1_5","GRW_L_TEST_ENABLED",1)
text("ESM_ENTRY","EW",-462,PB_positions[1][2],gate("GRW_HSI_FREE",entry,"GRW_HSI_ACL",0))
-- Keep ACL and the native top-row submenus available.
local alternate=gate("GRW_ALT_ACL",entry,"GRW_HSI_ACL",1)
addPlaceholder("GRW_ALT_MAIN",{0,0},alternate,{{"MPD_HSI_PB_Label_Main_PB_6_10",0}})
text("EW_ALT","EW",PB_positions[7][1],475,gate("GRW_ALT_FREE","GRW_ALT_MAIN","GRW_HSI_UPDATE",0))
text("EW_HOLD","HOLD EW",PB_positions[7][1],424,gate("GRW_ALT_BUSY","GRW_ALT_MAIN","GRW_HSI_UPDATE",1),small)
local host=gate("GRW_ESM_PAGE",root,"GRW_ESM_OPEN",1)
local priority=gate("GRW_LEFT_SOI",host,"GRW_ESM_PRIORITY",1)
local esm=gate("GRW_BUILD",host,"GRW_EMIT_OPEN",0)
local emit=gate("GRW_EMIT",host,"GRW_EMIT_OPEN",1)
local data=gate("GRW_DATA",host,"GRW_EMIT_OPEN",2)
local jam=gate("GRW_JAM",host,"GRW_EMIT_OPEN",3)
local mon=gate("GRW_MON",host,"GRW_EMIT_OPEN",4)
local filter={[20]=1,[19]=2,[12]=3,[15]=4,[14]=5,[13]=6}
local listPriority=gate("GRW_LIST_SOI",priority,"GRW_EMIT_OPEN",1)
local active={[7]=esm,[8]=jam,[9]=mon,[10]=data,[6]=gate("GRW_HSD_TAB",host,"GRW_R_MAP_OPEN",1)}
for pb=1,20 do
    if pb~=18 then
        local x,y=PB_positions[pb][1],PB_positions[pb][2]
        local side=math.abs(x)==500
        if side then x=x*0.86 else y=y*0.95 end
        readout("PB"..pb,x,y,host,side and small or medium)
        if active[pb] then box("TAB"..pb,112,42,x,y,active[pb]) end
        bars(pb,side and 68 or 73,x,y,gate("GRW_HOVER"..pb,priority,"GRW_LEFT_CURSOR",pb))
        if filter[pb] then
            bars("LIST"..pb,side and 68 or 73,x,y,gate("GRW_FILTER"..pb,listPriority,"GRW_FILTER_CURSOR",filter[pb]))
        end
    end
end
readout("LEFT_TITLE",0,392,host,large)
readout("LEFT_SEL",0,320,host,small)
addStrokeLine("GRW_RULE",690,{-345,274},-90,host)
readout("LEFT_TX",-285,-371,host)
readout("LEFT_FEEDBACK",87,-371,host,small)
local unlocked=gate("GRW_UNLOCKED",host,"GRW_TRANSFER_LOCK",0)
text("RETURN","HSI",0,-429,unlocked)
box("RETURN_BOX",100,40,0,-429,unlocked)

-- F1/F2 and TD1/TD2 flank the live quality ladder.
for i=1,4 do
    local x,y=i<=2 and -274 or 274,i%2==1 and 140 or -194
    readout("EMIT_LINE"..(7+i),x,y,esm,small)
end
text("QUALITY_LABEL","TRACK QUALITY",0,196,esm,small)
readout("QUALITY",0,108,esm,STROKE_FNT_DFLT_200)
for i=1,5 do
    local x=(i-3)*73
    box("STEP"..i,54,18,x,24,esm)
    local fill="GRW_STEP_ON"..i
    addPlaceholderParam(fill,{0,0},esm,{{"parameter_in_range",0,i-0.5,5.5}},{"GRW_QUALITY_LEVEL"})
    for j=-1,1 do addStrokeLine(fill.."_"..j,49,{x-24,24+j*4},-90,fill) end
    local mark=gate("GRW_AIM"..i,esm,"GRW_GOAL_LEVEL",i)
    addStrokeLine("GRW_AIM_L"..i,23,{x-16,-19},-45,mark)
    addStrokeLine("GRW_AIM_R"..i,23,{x+16,-19},45,mark)
end
readout("OBJECTIVE",0,-81,esm,large)
readout("BUILD_HINT",0,-178,esm)
readout("BUILD_STATUS",0,-275,esm)

readout("POD_TITLE",0,209,jam,large)
readout("POD_STATE",0,142,jam,small)
readout("POD_METHOD",0,55,jam)
readout("POD_BAND",0,-12,jam)
readout("POD_HINT",0,-108,jam)
for i=1,2 do readout("CHANNEL"..i,0,-137-i*67,jam,small) end

for i=1,3 do
    local y=PB_positions[5-i][2]
    readout("MON_LINE"..i,0,y+26,mon)
    readout("MON_DETAIL"..i,0,y-26,mon)
    local alert=gate("GRW_ALERT_PH"..i,mon,"GRW_MON_ALERT"..i,1)
    box("ALERT"..i,676,122,0,y,alert)
    addStrokeLine("GRW_CAUTION"..i,122,{-331,y-61},0,alert,{{"MPD_HSI_GRID_SetYellowColor"}})
end
readout("MON_HINT",0,-302,mon,small)

for i,key in ipairs({"THREAT","SECTOR","SHARE","WATCH","FILTER","RANGE"}) do
    local x=i<=3 and -186 or 186
    local y=PB_positions[({4,3,2,12,14,15})[i]][2]
    if i==6 then y=y+59 end
    text("DATA_KEY"..i,key,x,y+22,data,small)
    readout("EMIT_LINE"..({12,13,14,17,15,16})[i],x,y-22,data)
end

readout("EMIT_LINE7",0,231,emit,small)
local rows=gate("GRW_ROW_PRIORITY",listPriority,"GRW_FILTER_CURSOR",0)
for i=1,3 do
    local y=PB_positions[5-i][2]
    readout("EMIT_LINE"..(2*i-1),0,y+23,emit)
    readout("EMIT_LINE"..(2*i),0,y-23,emit,small)
    box("EMIT_BOX"..i,610,108,0,y,gate("GRW_EMIT_PICK"..i,emit,"GRW_EMIT_SELECTED",i))
    bars("ROW"..i,330,0,y,gate("GRW_EMIT_HOVER"..i,rows,"GRW_EMIT_ROW",i))
end
readout("JET_INFO",0,-294,emit,small)
if type(log)=="table" then pcall(log.write,"GrowlerMFD",log.INFO,"page.load revision=24 left=HSI") end
