-- HSD geometry. DCS local +X is grid north and +Z is grid east.
local map = {ranges={5,10,25,50,100,200},x=20,y=166,width=620,height=420,markerSize=26}
local function finite(value)
  return type(value)=='number' and value==value and math.abs(value)<1e10
end
local function point(value)
  return type(value)=='table' and finite(value.northM) and finite(value.eastM)
end

function map.fit(snapshot)
  if type(snapshot)~='table' or not point(snapshot.ownship) then return 4 end
  local distance=0
  for _,contact in ipairs(type(snapshot.contacts)=='table' and snapshot.contacts or {}) do
    if point(contact) and contact.selected then
      local n,e=contact.northM-snapshot.ownship.northM,contact.eastM-snapshot.ownship.eastM
      distance=math.max(distance,math.sqrt(n*n+e*e)/1852)
    end
  end
  for index,range in ipairs(map.ranges) do if range>=distance*1.15 then return index end end
  return #map.ranges
end

function map.scene(snapshot, rangeNm, focus, expandName)
  local scene={available=false,lines={},labels={},markers={},message='Waiting for HSD positions',
               x=map.x,y=map.y,width=map.width,height=map.height}
  if type(snapshot)~='table' or snapshot.available~=true or not point(snapshot.ownship) then
    if type(snapshot)=='table' then scene.message=tostring(snapshot.message or scene.message) end
    return scene
  end
  rangeNm=finite(rangeNm) and math.max(1,math.min(200,rangeNm)) or 50
  scene.available=true
  local own=snapshot.ownship
  local contacts=type(snapshot.contacts)=='table' and snapshot.contacts or {}
  local center=own
  for _,contact in ipairs(contacts) do
    if point(contact) and contact.name==expandName then center=contact; scene.expanded=true; break end
  end
  scene.expanded=scene.expanded==true
  scene.rangeNm=rangeNm/(scene.expanded and 4 or 1)
  scene.center={northM=center.northM,eastM=center.eastM}
  local cx,cy,r=map.width/2,map.height/2,math.min(map.width,map.height)/2-18
  local metresPerPixel=scene.rangeNm*1852/r
  local function line(x1,y1,x2,y2,role)
    scene.lines[#scene.lines+1]={x1=x1,y1=y1,x2=x2,y2=y2,role=role or 'grid'}
  end
  local function label(text,x,y,role,width)
    scene.labels[#scene.labels+1]={text=text,x=x,y=y,role=role or 'muted',width=width}
  end
  local function project(p)
    local n,e=p.northM-center.northM,p.eastM-center.eastM
    local distance=math.sqrt(n*n+e*e)
    local ratio=distance>scene.rangeNm*1852 and scene.rangeNm*1852/distance or 1
    return cx+e/metresPerPixel*ratio,cy-n/metresPerPixel*ratio,distance>scene.rangeNm*1852
  end
  for _,fraction in ipairs({0.5,1}) do
    for i=0,47 do
      local a,b=i*math.pi/24,(i+1)*math.pi/24
      line(cx+math.sin(a)*r*fraction,cy-math.cos(a)*r*fraction,
           cx+math.sin(b)*r*fraction,cy-math.cos(b)*r*fraction)
    end
  end
  -- Split vertical axes so their unrotated native widget bounds also fit.
  line(cx-r,cy,cx+r,cy); line(cx,cy-r,cx,cy); line(cx,cy,cx,cy+r)
  label('N',cx-4,0); label('S',cx-4,map.height-16)
  label('W',cx-r-18,cy-7); label('E',cx+r+7,cy-7)
  label(string.format('%g / %g nm',scene.rangeNm/2,scene.rangeNm),map.width-130,map.height-18)
  label(scene.expanded and 'EXPAND x4 / GRID N UP' or 'HSD / GRID NORTH UP',6,3,nil,250)
  label('GREEN = PICKED / WHITE = ELIGIBLE',6,map.height-18,nil,300)
  if scene.expanded then label(tostring(expandName):sub(1,26),6,20,'selected',360) end

  local ox,oy,ownOutside=project(own)
  scene.ownOutside=ownOutside
  if ownOutside then
    label('OWN AIRCRAFT OUTSIDE EXPAND',6,37,'own',300)
  else
    if finite(own.headingDeg) then
      local a=math.rad(own.headingDeg)
      local dx,dy=math.sin(a),-math.cos(a)
      local tipx,tipy=ox+dx*12,oy+dy*12
      line(tipx,tipy,ox-dx*5-dy*5,oy-dy*5+dx*5,'own')
      line(ox-dx*5-dy*5,oy-dy*5+dx*5,ox-dx*5+dy*5,oy-dy*5-dx*5,'own')
      line(ox-dx*5+dy*5,oy-dy*5-dx*5,tipx,tipy,'own')
    else
      line(ox-5,oy,ox+5,oy,'own'); line(ox,oy-5,ox,oy+5,'own')
    end
    label('YOU',math.min(map.width-50,ox+14),math.min(map.height-35,oy+5),'own')
  end

  local occupied={}
  if not ownOutside then occupied[1]={x=ox,y=oy} end
  if scene.expanded then occupied[#occupied+1]={x=cx,y=cy,reserved=expandName} end
  -- Stable by name, even when server selection ordering changes.
  local ordered={}
  for _,contact in ipairs(contacts) do if point(contact) and type(contact.name)=='string' then ordered[#ordered+1]=contact end end
  table.sort(ordered,function(a,b) return a.name<b.name end)
  local focused
  local function free(x,y,name)
    if x<16 or x>map.width-16 or y<70 or y>map.height-36 then return false end
    for _,p in ipairs(occupied) do
      if p.reserved~=name and math.abs(x-p.x)<30 and math.abs(y-p.y)<30 then return false end
    end
    return true
  end
  for _,contact in ipairs(ordered) do
    if #scene.markers>=12 then break end
    local n,e=contact.northM-own.northM,contact.eastM-own.eastM
    local distance=math.sqrt(n*n+e*e)/1852
    local px,py,offscale=project(contact)
    local x,y=px,py
    -- Separate overlapping click targets; leader lines retain exact plot positions.
    if not free(x,y,contact.name) then
      local found=false
      for ring=1,16 do
        for i=0,15 do
          local a=i*math.pi/8
          local tx,ty=px+math.cos(a)*ring*30,py+math.sin(a)*ring*30
          if free(tx,ty,contact.name) then x,y=tx,ty; found=true; break end
        end
        if found then break end
      end
    end
    occupied[#occupied+1]={x=x,y=y}
    local marker={name=contact.name,x=x,y=y,plotX=px,plotY=py,northM=contact.northM,eastM=contact.eastM,
      selected=contact.selected==true,rangeNm=distance,bearingDeg=(math.deg(math.atan2(e,n))+360)%360,offscale=offscale}
    scene.markers[#scene.markers+1]=marker
    if contact.name==focus or (not focused and marker.selected) then focused=marker end
    local displaced=math.abs(x-px)>.1 or math.abs(y-py)>.1
    if displaced then
      line(px,py,x,y,'muted')
      line(px-3,py,px+3,py,'muted'); line(px,py-3,px,py+3,'muted')
    end

  end
  focused=focused or scene.markers[1]
  scene.focused=focused
  -- Place names after all symbols so text never masks a neighboring pick box.
  local labels,priority={},{}
  for i,marker in ipairs(scene.markers) do marker.index=i; priority[#priority+1]=marker end
  table.sort(priority,function(a,b)
    local ar=a==focused and 0 or a.selected and 1 or 2
    local br=b==focused and 0 or b.selected and 1 or 2
    if ar~=br then return ar<br end
    return a.name<b.name
  end)
  local function clearLabel(x,y,w)
    if x<4 or x+w>map.width-4 or y<70 or y+20>map.height-35 then return false end
    for _,m in ipairs(scene.markers) do
      if x<m.x+16 and x+w>m.x-16 and y<m.y+16 and y+20>m.y-16 then return false end
    end
    for _,b in ipairs(labels) do
      if x<b.x+b.w+4 and x+w+4>b.x and y<b.y+24 and y+24>b.y then return false end
    end
    return true
  end
  for _,marker in ipairs(priority) do
    local text=tostring(marker.index)..' '..marker.name:sub(1,20)
    -- Reserve a full scaled glyph cell plus margin, rather than average
    -- character widths that can wrap short names in DCS's actual VR font.
    local w=math.min(310,#text*13+8)
    local candidates={{marker.x+18,marker.y-8},{marker.x-w-18,marker.y-8},
      {marker.x+18,marker.y+22},{marker.x-w-18,marker.y+22},
      {marker.x-w/2,marker.y-39},{marker.x-w/2,marker.y+40},
      {marker.x+18,marker.y-60},{marker.x-w-18,marker.y-60}}
    for _,p in ipairs(candidates) do
      if clearLabel(p[1],p[2],w) then
        labels[#labels+1]={x=p[1],y=p[2],w=w}
        label(text,p[1],p[2],marker.selected and 'selected' or 'eligible',w)
        break
      end
    end
  end

  if focused then
    if not ownOutside then line(ox,oy,focused.plotX,focused.plotY,'selected') end
    scene.detail=string.format('%s  |  %.1f nm  |  GRID BRG %03.0f  |  %s%s',focused.name,
      focused.rangeNm,focused.bearingDeg,focused.selected and 'PICKED' or 'ELIGIBLE',focused.offscale and ' / OFF SCALE' or '')
  else
    scene.detail='No eligible emitter positions.'
  end
  scene.message=string.format('%d / %d plotted%s',#scene.markers,tonumber(snapshot.total) or #scene.markers,
    (tonumber(snapshot.omitted) or 0)>0 and ' / CONTACT LIMIT' or '')
  return scene
end

return map
