-- HSD geometry. DCS local +X is grid north and +Z is grid east.
local map = {ranges={5,10,25,50,100,200},x=20,y=166,width=620,height=462,markerSize=26}
local function finite(value)
  return type(value)=='number' and value==value and math.abs(value)<1e10
end
local function point(value)
  return type(value)=='table' and finite(value.northM) and finite(value.eastM)
end

-- Keep server time for sample spacing and local time for playback.
function map.sample(history,snapshot,now)
  if not snapshot.available or not finite(snapshot.time) then return nil end
  if history and snapshot.time==history.current.time then return history end
  local previous=history and history.current
  local interval=previous and snapshot.time-previous.time or 0
  if interval<=0 or interval>2 then previous=nil end
  return {current=snapshot,previous=previous,received=now,interval=interval}
end

function map.motion(history,now)
  if not history or not history.previous then return end
  local fraction=math.max(0,math.min(1,(now-history.received)/history.interval))
  return history.previous,fraction
end

function map.pose(previous,current,fraction)
  if not point(previous) or not point(current) or fraction>=1 then return current end
  local n,e=current.northM-previous.northM,current.eastM-previous.eastM
  if n*n+e*e>2000*2000 then return current end
  local displayed={}
  for key,value in pairs(current) do displayed[key]=value end
  displayed.northM=previous.northM+n*fraction
  displayed.eastM=previous.eastM+e*fraction
  if finite(previous.headingDeg) and finite(current.headingDeg) then
    local delta=(current.headingDeg-previous.headingDeg+180)%360-180
    displayed.headingDeg=(previous.headingDeg+delta*fraction)%360
  end
  return displayed
end

function map.bearing(own,target)
  if not point(own) or not point(target) then return nil end
  local n,e=target.northM-own.northM,target.eastM-own.eastM
  if math.abs(n)+math.abs(e)<.001 then return nil end
  return (math.deg(math.atan2(e,n))+360)%360
end
function map.bearingText(value)
  local degrees=finite(value) and string.format('%03d',math.floor(value+.5)%360) or '---'
  return degrees..string.char(194,176)
end

