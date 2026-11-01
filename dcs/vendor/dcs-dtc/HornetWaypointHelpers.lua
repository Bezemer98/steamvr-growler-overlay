-- SPDX-License-Identifier: GPL-3.0-only
-- Selected code from the-paid-actor/dcs-dtc, copyright its contributors.
-- DTC_ParseDisplay originally credits [FSF]Ian.
-- Adapted 2026-11-01: Hornet waypoint subset, private namespace, nil-safe
-- indication parsing and scoped error logging. See NOTICE.md and LICENSE.
-- Distributed WITHOUT ANY WARRANTY under GNU GPL version 3.
local private=setmetatable({}, {__index=_G})
setfenv(1,private)
local function DTC_DCSLogError(message)
  if log and log.write then log.write('GrowlerJetExport',log.ERROR,tostring(message)) end
end

function DTC_ParseDisplay(indicator_id) -- Thanks to [FSF]Ian code
    local t = {}
    local li = list_indication(indicator_id) or ""
    local m = li:gmatch("-----------------------------------------\n([^\n]+)\n([^\n]*)\n")
    while true do
        local name, value = m()
        if not name then
            break
        end
        t[name] = value
    end
    return t
end

function DTC_LinesToList(s)
    local i = 1
    local list = {}
    s:gsub("(.-)\n", function(s)
        list[i] = s; i = i + 1
    end)
    return list
end

function DTC_FlattenTable(table)
    local flattened = {}
    for key, value in pairs(table) do
        if type(value) == "table" then
            local nested_flattened = DTC_FlattenTable(value)
            for nested_key, nested_value in pairs(nested_flattened) do
                flattened[key .. "." .. nested_key] = nested_value
            end
        else
            flattened[key] = value
        end
    end
    return flattened
end

function DTC_TrimString(str)
    return str:gsub("^%s*(.-)%s*$", "%1")
end

function DTC_GetDisplay(id)
    local SEP = "-----------------------------------------"
    local s = list_indication(id)
    local err = false
    if not s then
        return {}
    end
    local cur_table = {}
    local tables = { cur_table }
    local strlist = DTC_LinesToList(s)
    if #strlist == 0 then
        return {}
    end
    local i = 1
    repeat
        if strlist[i] == SEP then
            i = i + 1
            while i <= #strlist and DTC_TrimString(strlist[i]) == "" do
                i = i + 1
            end
            local name = DTC_TrimString(strlist[i])
            i = i + 1
            local value = {}
            cur_table[name] = value
            while i <= #strlist and strlist[i] ~= SEP and strlist[i] ~= "}" and strlist[i] ~= "children are {" do
                value[#value + 1] = DTC_TrimString(strlist[i])
                i = i + 1
            end
            if strlist[i] == "children are {" then
                local new_table = {}
                tables[#tables + 1] = new_table
                value[#value + 1] = new_table
                cur_table = new_table
                i = i + 1
            end
        elseif strlist[i] == "}" then
            tables[#tables] = nil
            cur_table = tables[#tables]
            i = i + 1
        else
            err = true
            DTC_DCSLogError("Unexpected output: " .. strlist[i])
            i = i + 1
        end
    until i > #strlist
    if err then
        DTC_DCSLogError(s)
    end
    return DTC_FlattenTable(cur_table)
end

function DTC_FA18C_GetRightDDI()
    return DTC_ParseDisplay(3)
end

function DTC_FA18C_CheckCondition_RightMFDSUPT()
    local table = DTC_FA18C_GetRightDDI();
    local str = table["SUPT_id:13"] or ""
    if str == "SUPT" then
        return true
    end 
    return false
end

function DTC_FA18C_CheckCondition_SequencesDeselected()
    local table = DTC_GetDisplay(3)
    local box = table["_1_box__id:21.1"] or "x"
    if box == "x" then
        return true
    end
    return false
end

function DTC_FA18C_CheckCondition_IsPreciseNotSelected()
    local table = DTC_FA18C_GetRightDDI();
    local str = table["PRECISE_1_box__id:26"] or "x"
    if str == "x" then
        return true
    end
    return false
end

function DTC_FA18C_CheckCondition_IsLatLongNotDecimal()
    local table = DTC_FA18C_GetRightDDI();
    local str = table["_1__id:17"] or ""
    if str == "S" then
        return true
    end 
    return false
end

function DTC_FA18C_GetCurrentWaypoint()
    local table = DTC_FA18C_GetRightDDI()
    local str = table["WYPT_Page_Number"]
    return str;
end

return private

