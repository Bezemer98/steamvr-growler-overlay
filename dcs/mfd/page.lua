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
    label(id,"0"..i,x,y,plot)
    addStrokeBox(id.."_BOX",150,140,"CenterCenter",{x,y},
        gate(id.."_CURSOR","GRW_ON","GRW_HSD_CURSOR",i))
    addStrokeCircle(id.."_RING",51,{x,y},gate(id.."_PICK",plot,"GRW_HSD_PICK",i))
end
label("GRW_HINT","BOX CURSOR    RING SELECT",0,-310,gate("GRW_LOCKED",plot,"GRW_HSD_BEZEL",1))
label("GRW_WARN","BEZEL MAY STILL BE ACTIVE",0,-310,gate("GRW_UNLOCKED",plot,"GRW_HSD_BEZEL",0))
addStrokeTextParam("GRW_TIME", nil, STROKE_FNT_DFLT_120, "CenterCenter", {0,-367}, plot,
    {{"text_using_parameter",0,0}}, {"GRW_L_TEST_SECONDS"}, {"TEST   %03.0f S"})
trace("page.ready left TAC elements registered revision=6")
