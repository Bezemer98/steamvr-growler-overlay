-- Scope Add to this subset's construction. Existing children keep their
-- original parents. Retain the CJS priority diamond even in fullscreen ESM.
local function growlerStock(draw, name)
    if type(MDG_init_specifics)~="string" or not MDG_init_specifics:match("MDI_left_specifics%.lua$") then
        return draw()
    end
    addPlaceholderParam(name,{0,0},nil,{{"parameter_in_range",0,-0.5,0.5}},{"GRW_ESM_OPEN"})
    local original=Add
    Add=function(item,...)
        local parent=item.parent_element
        if (not parent or parent=="") and item.name~="TDC_diamond_placeholder" then
            item.parent_element=name
        end
        return original(item,...)
    end
    local ok,err=pcall(draw)
    Add=original
    if not ok then error(err) end
end
