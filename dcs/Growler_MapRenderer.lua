-- Native DCS widgets only. Avoid OverlayWidget's version-dependent draw API.
local renderer = {}
local colors={guide='0xd3a4ffff',uncertainty='0xffcc75ff',dlink='0x42e9ffff',grid='0x344a57ff',muted='0x9aafbdff',own='0x59ccffff',focus='0x59ccffff',selected='0x50dfb0ff',
  jammed='0x50dfb0ff',burnthrough='0xff9ca4ff',eccm='0xffcc75ff',eccmdim='0x665a41ff',
  beam_eccm='0xffcc75ff',beam_eccmdim='0x665a41ff'}
local function rounded(n) return math.floor(n+.5) end

function renderer.new(makeStatic, base, lineLimit, labelLimit)
  local self={lines={},labels={}}
  for i=1,lineLimit or 320 do self.lines[i]=makeStatic() end
  for i=1,labelLimit or 32 do self.labels[i]=makeStatic() end

  local function hideFrom(items, first)
    for i=first,#items do
      local item=items[i]
      if item._mapVisible then
        item:setVisible(false)
        item._mapVisible=false
      end
    end
  end

  local function place(item,x,y,w,h)
    local b=item._mapBounds
    if not b or b[1]~=x or b[2]~=y or b[3]~=w or b[4]~=h then
      item:setBounds(x,y,w,h)
      item._mapBounds={x,y,w,h}
    end
    if not item._mapVisible then
      item:setVisible(true)
      item._mapVisible=true
    end
  end

  function self:hide()
    hideFrom(self.lines,1)
    hideFrom(self.labels,1)
  end

  function self:draw(scene, scale, theme)
    hideFrom(self.lines,#scene.lines+1)
    hideFrom(self.labels,#scene.labels+1)
    for i,line in ipairs(scene.lines) do
      local item=self.lines[i]
      if not item then break end
      local dx,dy=(line.x2-line.x1)*scale,(line.y2-line.y1)*scale
      local width,height=math.max(1,math.ceil(math.sqrt(dx*dx+dy*dy))+1),math.max(1,rounded((line.width or 1)*scale))
      local color=colors[line.role] or colors.grid
      local skinKey=color..':'..width..':'..height
      if item._mapSkin~=skinKey then
        local picture={file=base..'Growler_MapPixel.png',color=color,
          rect={x1=0,y1=0,x2=2,y2=2},size={horz=width,vert=height},
          horzAlign={type='min'},vertAlign={type='min'}}
        local state={{picture=picture}}
        item:setSkin({version=1,skinData={type='Static',params={insets={left=0,right=0,top=0,bottom=0}},
          states={released=state,disabled=state,hover=state,pressed=state,focused={}}}})
        if not item._mapSkin then item:setPivotPoint(0,0) end
        item._mapSkin=skinKey
      end
      -- Static rotates counterclockwise; screen Y grows downward.
      local angle=-math.deg(math.atan2(dy,dx))
      if item._mapAngle~=angle then
        item:setAngle(angle)
        item._mapAngle=angle
      end
      place(item,rounded((scene.x+line.x1)*scale),rounded((scene.y+line.y1)*scale),width,height)
      item._mapLine=true
      item._mapLineRole=line.role
    end
    for i,label in ipairs(scene.labels) do
      local item=self.labels[i]
      if not item then break end
      -- Build the final scaled single-line skin before applying it. Avoid
      -- briefly applying the unscaled font to a reused, narrower label widget.
      local fontSize=rounded(12*scale)
      local skinKey=label.role..':'..fontSize
      if item._mapSkin~=skinKey then
        local skin=theme.skin('Static','map'..label.role,false)
        for _,state in pairs(skin.skinData.states) do
          for _,part in ipairs(state) do if part.text then part.text.fontSize=fontSize end end
        end
        item:setSkin(skin)
        item._mapSkin=skinKey
      end
      if item._mapText~=label.text then
        item:setText(label.text)
        item._mapText=label.text
      end
      place(item,rounded((scene.x+label.x)*scale),rounded((scene.y+label.y)*scale),
        rounded(math.min(label.width or 165,scene.width-label.x)*scale),rounded(math.min(20,scene.height-label.y)*scale))
    end
  end

  return self
end

function renderer.location(marker)
  local ok,lat,lon=pcall(function()
    return require('terrain').convertMetersToLatLon(marker.northM,marker.eastM)
  end)
  if ok and type(lat)=='number' and type(lon)=='number' and lat==lat and lon==lon and
      math.abs(lat)<=90 and math.abs(lon)<=180 then
    local function ddm(value,digits,positive,negative)
      local absolute=math.abs(value)
      local degrees=math.floor(absolute)
      local minutes=math.floor((absolute-degrees)*60000+.5)/1000
      if minutes>=60 then degrees=degrees+1; minutes=0 end
      return string.format('%s %0'..digits..'d%s%06.3f\'',value<0 and negative or positive,degrees,string.char(194,176),minutes)
    end
    return ddm(lat,2,'N','S')..'  '..ddm(lon,3,'E','W')
  end
  return string.format('DCS GRID X %.0f / Z %.0f m',marker.northM,marker.eastM)
end
function renderer.emitterLocation(point)
  local height=point.heightFt
  local altitude=type(height)=='number' and height==height and math.abs(height)<1e8 and string.format('%.0f FT MSL',height) or 'ALT --'
  return renderer.location(point)..' / '..altitude
end

return renderer
