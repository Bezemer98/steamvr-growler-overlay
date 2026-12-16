-- GrowlerMFD resolved input r6. Inserted locally before DCS registers combos.
-- Keep the profile database and combo/filter tables intact.
local function growlerResolvedInput(layer, kind, commands, profileName, modifiers)
    if layer ~= "Unit EA-18G" and layer ~= "EA-18G" then return commands end
    local logger = log
    if not logger then
        local ok, module = pcall(require, "log")
        if ok then logger = module end
    end
    local function trace(message)
        local line = "loader r6 layer=" .. layer .. " " .. kind .. " " .. message
        if type(logger) == "table" and type(logger.write) == "function" and
           pcall(logger.write, "GrowlerMFD", logger.INFO, line) then return end
        if type(print) == "function" then pcall(print, "GrowlerMFD " .. line) end
    end

    local axis = kind == "axes"
    -- Probe only the observed VPC hat layout. Never infer a control from the
    -- controller name alone or use two matching controllers interchangeably.
    local function findThrottle()
        local keys = axis and InputData.getProfileKeyCommands(profileName) or commands
        local hat = {[3005]="JOY_BTN20",[3006]="JOY_BTN18",[3008]="JOY_BTN17",[3045]="JOY_BTN16"}
        local found = {}
        for _, row in ipairs(keys) do
            if row.cockpit_device_id == 13 and hat[row.down] then
                for device, combos in pairs(row.combos or {}) do
                    if device:gsub(" %{[^}]+%}$","") == "LEFT VPC Throttle MT-50CM3" then
                        for _, combo in ipairs(combos) do
                            if combo.valid and combo.key == hat[row.down] and not next(combo.reformers or {}) then
                                found[device] = found[device] or {}
                                found[device][row.down] = true
                            end
                        end
                    end
                end
            end
        end
        local match
        for device, seen in pairs(found) do
            if seen[3005] and seen[3006] and seen[3008] and seen[3045] then
                if match then return nil end
                match = device
            end
        end
        return match
    end

    local function reserved(device, key)
        for _, row in ipairs(commands) do
            for _, combo in ipairs((row.combos or {})[device] or {}) do
                if combo.key == key then return "assigned" end
            end
        end
        for _, modifier in pairs(modifiers) do
            if modifier.deviceName == device and modifier.key == key then return "modifier" end
        end
        if not InputUtils.getInputEvent(key) then return "unknown_event" end
        if InputData.getKeyIsInUseInUiLayer(device, key) then return "ui_layer" end
    end

    -- These independent test actions are never forwarded to native controls.
    -- BTN19 is the gap in the hat. The CJS MT-50CM3 template suggests the TDC.
    local probeStage = "layout"
    local function probes(occupied)
        local extra = {}
        local device = findThrottle()
        if not device then
            trace("probe skipped reason=no_unique_vpc_layout")
            return extra
        end
        local function candidate(native, key, id)
            probeStage = "check_"..key
            local reason = occupied[native] and "existing_controller_binding" or reserved(device, key)
            if reason then
                trace("probe skipped input="..key.." reason="..reason)
                return
            end
            local combo = {key=key,valid=true}
            local row = {cockpit_device_id=83,combos={[device]={combo}}}
            if axis then
                probeStage = "filter_"..key
                combo.filter = InputData.createAxisFilter({invert=key=="JOY_Y",deadzone=0.03})
                row.action = id
            else
                row.down, row.up, row.value_down, row.value_up = id, id, 1, 0
            end
            extra[#extra+1] = row
            trace("probe candidate input="..key.." code="..id.." scope=HSD")
        end
        if axis then
            candidate(3044,"JOY_X",3117)
            candidate(3043,"JOY_Y",3118)
        else
            candidate(3007,"JOY_BTN19",3111)
            candidate(3023,"JOY_BTN13",3116)
        end
        return extra
    end

    local function resolve()
        -- Require the matching EA-18G test profile, even on another Saved Games instance.
        local target
        for _, c in ipairs(commands) do
            if c.growler_hsd_rev == 6 and c.cockpit_device_id == 83 and
               ((axis and c.action == 3010) or (not axis and c.down == 3001)) then
                target = c.cockpit_device_id
                break
            end
        end
        if not target then
            trace("bypass reason=missing_profile_marker")
            return commands
        end

        -- IDs verified against the pinned CJS command_defs.lua and devices.lua.
        local mapping = axis and {
            [3044]={3107,"TDC-X"}, [3043]={3108,"TDC-Y"}
        } or {
            [3007]={3101,"SCS-left"}, [3021]={3102,"TDC-left"},
            [3022]={3103,"TDC-right"}, [3019]={3104,"TDC-up"},
            [3020]={3105,"TDC-down"}, [3023]={3106,"TDC-depress"}
        }
        local out, seen, occupied, count = {}, {}, {}, 0
        for i, c in ipairs(commands) do
            out[i] = c
            local native = axis and c.action or c.down
            local route = c.cockpit_device_id == 13 and mapping[native]
            if route then
                if seen[native] or (not axis and (c.up ~= native or c.pressed ~= nil
                   or c.value_down ~= 1 or c.value_up ~= 0)) then
                    trace("bypass reason=unexpected_row native=" .. native)
                    return commands
                end
                seen[native] = true
                local copy = {}
                for k,v in pairs(c) do copy[k] = v end
                copy.cockpit_device_id = target
                if axis then copy.action = route[1] else copy.down,copy.up = route[1],route[1] end
                out[i] = copy
                count = count+1
                local valid, other, keyboard, controller = 0, 0, 0, 0
                for device, combos in pairs(c.combos or {}) do
                    for _, combo in ipairs(combos) do
                        if combo.valid then valid = valid+1 else other = other+1 end
                        if device == "Keyboard" then
                            if combo.valid then keyboard = keyboard+1 end
                        else
                            occupied[native] = true
                            if combo.valid then controller = controller+1 end
                        end
                    end
                end
                trace("match=" .. route[2] .. " native=13/" .. native .. " test=" ..
                    target .. "/" .. route[1] .. " valid=" .. valid .. " invalid=" .. other ..
                    " keyboard="..keyboard.." nonkeyboard="..controller)
            end
        end
        for native, route in pairs(mapping) do
            if not seen[native] then
                trace("bypass reason=missing_row action=" .. route[2])
                return commands
            end
        end
        local ok, extra = pcall(probes, occupied)
        if ok then
            for _, row in ipairs(extra) do out[#out+1] = row end
        else
            trace("probe skipped reason=compatibility_check_failed stage="..probeStage)
        end
        trace("routed=" .. count .. " probes=" .. (#out-#commands))
        return out
    end
    local ok, result = pcall(resolve)
    if ok then return result end
    trace("bypass reason=resolution_error")
    return commands
end
