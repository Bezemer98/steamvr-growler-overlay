-- Flat, high-contrast native DCS skins. No image assets or external renderer.
local theme = {}
local colors = {
  background='0x101820ff', surface='0x1b2934ff', border='0x344654ff',
  text='0xe7eef4ff', muted='0x9aafbdff', accent='0x50dfb0ff',
  selected='0x154c3fff', hover='0x293e4dff', warning='0xffcc75ff',
  danger='0xff9ca4ff', dangerFill='0x422832ff', disabled='0x738592ff',
}

local function background(fill, border)
  return {center_center=fill, center_top=border, center_bottom=border,
    left_top=border,left_center=border,left_bottom=border,
    right_top=border,right_center=border,right_bottom=border,
    insets={left=1,right=1,top=1,bottom=1}}
end

function theme.skin(kind, role, selected)
  role = role or (kind=='Button' and 'button' or 'body')
  local isButton = kind=='Button'
  local isCard = role:sub(1,5)=='card_'
  local isTrack = role:sub(1,6)=='track_'
  local isMap = role:sub(1,3)=='map'
  local size = ({title=23,compactTitle=18,feed=12,feedgood=12,feedwarning=12,badgegood=12,badgewarning=12,pending=13,section=14,muted=12,status=16,good=16,warning=16,body=14,button=14,tab=14,primary=16,danger=15})[role] or 14
  local color = (role=='muted' or role=='section') and colors.muted or colors.text
  if role=='mapown' then color='0x59ccffff' end
  if role=='mapselected' then color=colors.accent end
  if role=='mapjammed' then color=colors.accent end
  if role=='mapburnthrough' then color=colors.danger end
  if role=='mapeccm' then color=colors.warning end
  if role=='mapmuted' then color=colors.muted end
  if role=='good' or role=='feedgood' or role=='badgegood' then color=colors.accent end
  if role=='warning' or role=='feedwarning' or role=='badgewarning' or role=='pending' then color=colors.warning end
  if isCard then
    size=12
    if role=='card_jammed' then color=colors.accent
    elseif role=='card_eccm' then color=colors.warning
    elseif role=='card_burnthrough' then color=colors.danger end
  end
  if role=='mini' or isMap then size=12 end
  local fill, border = colors.surface, colors.border
  if role=='primary' then fill=colors.selected; color=colors.accent end
  if role=='danger' then fill=colors.dangerFill; color=colors.danger end
  if selected then fill=colors.selected; border=colors.accent; color=colors.accent end
  if role=='focus' then border='0x59ccffff' end
  if role=='pod_jammed' then fill=colors.selected; border=colors.accent; color=colors.accent end
  if role=='pod_reacq' then fill='0x3b3324ff'; border=colors.warning; color=colors.warning end
  if role=='pod_guard' then color='0xc1a7ffff' end
  if isTrack then
    size=12
    if role:find('jammed',1,true) then fill=colors.selected; color=colors.accent
    elseif role:find('burnthrough',1,true) then fill=colors.dangerFill; color=colors.danger
    elseif role:find('eccm',1,true) then fill='0x3b3324ff'; color=colors.warning
    else fill=colors.surface; color=colors.text end
    border=selected and '0x59ccffff' or color
    if role:find('_focus',1,true) then border=colors.text end
    if role:find('_estimate',1,true) then
      fill='0x00000000'
      if not selected and not role:find('_focus',1,true) then border='0x00000000' end
      if role:find('unknown',1,true) then color=colors.warning end
    end
  end
  local function state(disabled, hover, pressed)
    local textColor = disabled and not isTrack and colors.disabled or color
    local data = {text={font='DejaVuLGCSansCondensed-Bold.ttf',fontSize=size,
      color=textColor,blur=0,shadowOffset={horz=0,vert=0},
      horzAlign={type=isButton and 'middle' or 'min',offset=(isButton or role:sub(1,3)=='map') and 0 or 8},
      vertAlign={type='middle'},lineHeight=0}}
    if isButton then
      data.bkg=background(disabled and not isTrack and '0x17212aff' or (hover and colors.hover or fill),
                          disabled and not isTrack and '0x293944ff' or (pressed and colors.accent or border))
    elseif isCard then
      data.bkg=background(colors.surface,colors.surface)
    elseif role=='plot' then
      data.bkg=background('0x000000ff',colors.border)
    elseif role=='status' or role=='good' or role=='warning' then
      data.bkg=background(colors.surface,colors.surface)
    end
    return {data}
  end
  return {version=1,skinData={type=kind,
    params={insets={left=(isMap or isTrack or isCard) and 0 or 2,right=(isMap or isTrack or isCard) and 0 or 2,top=(isMap or isTrack or isCard) and 0 or 2,bottom=(isMap or isTrack or isCard) and 0 or 2},
      textWrapping=not (isMap or isTrack or isCard),textLineHeight=0},
    states={released=state(false),disabled=state(true),hover=state(false,true),
            pressed=state(false,false,true),focused={}}}}
end

function theme.window(source)
  local function copy(value)
    if type(value)~='table' then return value end
    local result={}
    for key,item in pairs(value) do result[key]=copy(item) end
    return result
  end
  local result=copy(source)
  local skin=result.skinData or {}; result.skinData=skin
  skin.states={released={{bkg=background(colors.background,colors.border)}}}
  local header=skin.skins and skin.skins.header and skin.skins.header.skinData
  if header then
    for _,states in pairs(header.states or {}) do
      for _,item in pairs(states) do
        if item.bkg then item.bkg=background(colors.background,colors.border) end
        if item.text then
          item.text.font='DejaVuLGCSansCondensed-Bold.ttf'
          item.text.fontSize=12; item.text.color=colors.muted
        end
      end
    end
  end
  return result
end

return theme
