-- Tactical geometry only; DCS local +X is grid north and +Z is grid east.
local map = {ranges={5,10,25,50,100,200},width=620,height=286}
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

function map.scene(snapshot, rangeNm, focus)
  local scene={available=false,lines={},labels={},markers={},message='Waiting for tactical positions'}
  if type(snapshot)~='table' or snapshot.available~=true or not point(snapshot.ownship) then
    if type(snapshot)=='table' then scene.message=tostring(snapshot.message or scene.message) end
    return scene
  end
  rangeNm=finite(rangeNm) and math.max(1,math.min(200,rangeNm)) or 50
  scene.available=true
  local cx,cy,r=map.width/2,map.height/2,math.min(map.width,map.height)/2-18
  local function line(x1,y1,x2,y2,role) scene.lines[#scene.lines+1]={x1=x1,y1=y1,x2=x2,y2=y2,role=role or 'grid'} end
  local function label(text,x,y,role) scene.labels[#scene.labels+1]={text=text,x=x,y=y,role=role or 'muted'} end
  for _,fraction in ipairs({0.5,1}) do
    for i=0,47 do
      local a,b=i*math.pi/24,(i+1)*math.pi/24
      line(cx+math.sin(a)*r*fraction,cy-math.cos(a)*r*fraction,
           cx+math.sin(b)*r*fraction,cy-math.cos(b)*r*fraction)
    end
  end
  line(cx-r,cy,cx+r,cy); line(cx,cy-r,cx,cy+r)
  label('N',cx-4,0); label('S',cx-4,map.height-15)
  label('W',cx-r-18,cy-7); label('E',cx+r+7,cy-7)
  label(string.format('%g / %g nm',rangeNm/2,rangeNm),6,map.height-18)
  label('GRID NORTH UP',6,3)
  label('EDGE = OFF SCALE',map.width-132,map.height-18)
  local own=snapshot.ownship
  if finite(own.headingDeg) then
    local a=math.rad(own.headingDeg)
    local dx,dy=math.sin(a),-math.cos(a)
    local tipx,tipy=cx+dx*12,cy+dy*12
    line(tipx,tipy,cx-dx*5-dy*5,cy-dy*5+dx*5,'own')
    line(cx-dx*5-dy*5,cy-dy*5+dx*5,cx-dx*5+dy*5,cy-dy*5-dx*5,'own')
    line(cx-dx*5+dy*5,cy-dy*5-dx*5,tipx,tipy,'own')
  else
    line(cx-5,cy,cx+5,cy,'own'); line(cx,cy-5,cx,cy+5,'own')
  end
  label('YOU',cx+14,cy+5,'own')
  local focused
  for _,contact in ipairs(type(snapshot.contacts)=='table' and snapshot.contacts or {}) do
    if #scene.markers>=12 then break end
    if point(contact) and type(contact.name)=='string' then
      local n,e=contact.northM-own.northM,contact.eastM-own.eastM
      local distance=math.sqrt(n*n+e*e)/1852
      local ratio=distance>rangeNm and rangeNm/distance or 1
      local x,y=cx+e/(rangeNm*1852)*r*ratio,cy-n/(rangeNm*1852)*r*ratio
      local marker={name=contact.name,x=x,y=y,northM=contact.northM,eastM=contact.eastM,selected=contact.selected==true,
        rangeNm=distance,bearingDeg=(math.deg(math.atan2(e,n))+360)%360,offscale=distance>rangeNm}
      scene.markers[#scene.markers+1]=marker
      if contact.name==focus or (not focused and marker.selected) then focused=marker end
      if marker.selected then
        label(contact.name:sub(1,22),math.max(4,math.min(map.width-155,x+14)),math.max(17,y-16),'selected')
      end
    end
  end
  focused=focused or scene.markers[1]
  scene.focused=focused
  if focused then
    line(cx,cy,focused.x,focused.y,'selected')
    scene.detail=string.format('%s  |  %.1f nm  |  GRID BRG %03.0f  |  %s%s',focused.name,
      focused.rangeNm,focused.bearingDeg,focused.selected and 'SELECTED' or 'ELIGIBLE',focused.offscale and ' / OFF SCALE' or '')
  else
    scene.detail='No eligible emitter positions. Your aircraft remains centered.'
  end
  scene.message=string.format('%d plotted / %d eligible  |  Selected emitters highlighted%s',
    #scene.markers,tonumber(snapshot.total) or #scene.markers,(tonumber(snapshot.omitted) or 0)>0 and '  |  Some contacts omitted' or '')
  return scene
end

return map
