-- GrowlerMFD resolved input r5. Inserted locally before DCS registers combos.
-- Keep the profile database and combo/filter tables intact.
local function growlerResolvedInput(layer, kind, commands)
    if layer ~= "Unit EA-18G" and layer ~= "EA-18G" then return commands end
    local logger = log
    if not logger then
        local ok, module = pcall(require, "log")
        if ok then logger = module end
    end
    local function trace(message)
        local line = "loader r5 layer=" .. layer .. " " .. kind .. " " .. message
        if type(logger) == "table" and type(logger.write) == "function" and
           pcall(logger.write, "GrowlerMFD", logger.INFO, line) then return end
        if type(print) == "function" then pcall(print, "GrowlerMFD " .. line) end
    end

    local function resolve()
        -- Require the matching EA-18G test profile, even on another Saved Games instance.
        local axis = kind == "axes"
        local target
        for _, c in ipairs(commands) do
            if c.growler_hsd_rev == 5 and c.cockpit_device_id == 83 and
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
        local out, seen, count = {}, {}, 0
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
                local valid, other = 0, 0
                for _, combos in pairs(c.combos or {}) do
                    for _, combo in ipairs(combos) do
                        if combo.valid then valid = valid+1 else other = other+1 end
                    end
                end
                trace("match=" .. route[2] .. " native=13/" .. native .. " test=" ..
                    target .. "/" .. route[1] .. " valid=" .. valid .. " invalid=" .. other)
            end
        end
        for native, route in pairs(mapping) do
            if not seen[native] then
                trace("bypass reason=missing_row action=" .. route[2])
                return commands
            end
        end
        trace("routed=" .. count)
        return out
    end
    local ok, result = pcall(resolve)
    if ok then return result end
    trace("bypass reason=resolution_error")
    return commands
end
