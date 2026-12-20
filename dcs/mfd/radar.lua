-- Appended inside the pinned RDR main PB subset. The aircraft owns the priority diamond.
if type(MDG_init_specifics) ~= "string" or not MDG_init_specifics:match("MDI_right_specifics%.lua$") then return end
local function enabled(name, parent)
    addPlaceholderParam(name, {0,0}, parent, {{"parameter_in_range",0,0.5,1.5}}, {"GRW_L_TEST_ENABLED"})
    return name
end
local root = enabled("GRW_R_ROOT")
addStrokeText("GRW_R_READY", "EW", STROKE_FNT_DFLT_120, "CenterCenter", {-445,455}, root)
addPlaceholder("GRW_R_SOI", {0,0}, root, {{"TDC_assignedDisplay"}})
addStrokeBox("GRW_R_BOX", 90, 38, "CenterCenter", {-434,455}, "GRW_R_SOI")
addStrokeText("GRW_R_PRIORITY", "+", STROKE_FNT_DFLT_100, "CenterCenter", {-405,455}, "GRW_R_SOI")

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
-- HSD graphics are native DDI strokes under the right radar priority root.
local map=gate("GRW_MAP_PAGE",root,"GRW_R_MAP_OPEN",1)
local live=gate("GRW_MAP_PLOT",map,"GRW_MAP_LIVE",1)
local function caption(key,x,y,parent,font)
    local name=key=="TITLE" and "GRW_MAP_HEADER" or "GRW_MAP_TEXT_"..key
    addStrokeTextParam(name,nil,font or STROKE_FNT_DFLT_120,"CenterCenter",{x,y},parent or map,
        {{"text_using_parameter",0,0}},{"GRW_MAP_"..key},{"%s"})
end
caption("TITLE",-218,405,map,STROKE_FNT_DFLT_100)
caption("STATUS",218,405,map,STROKE_FNT_DFLT_100)
caption("DETAIL",0,-417,map,STROKE_FNT_DFLT_100)
caption("EXP",PB_positions[8][1],478)
caption("VIEW",PB_positions[9][1],478)
caption("DCL",PB_positions[10][1],478)
caption("DL",PB_positions[20][1],-478)
caption("GUIDE",PB_positions[19][1],-478)
for _,f in ipairs({{"RDR",6},{"INFO",4},{"FIT",7},{"IN",3},{"OUT",2},{"PREV",13},{"NEXT",12},
                    {"SYNC",17}}) do
    local pb=f[2]
    local x,y=PB_positions[pb][1],PB_positions[pb][2]
    if pb<=5 then x=-446 elseif pb<=10 then y=478 elseif pb<=15 then x=446 else y=-478 end
    text("MAP_PB"..pb,f[1],x,y,map)
end
-- Match the two native projections in device.lua.
for offset=0,1 do
    local ring=gate("GRW_MAP_RINGS"..offset,live,"GRW_MAP_OFFSET",offset)
    local cy=offset==1 and -179.08 or 0
    for j=1,2 do
        local r=(offset==1 and 384.8 or 370.62)*j/2
        for i=0,63 do
            local a,b=math.pi*i/32,math.pi*(i+1)/32
            local x,y=r*math.sin(a),cy+r*math.cos(a)
            if offset==0 or (y>=-380 and cy+r*math.cos(b)>=-380) then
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
    local friend=gate("GRW_MAP_FRIEND_PH"..i,ph,"GRW_MAP_FRIEND"..i,1)
    addStrokeLine("GRW_MAP_FRIEND_BAR"..i,62,{-31,-15},-90,friend,{{"MPD_RDR_EADI_SetYellowColor"}})
end
local assignedMap=gate("GRW_MAP_SOI","GRW_R_SOI","GRW_R_MAP_OPEN",1)
local cross=moving("GRW_MAP_CURSOR",assignedMap,"CX","CY")
for side=-1,1,2 do
    addStrokeLine("GRW_MAP_BAR"..side,40,{side*39,-20},0,cross,{{"MPD_RDR_EADI_SetYellowColor"}})
end
if type(log)=="table" then pcall(log.write,"GrowlerMFD",log.INFO,"page.load revision=24 right=RDR motion_scale="..tostring(motionScale)) end
