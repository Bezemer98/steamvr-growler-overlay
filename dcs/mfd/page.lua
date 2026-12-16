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
local function gate(name, parent, parameter, value)
    addPlaceholderParam(name, {0,0}, parent,
        {{"parameter_in_range",0,value-0.5,value+0.5}}, {parameter})
    return name
end
local function label(name, value, x, y, parent)
    addStrokeText(name, value, STROKE_FNT_DFLT_150, "CenterCenter", {x,y}, parent)
end
local entry = gate("GRW_ENTRY",root,"GRW_L_TEST_PAGE",0)
addStrokeText("GRW_LEFT_TAC", "HSD", STROKE_FNT_DFLT_120, "LeftCenter", {-485,-194}, entry)

local plot = gate("GRW_LEFT_PLOT",root,"GRW_L_TEST_PAGE",1)
label("GRW_HSD_READY","HSD   /   HOTAS TEST",0,435,plot)
label("GRW_RETURN","TAC",-428,-194,plot)
label("GRW_FOCUS_ON","HSD CURSOR ON",0,350,gate("GRW_ON",plot,"GRW_HSD_FOCUS",1))
label("GRW_FOCUS_OFF","PRESS SCS LEFT",0,350,gate("GRW_OFF",plot,"GRW_HSD_FOCUS",0))
for i=1,9 do
    local x, y = ((i-1)%3-1)*265, 225-math.floor((i-1)/3)*210
    local id = "GRW_CELL_" .. i
    label(id,i==2 and "JAM" or "0"..i,x,y,plot)
    addStrokeBox(id.."_BOX",150,140,"CenterCenter",{x,y},
        gate(id.."_CURSOR","GRW_ON","GRW_HSD_CURSOR",i))
    addStrokeCircle(id.."_RING",51,{x,y},gate(id.."_PICK",plot,"GRW_HSD_PICK",i))
end
label("GRW_HINT","BOX CURSOR    RING SELECT",0,-310,gate("GRW_LOCKED",plot,"GRW_HSD_BEZEL",1))
label("GRW_WARN","BEZEL MAY STILL BE ACTIVE",0,-310,gate("GRW_UNLOCKED",plot,"GRW_HSD_BEZEL",0))
addStrokeTextParam("GRW_TIME", nil, STROKE_FNT_DFLT_120, "CenterCenter", {0,-367}, plot,
    {{"text_using_parameter",0,0}}, {"GRW_L_TEST_SECONDS"}, {"TEST   %03.0f S"})

-- Fixed pool of CJS strokes. The cockpit supplies only numeric display values.
local jam = gate("GRW_JAM_PLOT",root,"GRW_L_TEST_PAGE",2)
local function small(n,text,x,y,parent)
    addStrokeText(n,text,STROKE_FNT_DFLT_120,"CenterCenter",{x,y},parent)
end
local function option(id,parameter,value,text,x,y,parent)
    local name=id.."_"..value
    small(name,text,x,y,gate(name.."_G",parent,parameter,value))
end
local function number(id,param,format,x,y,parent)
    addStrokeTextParam(id,nil,STROKE_FNT_DFLT_120,"CenterCenter",{x,y},parent,
        {{"text_using_parameter",0,0}}, {param}, {format})
end
label("GRW_JAM_READY","JAM",0,427,jam)
for i,state in ipairs({"LINK","LIVE","LOST","TEST"}) do
    option("J_LINK","GRW_JAM_LINK",i-1,state,203,427,jam)
end
small("J_WARN","BEZEL",-205,427,gate("J_WARN_G",jam,"GRW_HSD_BEZEL",0))
local on=gate("J_FOCUS",jam,"GRW_HSD_FOCUS",1)
small("J_OFF","PRESS SCS LEFT",0,353,gate("J_NO_FOCUS",jam,"GRW_HSD_FOCUS",0))
local messages={"SLEW MOVE    TDC EDIT","L R CHANGE   TDC APPLY   U D CANCEL",
    "WAITING FOR PANEL","FIELD LOCKED","UPDATED","EDIT REJECTED","TIMEOUT   CHECK PANEL",
    "TDC RETURN TO HSD","NO POD DATA"}
for i,msg in ipairs(messages) do option("J_MSG","GRW_JAM_MSG",i-1,msg,0,353,on) end
local rows={123,41,-41,-123,-239,-289}
for i,text in ipairs({"MODE","BAND","POWER","ROLE","HEAT","CH"}) do
    small("J_LABEL_"..i,text,-393,rows[i],jam)
end
small("J_TAC","TAC",-435,-184,jam)
local choices={{"BARRAGE","DECEPTION"},{"VHF UHF","L S","C","X","KU"},
    {"LOW","MID","HIGH"},{"ATTACK","PROTECT"}}
for col=1,3 do
    local x=-195+(col-1)*251
    local id="J_C"..col
    local key="GRW_JAM_"..col.."_"
    local pod=id.."_DATA"
    addPlaceholderParam(pod,{0,0},jam,{{"parameter_in_range",0,0.5,99.5}},{key.."1"})
    option(id.."_EMPTY",key.."1",0,"EMPTY",x,248,jam)
    addStrokeBox(id.."_CARD",233,610,"CenterCenter",{x,-12},pod)
    addStrokeBox(id.."_HEAD",233,122,"CenterCenter",{x,232},pod)
    number(id.."_ID",key.."1","P%d",x,252,pod)
    for k,title in ipairs({"99 LOW","99 HIGH","249 MID"}) do
        option(id.."_TYPE",key.."2",k,title,x,205,pod)
    end
    for row,items in ipairs(choices) do
        local at=(row-1)*3+col
        local y=rows[row]
        local name="J_CELL_"..at
        option(name,key..(row+2),0,"---",x,y,pod)
        for i,v in ipairs(items) do option(name,key..(row+2),i,v,x,y,pod) end
        addStrokeBox(name.."_BOX",204,62,"CenterCenter",{x,y},
            gate(name.."_G",on,"GRW_JAM_CELL",at))
        addStrokeBox(name.."_EDIT",216,74,"CenterCenter",{x,y},
            gate(name.."_E",on,"GRW_JAM_EDIT",at))
    end
    number(id.."_HEAT",key.."7","%d%%",x,rows[5],pod)
    number(id.."_USED",key.."8","%d",x-40,rows[6],pod)
    small(id.."_SLASH","/",x,rows[6],pod)
    number(id.."_CAP",key.."9","%d",x+40,rows[6],pod)
end
small("J_BACK","HSD",0,-367,jam)
addStrokeBox("J_BACK_BOX",174,52,"CenterCenter",{0,-367},gate("J_BACK_G",on,"GRW_JAM_CELL",13))
trace("page.ready left TAC elements registered revision=7 JAM")
