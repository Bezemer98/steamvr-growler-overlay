-- Experimental, independent DCS GUIMapView. Never selects/reloads global terrain
-- or borrows NewMapView's shared F10/editor widget. Black works without this API.
local background = {}
local function finite(n) return type(n)=='number' and n==n and math.abs(n)<1e10 end
local function rounded(n) return math.floor(n+.5) end
local function fill(color)
  local state={{bkg={center_center=color,center_top=color,center_bottom=color,
    left_top=color,left_center=color,left_bottom=color,right_top=color,
    right_center=color,right_bottom=color,insets={left=0,right=0,top=0,bottom=0}}}}
  return {version=1,skinData={type='Static',params={insets={left=0,right=0,top=0,bottom=0}},
    states={released=state,disabled=state,hover=state,pressed=state,focused={}}}}
end

function background.new(parent, anchor, makeLayer)
  local self={brightness=70,contrast=100,mode='altitude'}
  local grey, dim=makeLayer(),makeLayer()
  grey:setSkin(fill('0x808080ff')); dim:setSkin(fill('0x000000ff'))
  grey:setEnabled(false); dim:setEnabled(false)
  grey:setVisible(false); dim:setVisible(false)
  local view, geometry, failed, lastError, bounds, rotation, rotationError

  function self:hide()
    if view then pcall(view.setVisible,view,false) end
    grey:setVisible(false); dim:setVisible(false)
  end

  function self:reset()
    self:hide()
    if view then
      pcall(parent.removeWidget,parent,view)
      pcall(view.destroy,view)
    end
    view=nil; geometry=nil; bounds=nil; failed=false; lastError=nil; self.appliedMode=nil; rotation=nil; rotationError=nil
  end

  -- Explicit retry, never rebuild a failed engine map every frame.
  function self:retry() self:reset() end

  local function create(scene,scale)
    view=assert(require('GUIMapView').new(),'GUIMapView unavailable')
    view:setVisible(false)
    view:removeMouseCallbacks()
    view:setEnabled(false)
    -- Window has getWidgetCount/getWidget; getWidgetIndex belongs to Panel.
    -- Use the actual child list, including any children created by the dialog.
    local anchorIndex
    for index=0,parent:getWidgetCount()-1 do
      if parent:getWidget(index)==anchor then anchorIndex=index; break end
    end
    assert(anchorIndex,'HSD background anchor missing')
    parent:insertWidget(view,anchorIndex+1)
    view:setBounds(rounded(scene.x*scale),rounded(scene.y*scale),
      rounded(scene.width*scale),rounded(scene.height*scale))
    local terrain=require('terrain')
    local sw,ne=terrain.GetTerrainConfig('SW_bound'),terrain.GetTerrainConfig('NE_bound')
    assert(type(sw)=='table' and type(ne)=='table' and finite(sw[1]) and finite(sw[3])
      and finite(ne[1]) and finite(ne[3]) and ne[1]>sw[1] and ne[3]>sw[3],
      'Loaded terrain bounds unavailable')
    -- Terrain configuration bounds are km; GUIMapView takes DCS grid meters.
    bounds={sw[1]*1000,sw[3]*1000,ne[1]*1000,ne[3]*1000}
    view:setMapBounds(unpack(bounds))
    local classifier=assert(loadfile('MissionEditor/data/NewMap/Classifier.lua'))(function(s) return s end)
    assert(type(classifier)=='table','Map classifier unavailable')
    view:loadClassifier(classifier)
    -- Background geography only: no F10 contacts, user objects or mission drawings.
    for _,name in ipairs({'USER OBJECTS','SUPPLIERS OBJECTS','DRAWINGS','MGRS GRID','GEOGRAPHICAL GRID','PARKINGS'}) do
      view:showLayer(name,false)
    end
    view:initEDTerrainGraphics()
  end

  local function sample(px,py)
    local x,y=view:widgetToWindow(px,py)
    local n,e=view:getMapPoint(x,y)
    assert(finite(n) and finite(e),'Map projection unavailable')
    return n,e
  end

  function self:draw(scene, scale)
    self:hide()
    if not scene.available then return true end
    if not scene.decentered then rotationError=nil end
    if failed then return false,lastError end
    if scene.decentered and rotationError then return false,rotationError end
    local ok,err=pcall(function()
      if not view then create(scene,scale) end
      local w,h=rounded(scene.width*scale),rounded(scene.height*scale)
      local x,y=rounded(scene.x*scale),rounded(scene.y*scale)
      view:setBounds(x,y,w,h)
      if self.appliedMode~=self.mode then view:setMapMode(self.mode); self.appliedMode=self.mode; geometry=nil end
      local projection=scene.projection
      local desired=projection.metresPerPixel/scale
      local n,e=scene.center.northM,scene.center.eastM
      local heading=projection.heading
      local angle=math.rad(heading)
      local sinHeading,cosHeading=math.sin(angle),math.cos(angle)
      local px,py=projection.x*scale,projection.y*scale
      local cameraN=n+((px-w/2)*sinHeading+(py-h/2)*cosHeading)*desired
      local cameraE=e+((py-h/2)*sinHeading-(px-w/2)*cosHeading)*desired
      if scene.decentered then
        rotation=view.setMapHeading or view.setMapRotation or view.setAngle
        assert(type(rotation)=='function','Native map exposes no rotation control')
      end
      local function aim()
        if rotation then rotation(view,scene.decentered and heading or 0) end
        view:setCamera(cameraN,cameraE)
      end
      -- Give the camera room to keep ownship centered near a terrain edge.
      -- Extend widget bounds only. The terrain data still ends at its edge.
      local margin=desired*(math.max(w,h)/2+2)+math.max(math.abs(cameraN-n),math.abs(cameraE-e))
      if n-margin<bounds[1] or e-margin<bounds[2] or n+margin>bounds[3] or e+margin>bounds[4] then
        bounds={math.min(bounds[1],n-margin),math.min(bounds[2],e-margin),
          math.max(bounds[3],n+margin),math.max(bounds[4],e+margin)}
        view:setMapBounds(unpack(bounds))
        geometry=nil
      end
      aim()
      local key=w..':'..h..':'..desired..':'..tostring(scene.decentered)
      if geometry~=key or scene.decentered then
        -- Calibrate with the engine projection rather than guessing whether
        -- SetScale means map width, height or a cartographic scale denominator.
        local requested=geometry==key and view:getScale() or desired*w
        local mismatch
        for attempt=1,3 do
          if geometry~=key or attempt>1 then view:setScale(requested) end
          -- A zoom can shift or clamp the camera. Recenter at the new scale
          -- before measuring the projection used by the tactical overlay.
          aim()
          local n0,e0=sample(px,py)
          local n1,e1=sample(px+64,py)
          local n2,e2=sample(px,py-64)
          local rightN,rightE=(n1-n0)/64,(e1-e0)/64
          local upN,upE=(n2-n0)/64,(e2-e0)/64
          local offsetN,offsetE=n0-n,e0-e
          local tolerance=desired*0.02
          if math.abs(rightN+sinHeading*desired)<tolerance and math.abs(rightE-cosHeading*desired)<tolerance
              and math.abs(upN-cosHeading*desired)<tolerance and math.abs(upE-sinHeading*desired)<tolerance
              and math.abs(offsetN)<desired and math.abs(offsetE)<desired then
            mismatch=nil
            break
          end
          mismatch=string.format('Map projection mismatch at heading %.0f / %g NM',heading,scene.rangeNm)
          local measured=math.sqrt(rightN*rightN+rightE*rightE)
          if measured<=0 then break end
          requested=view:getScale()*desired/measured
        end
        if mismatch then error(mismatch,0) end
        geometry=key
      end
      view:setVisible(true)
      -- Output = brightness * (contrast * map + (1-contrast) * mid-grey).
      -- 100% contrast is native; this reduces contrast, with no shader boost.
      grey:setBounds(x,y,w,h); dim:setBounds(x,y,w,h)
      grey:setOpacity(1-self.contrast/100); dim:setOpacity(1-self.brightness/100)
      grey:setVisible(self.contrast<100); dim:setVisible(self.brightness<100)
    end)
    if not ok then
      if scene.decentered then
        self:reset()
        rotationError=tostring(err):sub(1,200)
        log.write('GrowlerMapBackground',log.ERROR,rotationError)
        return false,rotationError
      end
      lastError=tostring(err):sub(1,200); failed=true
      self:hide()
      log.write('GrowlerMapBackground',log.ERROR,lastError)
      return false,lastError
    end
    return true
  end

  return self
end
return background
