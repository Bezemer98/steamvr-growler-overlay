-- Native DCS widgets only. Avoid OverlayWidget's version-dependent draw API.
local renderer = {}
local colors={grid='0x344a57ff',own='0x59ccffff',selected='0x50dfb0ff'}
local function rounded(n) return math.floor(n+.5) end

function renderer.new(window, canvas, makeStatic, base)
  local self={lines={},labels={}}
  for i=1,104 do self.lines[i]=makeStatic() end
  for i=1,24 do self.labels[i]=makeStatic() end

  function self:resetTerrain()
    if self.terrain then
      local view=self.terrain
      pcall(function() view:setVisible(false) end)
      pcall(function() window:removeWidget(view) end)
      pcall(function() view:destroy() end)
      self.terrain=nil
    end
  end

  function self:hide()
    for _,item in ipairs(self.lines) do item:setVisible(false) end
    for _,item in ipairs(self.labels) do item:setVisible(false) end
    if self.terrain then self.terrain:setVisible(false) end
  end

  function self:draw(scene, scale, theme)
    self:hide()
    for i,line in ipairs(scene.lines) do
      local item=self.lines[i]
      if not item then break end
      local dx,dy=(line.x2-line.x1)*scale,(line.y2-line.y1)*scale
      local width,height=math.max(1,rounded(math.sqrt(dx*dx+dy*dy))),math.max(1,rounded(scale))
      local picture={file=base..'Growler_MapPixel.png',color=colors[line.role] or colors.grid,
        rect={x1=0,y1=0,x2=2,y2=2},size={horz=width,vert=height},
        horzAlign={type='min'},vertAlign={type='min'}}
      local state={{picture=picture}}
      item:setSkin({version=1,skinData={type='Static',params={insets={left=0,right=0,top=0,bottom=0}},
        states={released=state,disabled=state,hover=state,pressed=state,focused={}}}})
      item:setBounds(rounded((20+line.x1)*scale),rounded((296+line.y1)*scale),width,height)
      item:setPivotPoint(0,0)
      item:setAngle(math.deg(math.atan2(dy,dx)))
      item:setVisible(true)
      -- Geometry is also useful for the offline layout preview.
      item._mapLine={x1=(20+line.x1)*scale,y1=(296+line.y1)*scale,
                     x2=(20+line.x2)*scale,y2=(296+line.y2)*scale,color=colors[line.role] or colors.grid}
    end
    for i,label in ipairs(scene.labels) do
      local item=self.labels[i]
      if not item then break end
      item:setSkin(theme.skin('Static','map'..label.role,false))
      -- Fonts need explicit scaling; the panel resizes these dynamic widgets here.
      local skin=item:getSkin()
      for _,state in pairs(skin.skinData.states) do
        for _,part in ipairs(state) do if part.text then part.text.fontSize=rounded(12*scale) end end
      end
      item:setSkin(skin)
      item:setBounds(rounded((20+label.x)*scale),rounded((296+label.y)*scale),
                     rounded(math.min(165,620-label.x)*scale),rounded(math.min(17,286-label.y)*scale))
      item:setText(label.text); item:setVisible(true)
    end
  end

  function self:background(snapshot,rangeNm,scale)
    local ok,err=pcall(function()
      if not self.terrain then
        local view=require('GUIMapView').new()
        self.terrain=view -- retain partially initialized widgets for cleanup
        view:setVisible(false)
        window:insertWidget(view,window:getWidgetIndex(canvas)+1)
        view:removeMouseCallbacks()
        -- Load only DCS's declarative classifier, never mission-editor startup.
        local classifierFile=assert(loadfile('MissionEditor/data/NewMap/Classifier.lua'))
        setfenv(classifierFile,setmetatable({}, {__index=_G}))
        local classifier=classifierFile()
        view:loadClassifier(classifier)
        local terrain=require('terrain')
        local sw,ne=terrain.GetTerrainConfig('SW_bound'),terrain.GetTerrainConfig('NE_bound')
        assert(sw and ne,'Terrain bounds unavailable in this DCS session')
        view:setMapBounds(sw[1],sw[3],ne[1],ne[3])
        view:initEDTerrainGraphics()
        view:setMapMode('map')
        view:showLayer('USER OBJECTS',false)
        view:showLayer('SUPPLIERS OBJECTS',false)
        view:showLayer('MGRS GRID',false)
        view:showLayer('GEOGRAPHICAL GRID',false)
      end
      local view=self.terrain
      local width,height=rounded(620*scale),rounded(286*scale)
      view:setBounds(rounded(20*scale),rounded(296*scale),width,height)
      view:setCamera(snapshot.ownship.northM,snapshot.ownship.eastM)
      local metresPerPixel=rangeNm*1852/(125*scale)
      view:setScale(metresPerPixel*width)
      local native=require('gui_map')
      local n0,e0=native.GetMapPoint(view.widget,0,height/2)
      local n1,e1=native.GetMapPoint(view.widget,width,height/2)
      local actual=math.sqrt((n1-n0)^2+(e1-e0)^2)/width
      assert(actual>0 and actual<1e8,'Terrain projection unavailable')
      view:setScale(view:getScale()*metresPerPixel/actual)
      -- Verify alignment rather than display markers over misregistered terrain.
      local n,e=native.GetMapPoint(view.widget,width/2,height/2)
      local nr,er=native.GetMapPoint(view.widget,width/2+1,height/2)
      local nu,eu=native.GetMapPoint(view.widget,width/2,height/2-1)
      local tolerance=math.max(2,metresPerPixel*.03)
      assert(math.abs(n-snapshot.ownship.northM)<tolerance and
             math.abs(e-snapshot.ownship.eastM)<tolerance and
             math.abs(nr-n)<tolerance and math.abs(er-e-metresPerPixel)<tolerance and
             math.abs(nu-n-metresPerPixel)<tolerance and math.abs(eu-e)<tolerance,
             'Terrain projection does not match the tactical grid')
      view:setVisible(true)
    end)
    if not ok then
      self:resetTerrain()
      return false,tostring(err)
    end
    return true
  end
  return self
end

function renderer.location(marker)
  local ok,lat,lon=pcall(function()
    return require('terrain').convertMetersToLatLon(marker.northM,marker.eastM)
  end)
  if ok and type(lat)=='number' and type(lon)=='number' and lat==lat and lon==lon and
      math.abs(lat)<=90 and math.abs(lon)<=180 then
    return string.format('%s %.5f  %s %.5f',lat<0 and 'S' or 'N',math.abs(lat),lon<0 and 'W' or 'E',math.abs(lon))
  end
  return string.format('DCS GRID X %.0f / Z %.0f m',marker.northM,marker.eastM)
end
return renderer
