-- Preserve stock connectors, animations and release events. Only change the
-- recipient on the EA-18G. Right DDI, center display and knobs are untouched.
local known, aircraft = pcall(get_aircraft_type)
if known and aircraft=="EA-18G" then
    for pb,arg in ipairs({54,55,56,57,58,59,60,61,62,63,64,65,66,67,68,69,70,72,73,75}) do
        local button=elements["pnt_"..arg]
        button.device=devices.GROWLER_MFD_TEST
        button.action={3300+pb}
        button.stop_action={3300+pb}
    end
end
if type(log)=="table" then
    pcall(log.write,"GrowlerMFD",log.INFO,"clickable r12 left_PBs="..
        (known and aircraft=="EA-18G" and "20" or "stock").." aircraft_api="..type(get_aircraft_type))
end
