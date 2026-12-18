-- GrowlerMFD resolved input r18. Inserted locally before DCS registers combos.
-- Keep the profile database and combo/filter tables intact.
local function growlerResolvedInput(layer, kind, commands, profileName, modifiers)
    if layer ~= "Unit EA-18G" and layer ~= "EA-18G" then return commands end
    local logger = log
    if not logger then
        local ok, module = pcall(require, "log")
        if ok then logger = module end
    end
    local function trace(message)
        local line = "loader r18 layer=" .. layer .. " " .. kind .. " " .. message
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

    -- Only fill gaps verified on the r6 throttle layout. Register directly
    -- with CJS, so the same control follows priority across all EA-18G pages.
    local checkStage = "layout"
    local function additions(occupied)
        local extra = {}
        local device = findThrottle()
        if not device then
            trace("binding skipped reason=no_unique_vpc_layout")
            return extra
        end
        local function candidate(native, key)
            checkStage = "check_"..key
            local reason = occupied[native] and "existing_controller_binding" or reserved(device, key)
            if reason then
                trace("binding skipped input="..key.." reason="..reason)
                return
            end
            local combo = {key=key,valid=true}
            local row = {cockpit_device_id=13,combos={[device]={combo}}}
            if axis then
                checkStage = "filter_"..key
                combo.filter = InputData.createAxisFilter({invert=key=="JOY_Y",deadzone=0.03})
                row.action = native
            else
                row.down, row.up, row.value_down, row.value_up = native, native, 1, 0
            end
            extra[#extra+1] = {command=row, key=key, native=native}
        end
        if axis then
            candidate(3044,"JOY_X")
            candidate(3043,"JOY_Y")
        else
            candidate(3007,"JOY_BTN19")
            candidate(3023,"JOY_BTN13")
        end
        return extra
    end

    local function resolve()
        -- Require the matching EA-18G test profile, even on another Saved Games instance.
        local marked
        for _, c in ipairs(commands) do
            if c.growler_hsd_rev == 12 and c.cockpit_device_id == 13 and
               ((axis and c.action == 3044) or (not axis and c.down == 3007)) then
                marked = true
                break
            end
        end
        if not marked then
            trace("bypass reason=missing_profile_marker")
            return commands
        end

        -- IDs verified against the pinned CJS command_defs.lua and devices.lua.
        local mapping = axis and {
            [3044]="TDC-X", [3043]="TDC-Y"
        } or {
            [3005]="SCS-forward", [3006]="SCS-aft", [3007]="SCS-left",
            [3008]="SCS-right", [3045]="SCS-depress", [3021]="TDC-left", [3022]="TDC-right",
            [3019]="TDC-up", [3020]="TDC-down", [3023]="TDC-depress"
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
                trace("match=" .. route .. " native=13/" .. native .. " valid=" .. valid .. " invalid=" .. other ..
                    " keyboard="..keyboard.." nonkeyboard="..controller)
            end
        end
        for native, route in pairs(mapping) do
            if not seen[native] then
                trace("bypass reason=missing_row action=" .. route)
                return commands
            end
        end
        local ok, extra = pcall(additions, occupied)
        if ok then
            for _, entry in ipairs(extra) do
                out[#out+1] = entry.command
                trace("binding added input="..entry.key.." native=13/"..entry.native.." scope=EA-18G")
            end
        else
            trace("binding skipped reason=compatibility_check_failed stage="..checkStage)
        end
        -- SCS stays entirely native. Only the marked EA-18G layer gets
        -- temporary copies, after DCS has resolved all saved command hashes.
        local hotas = axis and {[3044]=3107,[3043]=3108} or {
            [3021]=3102,[3022]=3103,[3019]=3104,[3020]=3105,[3023]=3106,[3013]=3109
        }
        local routed, bezel, rightCount = 0, 0, 0
        for i,row in ipairs(out) do
            local native = axis and row.action or row.down
            local right = row.cockpit_device_id==36
            local pb = not axis and (row.cockpit_device_id==35 or right) and type(native)=="number"
                and native>=3011 and native<=3030
            local code = pb and ((right and 3400 or 3200)+native-3010) or (row.cockpit_device_id==13 and hotas[native])
            if code then
                if not axis and (row.up~=native or row.pressed~=nil or row.value_down~=1 or row.value_up~=0) then
                    trace("bypass reason=unsupported_button native="..native)
                    return commands
                end
                local copy = {}
                for k,v in pairs(row) do copy[k]=v end
                copy.cockpit_device_id=83
                if axis then copy.action=code else copy.down,copy.up=code,code end
                out[i]=copy
                if pb and right then rightCount=rightCount+1
                elseif pb then bezel=bezel+1 else routed=routed+1 end
            end
        end
        trace("native_SCS=true checked="..count.." added="..(#out-#commands)..
              " routed_hotas="..routed.." left_PBs="..bezel.." right_PBs="..rightCount.." device=83")
        return out
    end
    local ok, result = pcall(resolve)
    if ok then return result end
    trace("bypass reason=resolution_error")
    return commands
end
