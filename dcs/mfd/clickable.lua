-- Preserve stock connectors, animations and release events. Only change the
-- recipient on the EA-18G. Center display and knobs are untouched.
local known, aircraft = pcall(get_aircraft_type)
if known and aircraft=="EA-18G" then
    for pb,arg in ipairs({54,55,56,57,58,59,60,61,62,63,64,65,66,67,68,69,70,72,73,75}) do
        local button=elements["pnt_"..arg]
        button.device=devices.GROWLER_MFD_TEST
        button.action={3300+pb}
        button.stop_action={3300+pb}
    end
    for pb=1,20 do
        local button=elements["pnt_"..(78+pb)]
        button.device=devices.GROWLER_MFD_TEST
        button.action={3500+pb}
        button.stop_action={3500+pb}
    end
end
if type(log)=="table" then
    pcall(log.write,"GrowlerMFD",log.INFO,"clickable r18 each_DDI_PBs="..
        (known and aircraft=="EA-18G" and "20" or "stock").." aircraft_api="..type(get_aircraft_type))
end