-- Preserve both the radar type and the unique name suffix in narrow labels.
function map.shortName(value,limit)
  local chars={}
  for char in tostring(value):gmatch('[%z\1-\127\194-\244][\128-\191]*') do chars[#chars+1]=char end
  if #chars<=limit then return table.concat(chars) end
  local head=math.floor((limit-3)/2)
  return table.concat(chars,'',1,head)..'...'..table.concat(chars,'',#chars-(limit-3-head)+1)
end

-- Read the server's target report exactly; never infer a jam from a pick.
function map.jamming(reports,name)
  for _,report in ipairs(type(reports)=='table' and reports or {}) do
    if type(report)=='string' and report:sub(1,#name+1)==name..' ' then
      -- Require the complete bearing/range prefix so "Site 123" cannot match "Site".
      local suffix=report:sub(#name+2):match('^%d%d%d[^%d%s]+ %d+nm%s*(.*)$')
      if suffix then
        local seconds=suffix:match('^JAMMED (%d+)s$')
        if seconds then return {state='jammed',report=report,seconds=tonumber(seconds),label='JAMMED'} end
        seconds=suffix:match('^REACQ (%d+)s$')
        if seconds then return {state='eccm',report=report,seconds=tonumber(seconds),label='ECCM / REACQ'} end
        if suffix=='BURNTHROUGH' then return {state='burnthrough',report=report,label='BURNTHROUGH'} end
        if suffix=='SUPPRESSING' then return {state='unknown',report=report,label='JAM PENDING'} end
        if suffix=='UNAVAILABLE' then return {state='unknown',report=report,label='CTRL FAILED'} end
        if suffix=='RESTORE PENDING' then return {state='unknown',report=report,label='RESTORE PENDING'} end
        return {state='unknown',report=report,label='NO CONFIRMED JAM'}
      end
    end
  end
  return {state='unknown',label='NO JAM REPORT'}
end

function map.report(report)
  if type(report)~='string' then return nil end
  local name,bearing,range=report:match('^(.-) (%d%d%d)[^%d%s]+ (%d+)nm')
  if not name then return nil end
  local result=map.jamming({report},name)
  result.name=name; result.bearingDeg=tonumber(bearing); result.rangeNm=tonumber(range)
  return result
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

function map.trackText(marker,compact)
  local track=marker.track
  if type(track)~='table' then return nil end
  local text=string.format('%s | Q%d | %s | AGE %ds',tostring(track.id),track.quality or 0,
    tostring(track.state or 'FRESH'),track.age or 0)
  if track.source and not compact then
    text=text..string.format(' | %s %d RX%s',track.source,track.contributors or 1,track.tdoa and ' + TDOA' or '')
  end
  if track.tdoaRole and not compact then text=text..(track.tdoa and ' | TDOA ACTIVE' or ' | TDOA WAIT') end
  if track.sharedBy and not compact then text=text..' | Shared by '..track.sharedBy end
  if marker.bearingOnly then return text..' | BEARING ONLY | RANGE UNKNOWN' end
  local ellipse=track.ellipse
  if type(ellipse)=='table' then
    text=text..string.format(' | EST %.1f NM | 95%% %.1f x %.1f KM',marker.rangeNm,
      (ellipse.majorM or 0)*2/1000,(ellipse.minorM or 0)*2/1000)
  end
  if compact and type(ellipse)=='table' then
    return string.format('%s Q%d | EST %.1f NM | 95%% %.1fx%.1f KM | %s %ds',
      tostring(track.id),track.quality or 0,marker.rangeNm,ellipse.majorM*2/1000,ellipse.minorM*2/1000,
      tostring(track.state),track.age or 0)
  end
  return text
end

-- Clip the actual segment to the circular plot before drawing its dashes.
local function clipCircle(x,y,dx,dy,radius)
  local a=dx*dx+dy*dy
  if a<1e-6 then return nil end
  local b=x*dx+y*dy
  local discriminant=b*b-a*(x*x+y*y-radius*radius)
  if discriminant<=0 then return nil end
  local root=math.sqrt(discriminant)
  local first,last=math.max(0,(-b-root)/a),math.min(1,(-b+root)/a)
  if first<last then return first,last end
end

-- Choose the lateral baseline with the smaller heading change. The estimate
-- supplies a current LOS. Bearing-only tracks retain their measured direction.
function map.triangulationGuide(own,contact)
  if not point(own) or type(contact)~='table' or type(contact.track)~='table' then return nil end
  local track=contact.track
  if track.state~='FRESH' or (track.age or 0)>15 then return nil end
  local bearing=point(contact) and map.bearing(own,contact) or (track.bearing and track.bearing.deg)
  if not finite(bearing) then return nil end
  local heading=(bearing+90)%360
  if finite(own.headingDeg) and math.cos(math.rad(heading-own.headingDeg))<-.15 then heading=(heading+180)%360 end
  local guidance=type(track.guidance)=='table' and track.guidance or {}
  if finite(guidance.headingDeg) then heading=guidance.headingDeg end
  return {headingDeg=heading,lengthNm=10,name=contact.name,displayName=contact.displayName or contact.name,
    status=guidance.status or 'LOCAL BASELINE'}
end

function map.scene(snapshot, rangeNm, focus, expandName,animationTime,dlink,inspected,ownSelections,declutter,decentered,guideEnabled)
  declutter=declutter or 'ALL'
  local scene={available=false,lines={},labels={},markers={},message='Waiting for HSD positions',
               x=map.x,y=map.y,width=map.width,height=map.height}
  if type(snapshot)~='table' or snapshot.available~=true or not point(snapshot.ownship) then
    if type(snapshot)=='table' then scene.message=tostring(snapshot.message or scene.message) end
    return scene
  end
  if (snapshot.version and snapshot.version~=1 and snapshot.version~=2) or
      (snapshot.version==2 and snapshot.trackVersion~=1) then
    scene.message='Update the client for this ESM track schema'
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
  scene.decentered=decentered==true and finite(own.headingDeg)
  local heading=scene.decentered and own.headingDeg or 0
  local angle=math.rad(heading)
  local sinHeading,cosHeading=math.sin(angle),math.cos(angle)
  local forwardView=scene.decentered and not scene.expanded
  if forwardView then
    cy=map.height-110
    r=map.width/2-50
  end
  local plotBottom=map.height-(forwardView and 24 or 18)
  local plotTop,plotLeft,plotRight=forwardView and 49 or 18,16,map.width-16
  local function clipPlot(x,y,dx,dy)
    local first,last=0,1
    for _,axis in ipairs({{x,dx,plotLeft,plotRight},{y,dy,plotTop,plotBottom}}) do
      local origin,delta,lo,hi=unpack(axis)
      if delta==0 then
        if origin<lo or origin>hi then return end
      else
        local a,b=(lo-origin)/delta,(hi-origin)/delta
        first,last=math.max(first,math.min(a,b)),math.min(last,math.max(a,b))
        if first>last then return end
      end
    end
    return first,last
  end
  local metresPerPixel=scene.rangeNm*1852/r
  scene.projection={heading=heading, x=cx, y=cy, metresPerPixel=metresPerPixel}
  local ownLines={}
  local function line(x1,y1,x2,y2,role)
    if forwardView then
      if y1>plotBottom and y2>plotBottom then return end
      if y1>plotBottom then
        x1=x1+(x2-x1)*(plotBottom-y1)/(y2-y1)
        y1=plotBottom
      elseif y2>plotBottom then
        x2=x2+(x1-x2)*(plotBottom-y2)/(y1-y2)
        y2=plotBottom
      end
    end
    local target=role=='own' and ownLines or scene.lines
    target[#target+1]={x1=x1,y1=y1,x2=x2,y2=y2,role=role or 'grid',
      width=(role=='own' or role=='eccm' or role=='eccmdim' or role=='jammed'
        or role=='burnthrough' or role=='beam_eccm' or role=='beam_eccmdim' or role=='guide') and 2 or 1}
  end
  local function label(text,x,y,role,width)
    local item={text=text,x=x,y=y,role=role or 'muted',width=width}
    scene.labels[#scene.labels+1]=item
    return item
  end
  local function rawProject(p)
    local n,e=p.northM-center.northM,p.eastM-center.eastM
    return cx+(e*cosHeading-n*sinHeading)/metresPerPixel,
      cy-(n*cosHeading+e*sinHeading)/metresPerPixel
  end
  local function project(p)
    local x,y=rawProject(p)
    local dx,dy=x-cx,y-cy
    local distance=math.sqrt(dx*dx+dy*dy)
    local ratio=distance>r and r/distance or 1
    if not scene.expanded then
      local _,edge=clipPlot(cx,cy,dx,dy)
      ratio=edge or 1
    end
    return cx+dx*ratio,cy+dy*ratio,ratio<1
  end
  local ringSegments=snapshot.trackVersion==1 and 48 or 96
  for _,fraction in ipairs({0.5,1}) do
    for i=0,ringSegments-1 do
      local a,b=i*math.pi*2/ringSegments,(i+1)*math.pi*2/ringSegments
      line(cx+math.sin(a)*r*fraction,cy-math.cos(a)*r*fraction,
           cx+math.sin(b)*r*fraction,cy-math.cos(b)*r*fraction)
    end
  end
  -- Split vertical axes so their unrotated native widget bounds also fit.
  line(cx-r,cy,cx+r,cy); line(cx,cy-r,cx,cy); line(cx,cy,cx,cy+r)
  if scene.decentered then
    for i,cardinal in ipairs({'N','E','S','W'}) do
      local a=(i-1)*math.pi/2-angle
      local x=cx+math.sin(a)*(r-12)
      local y=cy-math.cos(a)*(r-12)
      if not forwardView or y+11<=plotBottom then label(cardinal,x-5,y-9,nil,16) end
    end
  else
    label('N',cx-4,0,nil,16); label('S',cx-4,map.height-37,nil,16)
    label('W',cx-r-18,cy-7,nil,16); label('E',cx+r+7,cy-7,nil,16)
  end
  label(string.format('%g / %g nm',scene.rangeNm/2,scene.rangeNm),map.width-130,map.height-20)
  local orientation=scene.decentered and string.format('HDG %03d / DCNTR',math.floor(heading+.5)%360) or 'GRID NORTH UP'
  scene.title=label((scene.expanded and 'EXPAND x4 / ' or 'HSD / ')..orientation,6,3,nil,290)
  label('GREEN JAMMED',6,map.height-20,'jammed',110)
  label('RED BURNTHROUGH',122,map.height-20,'burnthrough',140)
  label(snapshot.trackVersion==1 and 'AMBER ESM / ECCM' or 'AMBER ECCM',268,map.height-20,'eccm',170)

  if scene.expanded then label(map.shortName(center.displayName or expandName,26),6,21,'own',290) end

  local ox,oy,ownOutside=project(own)
  scene.ownOutside=ownOutside
  local ownLabel,ownProtect
  if ownOutside then
    label('OWN AIRCRAFT OUTSIDE EXPAND',6,40,'own',300)
  else
    local dx,dy=0,-1
    if finite(own.headingDeg) then
      local a=math.rad(own.headingDeg-heading)
      dx,dy=math.sin(a),-math.cos(a)
      local tipx,tipy=ox+dx*14,oy+dy*14
      line(tipx,tipy,ox-dx*7-dy*7,oy-dy*7+dx*7,'own')
      line(ox-dx*7-dy*7,oy-dy*7+dx*7,ox-dx*7+dy*7,oy-dy*7-dx*7,'own')
      line(ox-dx*7+dy*7,oy-dy*7-dx*7,tipx,tipy,'own')
      local length=42
      if dx>0 then length=math.min(length,(map.width-6-ox)/dx)
      elseif dx<0 then length=math.min(length,(6-ox)/dx) end
      if dy>0 then length=math.min(length,(map.height-6-oy)/dy)
      elseif dy<0 then length=math.min(length,(6-oy)/dy) end
      local vx,vy=ox+dx*length,oy+dy*length
      if length>14 then line(tipx,tipy,vx,vy,'own') end
      ownProtect={x1=math.min(ox,vx)-18,y1=math.min(oy,vy)-18,
                  x2=math.max(ox,vx)+18,y2=math.max(oy,vy)+18}
    else
      line(ox-7,oy,ox+7,oy,'own'); line(ox,oy-7,ox,oy+7,'own')
    end
    -- Place text behind the nose, with its own single-line, padding-free box.
    local lx=dx>.25 and ox-64 or ox+18
    local ly=dy>.25 and oy-27 or oy+12
    lx=math.max(4,math.min(map.width-60,lx))
    ly=math.max(78,math.min(map.height-59,ly))
    ownLabel={x=lx,y=ly,w=60,h=20}
    label('YOU',lx,ly,'own',60)
    scene.ownship={x=ox,y=oy,headingDeg=own.headingDeg,label=ownLabel}
  end

  local occupied={}
  if not ownOutside then occupied[1]={x=ox,y=oy} end
  if scene.expanded then occupied[#occupied+1]={x=cx,y=cy,reserved=expandName} end
  -- Stable by name, even when server selection ordering changes.
  local ordered={}
  for _,contact in ipairs(contacts) do
    local bearing=type(contact.track)=='table' and contact.track.bearing
    if type(contact.name)=='string' and (point(contact) or
        (point(bearing) and finite(bearing.deg))) then ordered[#ordered+1]=contact end
  end
  table.sort(ordered,function(a,b) return a.name<b.name end)
  local focused
  local hiddenLabels, omittedLinks=0,0
  local function free(x,y,name)
    if x<16 or x>map.width-16 or y<(forwardView and plotTop or 91) or y>map.height-40 then return false end
    if ownProtect and x>ownProtect.x1 and x<ownProtect.x2 and y>ownProtect.y1 and y<ownProtect.y2 then return false end
    if ownLabel and x+15>ownLabel.x and x-15<ownLabel.x+ownLabel.w and
        y+15>ownLabel.y and y-15<ownLabel.y+ownLabel.h then return false end
    for _,p in ipairs(occupied) do
      if p.reserved~=name and math.abs(x-p.x)<30 and math.abs(y-p.y)<30 then return false end
    end
    return true
  end
  for _,contact in ipairs(ordered) do
    if #scene.markers>=12 then break end
    local bearingOnly=not point(contact)
    local track=contact.track
    local anchor=contact
    if bearingOnly then
      -- A fixed-length display ray has no estimated range. Its origin is the
      -- receiver position at measurement time, never current ownship.
      local b=track.bearing
      anchor={northM=b.northM+370400*math.cos(math.rad(b.deg)),eastM=b.eastM+370400*math.sin(math.rad(b.deg))}
    end
    local n,e=anchor.northM-own.northM,anchor.eastM-own.eastM
    local distance=math.sqrt(n*n+e*e)/1852
    local px,py,offscale=project(anchor)
    if bearingOnly then
      local bx,by=rawProject(track.bearing)
      local tx,ty=rawProject(anchor)
      local first,last=clipPlot(bx,by,tx-bx,ty-by)
      if first then
        px,py=bx+(tx-bx)*last,by+(ty-by)*last
        line(bx+(tx-bx)*first,by+(ty-by)*first,px,py,track.state=='FRESH' and 'uncertainty' or 'muted')
      end
    end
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
    local marker={name=contact.name,harmCode=contact.harmCode,displayName=tostring(contact.displayName or contact.name),x=x,y=y,plotX=px,plotY=py,northM=contact.northM,eastM=contact.eastM,
      track=track,bearingOnly=bearingOnly,selected=contact.selected==true,
      jamming=contact.jamming or {state='unknown',label='NO JAM REPORT'},
      rangeNm=not bearingOnly and distance or nil,
      bearingDeg=bearingOnly and track.bearing.deg or (math.deg(math.atan2(e,n))+360)%360,offscale=not bearingOnly and offscale}
    if marker.jamming.state=='eccm' then
      -- Indeterminate loading dots, not an invented probability/progress value.
      local phase=math.floor((finite(animationTime) and animationTime or 0)*4)%3
      for dot=0,2 do line(x-10+dot*8,y+14.5,x-6+dot*8,y+14.5,dot==phase and 'eccm' or 'eccmdim') end
    end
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
  if guideEnabled and focused and not ownOutside then
    scene.guide=map.triangulationGuide(own,focused)
    if scene.guide then
      local angle=math.rad(scene.guide.headingDeg)
      local destination={northM=own.northM+18520*math.cos(angle),eastM=own.eastM+18520*math.sin(angle)}
      local x,y=rawProject(own)
      local tx,ty=rawProject(destination)
      local dx,dy=tx-x,ty-y
      local first,last
      if scene.expanded then first,last=clipCircle(x-cx,y-cy,dx,dy,r)
      else first,last=clipPlot(x,y,dx,dy) end
      if first then
        for segment=0,7 do
          local a=first+(last-first)*(segment+.10)/8
          local b=first+(last-first)*(segment+.72)/8
          line(x+dx*a,y+dy*a,x+dx*b,y+dy*b,'guide')
        end
        local ex,ey=x+dx*last,y+dy*last
        local length=math.sqrt(dx*dx+dy*dy)
        local ux,uy=dx/length,dy/length
        for _,sign in ipairs({-1,1}) do
          local ax,ay=ex-ux*8+sign*uy*5,ey-uy*8-sign*ux*5
          local a,b
          if scene.expanded then a,b=clipCircle(ex-cx,ey-cy,ax-ex,ay-ey,r)
          else a,b=clipPlot(ex,ey,ax-ex,ay-ey) end
          if a then line(ex+(ax-ex)*a,ey+(ay-ey)*a,ex+(ax-ex)*b,ey+(ay-ey)*b,'guide') end
        end
      end
    end
  end
  -- Place names after all symbols so text never masks a neighboring pick box.
  local labels,priority={},{}
  for i,marker in ipairs(scene.markers) do marker.index=i; priority[#priority+1]=marker end
  table.sort(priority,function(a,b)
    local ar=a==focused and 0 or a.selected and 1 or 2
    local br=b==focused and 0 or b.selected and 1 or 2
    if ar~=br then return ar<br end
    return a.name<b.name
  end)
  -- World-space uncertainty, rotated by the same projection as the terrain.
  -- Reserve room for effect lines, friendly aircraft and the ownship overlay.
  local ellipses,hiddenEllipses=0,0
  for _,marker in ipairs(priority) do
    local ellipse=type(marker.track)=='table' and marker.track.ellipse
    if point(marker) and type(ellipse)=='table' and finite(ellipse.majorM) and
        finite(ellipse.minorM) and finite(ellipse.headingDeg) and ellipse.majorM>0 and ellipse.minorM>0 then
      if ellipses<6 and #scene.lines+24<=270 and (declutter~='MIN' or marker==focused or marker.selected) then
        ellipses=ellipses+1
        local angle=math.rad(ellipse.headingDeg)
        local c,s=math.cos(angle),math.sin(angle)
        local role=marker.track.state=='FRESH' and 'uncertainty' or 'muted'
        local function vertex(a)
          local major,minor=ellipse.majorM*math.cos(a),ellipse.minorM*math.sin(a)
          return rawProject({northM=marker.northM+major*c-minor*s,eastM=marker.eastM+major*s+minor*c})
        end
        for segment=0,23 do
          local x,y=vertex(segment*math.pi/12)
          local tx,ty=vertex((segment+1)*math.pi/12)
          local first,last
          if scene.expanded then first,last=clipCircle(x-cx,y-cy,tx-x,ty-y,r)
          else first,last=clipPlot(x,y,tx-x,ty-y) end
          if first then line(x+(tx-x)*first,y+(ty-y)*first,x+(tx-x)*last,y+(ty-y)*last,role) end
        end
      else hiddenEllipses=hiddenEllipses+1 end
    end
  end
  scene.hiddenEllipses=hiddenEllipses
  local function clearLabel(x,y,w)
    if x<4 or x+w>map.width-4 or y<(forwardView and 42 or 78) or y+20>map.height-37 then return false end
    for _,m in ipairs(scene.markers) do
      if x<m.x+16 and x+w>m.x-16 and y<m.y+16 and y+20>m.y-16 then return false end
    end
    if ownProtect and x<ownProtect.x2 and x+w>ownProtect.x1 and y<ownProtect.y2 and y+20>ownProtect.y1 then return false end
    if ownLabel and x<ownLabel.x+ownLabel.w+4 and x+w+4>ownLabel.x and
        y<ownLabel.y+ownLabel.h+4 and y+24>ownLabel.y then return false end
    for _,b in ipairs(labels) do
      if x<b.x+b.w+4 and x+w+4>b.x and y<b.y+24 and y+24>b.y then return false end
    end
    return true
  end
  local peerLabels,localContacts={},{}
  for _,marker in ipairs(scene.markers) do localContacts[marker.name]=true end
  if dlink and dlink.available then
    for _,link in ipairs(dlink.associations) do
      local peer,target=dlink.wingmen[link.wingman],dlink.targets[link.target]
      if peer and target then
        local names=peerLabels[target.name] or {}
        names[#names+1]=peer.label
        peerLabels[target.name]=names
      end
    end
  end
  for _,marker in ipairs(priority) do
    local effect=({jammed='JAM',eccm='REACQ',burnthrough='BT'})[marker.jamming.state]
    local text=map.shortName(marker.displayName,18)
    if marker.track then text=marker.track.id..' '..map.shortName(marker.displayName,12)..' Q'..tostring(marker.track.quality) end
    if marker.track then text=text..(marker.track.tdoa and ' TD' or marker.track.tdoaRole and ' TD?' or '') end
    if declutter=='ALL' and marker.harmCode then text=text..' ['..marker.harmCode..']' end
    if effect then text=text..' '..effect end
    -- Reserve a full scaled glyph cell plus margin, rather than average
    -- character widths that can wrap short names in DCS's actual VR font.
    local peers=peerLabels[marker.name]
    if peers then
      marker.dlinkBadge=(marker.selected and 'YOU + ' or '')..table.concat(peers,', ')
    end
    local w=math.min(480,#text*13+8)
    local candidates={{marker.x-w/2,marker.y-37},{marker.x+18,marker.y-8},{marker.x-w-18,marker.y-8},
      {marker.x+18,marker.y+22},{marker.x-w-18,marker.y+22},
      {marker.x-w/2,marker.y+40},
      {marker.x+18,marker.y-60},{marker.x-w-18,marker.y-60}}
    local placed=false
    for _,p in ipairs(candidates) do
      if #scene.labels<30 and clearLabel(p[1],p[2],w) then
        labels[#labels+1]={x=p[1],y=p[2],w=w}
        placed=true
        label(text,p[1],p[2],marker.jamming.state=='unknown' and 'eligible' or marker.jamming.state,w)
        break
      end
    end
    if not placed then hiddenLabels=hiddenLabels+1 end
  end

  -- Connect every reported jammer effect, not just the inspected contact.
  -- End at the true plot point even when the clickable symbol is displaced.
  if not ownOutside then
    local phase=math.floor((finite(animationTime) and animationTime or 0)*4)%3
    for _,marker in ipairs(scene.markers) do
      local effect=marker.jamming.state
      if not marker.bearingOnly and (effect=='jammed' or effect=='burnthrough') then
        line(ox,oy,marker.plotX,marker.plotY,effect)
      elseif not marker.bearingOnly and effect=='eccm' then
        -- Same three-step indeterminate animation as the target's loading dots.
        local dx,dy=marker.plotX-ox,marker.plotY-oy
        for segment=0,2 do
          local a,b=segment/3+.025,(segment+1)/3-.025
          line(ox+dx*a,oy+dy*a,ox+dx*b,oy+dy*b,
            segment==phase and 'beam_eccm' or 'beam_eccmdim')
        end
      end
    end
  end
  if focused then
    local effect=focused.jamming.state
    if not ownOutside and not focused.bearingOnly and effect~='jammed' and effect~='burnthrough' and effect~='eccm' then
      line(ox,oy,focused.plotX,focused.plotY,'focus')
    end
    scene.detail=map.trackText(focused,true) or string.format('%s  |  %.1f nm  |  GRID BRG %03.0f  |  %s%s',focused.displayName,
      focused.rangeNm,focused.bearingDeg,focused.selected and 'PICKED' or 'ELIGIBLE',focused.offscale and ' / OFF SCALE' or '')..'  |  '..focused.jamming.label
  else
    scene.detail='No eligible emitter positions.'
  end
  scene.message=string.format('%d / %d plotted%s',#scene.markers,tonumber(snapshot.total) or #scene.markers,
    (tonumber(snapshot.omitted) or 0)>0 and ' / CONTACT LIMIT' or '')
  label(string.format('%d / %d contacts',#scene.markers,tonumber(snapshot.total) or #scene.markers),map.width-165,3,'muted',160)
  if dlink and dlink.available then
    local function dlLabel(text,x,y,width)
      if #scene.labels>=32 or not clearLabel(x,y,width) then return false end
      labels[#labels+1]={x=x,y=y,w=width}
      label(text,x,y,'own',width)
      return true
    end
    local function badge(text,x,y)
      local w=math.min(300,#text*12+10)
      if not dlLabel(text,x+16,y+18,w) and not dlLabel(text,x-w-16,y+18,w)
          and not dlLabel(text,x-w/2,y-38,w) then hiddenLabels=hiddenLabels+1 end
    end
    for _,marker in ipairs(priority) do
      if marker.dlinkBadge and declutter=='ALL' then badge(marker.dlinkBadge,marker.x,marker.y) end
    end
    local limit=320-#ownLines
    local peers={}
    for i,peer in ipairs(dlink.wingmen) do
      if peer.id==inspected then table.insert(peers,1,i) else peers[#peers+1]=i end
    end
    for _,index in ipairs(peers) do
      local peer=dlink.wingmen[index]
      if point(peer) then
        local x,y,outside=project(peer)
        if not outside and #scene.lines+4<=limit then
          local a=math.rad(finite(peer.headingDeg) and (peer.headingDeg-heading) or 0)
          local dx,dy=math.sin(a),-math.cos(a)
          local noseX,noseY=x+dx*10,y+dy*10
          local leftX,leftY=x-dx*6-dy*6,y-dy*6+dx*6
          local rightX,rightY=x-dx*6+dy*6,y-dy*6-dx*6
          line(noseX,noseY,leftX,leftY,'dlink')
          line(leftX,leftY,rightX,rightY,'dlink')
          line(rightX,rightY,noseX,noseY,'dlink')
          if finite(peer.headingDeg) then
            line(noseX,noseY,x+dx*18,y+dy*18,'dlink')
          end
          local width=math.min(220,#peer.label*12+10)
          if (declutter~='MIN' or peer.id==inspected) and not dlLabel(peer.label,x-width/2,y-30,width) then hiddenLabels=hiddenLabels+1 end
        end
      end
    end
    for _,target in ipairs(dlink.targets) do
      if snapshot.trackVersion~=1 and point(target) and not localContacts[target.name] and peerLabels[target.name] then
        local x,y,outside=project(target)
        if not outside and #scene.lines+4<=limit then
          line(x,y-6,x+6,y,'dlink'); line(x+6,y,x,y+6,'dlink')
          line(x,y+6,x-6,y,'dlink'); line(x-6,y,x,y-6,'dlink')
          local picked=ownSelections and ownSelections[target.name]
          if declutter=='ALL' then badge(tostring(target.displayName or target.name)..' / '..(picked and 'YOU + ' or '')..
            table.concat(peerLabels[target.name],', '),x,y) end
        end
      end
    end
    for _,index in ipairs(peers) do
      local peer=dlink.wingmen[index]
      if point(peer) then
        local x,y=rawProject(peer)
        for _,link in ipairs(dlink.associations) do
          local target=dlink.targets[link.target]
          local relevant=declutter=='ALL' or peer.id==inspected or
            (declutter=='NORMAL' and target and ((focused and target.name==focused.name) or
              (ownSelections and ownSelections[target.name])))
          if snapshot.trackVersion==1 then
            target=nil
            for _,marker in ipairs(scene.markers) do if marker.name==((dlink.targets[link.target] or {}).name) and not marker.bearingOnly then target=marker end end
          end
          if link.wingman==index and point(target) and relevant then
            local tx,ty=rawProject(target)
            local dx,dy=tx-x,ty-y
            local first,last
            if not scene.expanded then first,last=clipPlot(x,y,dx,dy)
            else first,last=clipCircle(x-cx,y-cy,dx,dy,r) end
            if first then
              local segments=math.min(10,math.max(1,math.ceil((last-first)*math.sqrt(dx*dx+dy*dy)/24)))
              if #scene.lines+segments<=limit then
                for i=0,segments-1 do
                  local a=first+(last-first)*(i+.15)/segments
                  local b=first+(last-first)*(i+.75)/segments
                  line(x+a*dx,y+a*dy,x+b*dx,y+b*dy,'dlink')
                end
              else omittedLinks=omittedLinks+1 end
            end
          end
        end
      end
    end
    scene.dlinkSummary=string.format('DL %d PEERS',#dlink.wingmen)
    -- Leave one fixed slot for the summary even when every badge was drawn.
    if #scene.labels>=32 then scene.labels[#scene.labels]=nil end
    label(scene.dlinkSummary,6,forwardView and 21 or 58,'own',180)
  end
  scene.dlinkCounts=string.format('%d tracks omitted / %d associations omitted / %d labels hidden / %d ellipses hidden',
    (tonumber(snapshot.omitted) or 0)+math.max(0,#ordered-#scene.markers)+(dlink and dlink.omittedTracks or 0),
    omittedLinks+(dlink and dlink.omittedSelections or 0),hiddenLabels,hiddenEllipses)
  -- Paint ownship last, above grid lines and target bearing lines.
  for _,item in ipairs(ownLines) do scene.lines[#scene.lines+1]=item end
  return scene
end

return map
