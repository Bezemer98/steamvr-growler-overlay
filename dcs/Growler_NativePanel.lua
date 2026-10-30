-- CLIENT ONLY: DCS renders and hit-tests this panel using its native VR mouse.
-- No OS mouse hooks, desktop focus calls, device disabling or keyboard locking.
local function boot()
  package.path = package.path .. ';.\\Scripts\\?.lua;.\\Scripts\\UI\\?.lua;'
  local socket = require('socket')
  local DialogLoader
  local theme
  local base = lfs.writedir() .. [[Scripts\GrowlerNativePanel\]]
  local keyFile = assert(io.open(base .. 'local.key', 'r'), 'Native panel key missing; rerun installer')
  local token = keyFile:read('*a'):gsub('%s', '')
  keyFile:close()
  assert(#token == 64 and token:match('^[a-f0-9]+$'), 'Invalid native panel key')
  local udp = assert(socket.udp())
  assert(udp:setpeername('127.0.0.1', 44324))
  udp:settimeout(0)
  local session = tostring(socket.gettime())
  local sequence, lastAccepted, lastPoll, lastReply = 0, 0, 0, 0
  local running, paused, shown, ready = false, false, false, false
  local window, statusLabel, messageLabel, emitterLabel, contextLabel, transmissionLabel, heatLabel, allocationLabel
  local selectionLabel, selectionHint, emptyLabel, previousButton, nextButton
  local tactical, mapOverlay, mapMessage, mapDetail, mapRangeLabel, mapFitButton, mapRenderer
  local backgroundButton, locationButton
  local terrainWanted, locationWanted = false, false
  local mapData={available=false,message='Open MAP to request tactical positions'}
  local mapRangeIndex, mapFocus, mapSelection = 4, nil, ''
  local mapButtons, mapMarkers = {}, {}
  local mapError, renderMap
  local normalSkin, hiddenSkin
  local baseWindowSkin
  local baseWidth, baseHeight = 660, 720
  local lastWidth, lastHeight, resizing = baseWidth, baseHeight, false

  local function scaledSkin(source, scale)
    local result = {}
    for key, value in pairs(source) do
      if type(value) == 'table' then
        result[key] = scaledSkin(value, scale)
      elseif type(value) == 'number' and value > 0 and (key == 'fontSize' or key == 'lineHeight' or key == 'headerHeight') then
        result[key] = math.max(1, math.floor(value*scale+0.5))
      else
        result[key] = value
      end
    end
    return result
  end
  local page, targetPage, currentScale = 'OPERATE', 1, 1
  local controls, targets, targetButtons, groups = {}, {}, {}, {}
  local byWidget, tabs = {}, {}
  local state = {}
  local linkUp, resetArmedUntil = false, 0
  local hook = {}
  local uiReady, uiError, lastUiAttempt = false, '', -math.huge

  local function send(kind, action, value)
    sequence = sequence + 1
    local request = {v=1, token=token, session=session, id=sequence,
                     kind=kind, action=action, value=value, ui_ready=uiReady, ui_error=uiError,
                     map_visible=shown and page=='MAP'}
    udp:send(net.lua2json(request))
    -- A command is never retried automatically: toggles must execute once.
  end

  local function style(item, role, selected)
    local entry=byWidget[item]
    local key=role .. (selected and ':selected' or '')
    if entry and entry.styleKey~=key then
      entry.role=role; entry.selected=selected; entry.styleKey=key
      entry.skin=theme.skin(entry.kind,role,selected)
      item:setSkin(scaledSkin(entry.skin,currentScale))
    end
  end

  local function widget(kind, text, x, y, w, h, group, role)
    local name = 'GrowlerWidget' .. tostring(#groups + 1)
    local item = DialogLoader.spawnWidget(name, {
      type=kind, params={text=text, bounds={x=x,y=y,w=w,h=h}, visible=true, enabled=true},
      skin={params={name=kind == 'Button' and 'buttonSkinAwacs' or 'staticSkin'}},
    }, nil, 'GrowlerNativePanel')
    window:insertWidget(item)
    local entry={item=item,kind=kind,page=group,bounds={x,y,w,h}}
    groups[#groups+1]=entry; byWidget[item]=entry
    style(item,role or (kind=='Button' and 'button' or 'body'),false)
    return item
  end

  local function setPage(name)
    page = name
    if mapOverlay then mapOverlay:hide() end
    for _, entry in ipairs(groups) do
      local visible=shown and (entry.page == nil or entry.page == page)
      if entry.targetIndex then visible=visible and targets[(targetPage-1)*8+entry.targetIndex]~=nil end
      if entry.empty then visible=visible and #targets==0 end
      if entry.mapMarker or entry.mapDynamic then visible=false end
      entry.item:setVisible(visible)
    end
    for name,tab in pairs(tabs) do style(tab,'tab',page==name) end
    if renderMap then renderMap() end
  end

  local function setShown(value)
    shown = value
    if not shown then resetArmedUntil=0 end
    if not window then return end
    -- Keep the DCS shortcut host alive. Hiding the root window can stop its
    -- hotkey delivery; hide its skin/content and remove mouse hit-testing.
    window:setVisible(true)
    window:setSkin(shown and normalSkin or hiddenSkin)
    window:setHasCursor(shown)
    window:setResizable(shown)
    setPage(page)
  end

  local function resize(scale)
    if resizing then return end
    scale = math.max(0.6, math.min(1.8, scale))
    currentScale=scale
    resizing = true
    local ok, err = pcall(function()
      local width, height = math.floor(baseWidth*scale+0.5), math.floor(baseHeight*scale+0.5)
      lastWidth, lastHeight = width, height
      window:setSize(width, height)
      normalSkin = scaledSkin(baseWindowSkin, scale)
      window:setSkin(shown and normalSkin or hiddenSkin)
      for _, entry in ipairs(groups) do
        local b = entry.bounds
        entry.item:setBounds(math.floor(b[1]*scale+0.5), math.floor(b[2]*scale+0.5),
                             math.floor(b[3]*scale+0.5), math.floor(b[4]*scale+0.5))
        if entry.skin then entry.item:setSkin(scaledSkin(entry.skin, scale)) end
      end
      if renderMap then renderMap() end
    end)
    resizing = false
    if not ok then error(err) end
  end

  local function onResize()
    if resizing then return end
    local width, height = window:getSize()
    if width == lastWidth and height == lastHeight then return end
    -- The edge dragged determines the scale; expand the other dimension to
    -- preserve proportions. Always derive geometry/fonts from the base layout.
    if math.abs(width-lastWidth)/baseWidth >= math.abs(height-lastHeight)/baseHeight then
      resize(width/baseWidth)
    else
      resize(height/baseHeight)
    end
  end

  local function command(action, value)
    if ready and not paused then
      if action=='xmit' and value=='ON' and (tonumber(state.lockoutSeconds) or 0)>0 then return false end
      if action=='reset_defaults' then
        if socket.gettime()>resetArmedUntil then
          resetArmedUntil=socket.gettime()+5
          messageLabel:setText('Press CONFIRM RESET within 5 seconds to restore jammer settings.')
          return false
        end
        resetArmedUntil=0
      end
      send('set', action, value)
      messageLabel:setText('Command sent; waiting for server')
      return true
    end
    return false
  end

  local function row(group, y, label, action, field, values)
    widget('Static', label, 20, y, 620, 22, group,'section')
    local width = math.floor((620-(#values-1)*8) / #values)
    for i, option in ipairs(values) do
      local value = option[2]
      local role=option.role or 'button'
      local button = widget('Button', option[1], 20+(i-1)*(width+8), y+25, width, 42, group,role)
      button._growlerAction=action; button._growlerValue=value
      button:addChangeCallback(function()
        local sent=command(action,value)
        if action=='reset_defaults' then
          button:setText(resetArmedUntil>0 and 'CONFIRM RESET' or option[1])
        end
        if sent and option.page then setPage(option.page) end
      end)
      button:setEnabled(false)
      controls[#controls+1] = {item=button, label=option[1], field=field, value=value,action=action,role=role}
    end
  end

  renderMap=function()
    if not tactical or not mapMessage then return end
    if not shown or page~='MAP' then return end
    for _,button in ipairs(mapButtons) do button:setVisible(false) end
    local selected=false
    for _,contact in ipairs(type(mapData.contacts)=='table' and mapData.contacts or {}) do
      if type(contact)=='table' and contact.selected then selected=true end
    end
    mapFitButton:setEnabled(selected and mapData.available==true)
    mapRangeLabel:setText(string.format('%g nm outer ring',tactical.ranges[mapRangeIndex]))
    local scene=tactical.scene(mapData,tactical.ranges[mapRangeIndex],mapFocus)
    mapMessage:setText(mapError or scene.message)
    mapDetail:setText(scene.detail or 'Select an emitter for jamming, then open MAP. Markers inspect positions only.')
    if not mapOverlay then return end
    local drawn,drawError=pcall(mapOverlay.draw,mapOverlay,scene,currentScale,theme)
    if not drawn then
      mapOverlay:hide()
      local message='Map drawing failed: '..tostring(drawError):sub(1,180)
      if message~=mapError then log.write('GrowlerNativePanel',log.ERROR,message) end
      mapError=message; mapMessage:setText(message)
    end
    if terrainWanted and scene.available then
      local ok,err=mapOverlay:background(mapData,tactical.ranges[mapRangeIndex],currentScale)
      if not ok then
        terrainWanted=false
        mapError='Terrain unavailable; using clean grid. '..tostring(err):sub(1,160)
        log.write('GrowlerNativePanel',log.ERROR,mapError)
        mapMessage:setText(mapError)
      end
    end
    backgroundButton:setText(terrainWanted and 'BG: TERRAIN' or 'BG: CLEAN')
    style(backgroundButton,'button',terrainWanted)
    locationButton:setText(locationWanted and 'LOCATION: ON' or 'LOCATION: OFF')
    style(locationButton,'button',locationWanted)
    if locationWanted and scene.focused then
      mapDetail:setText(scene.detail..'\n'..mapRenderer.location(scene.focused))
    end
    mapMarkers=scene.markers
    for i,marker in ipairs(scene.markers) do
      local button=mapButtons[i]
      local bounds={20+marker.x-11,296+marker.y-11,22,22}
      byWidget[button].bounds=bounds
      button:setBounds(math.floor(bounds[1]*currentScale+.5),math.floor(bounds[2]*currentScale+.5),
                       math.floor(22*currentScale+.5),math.floor(22*currentScale+.5))
      button:setText(tostring(i)..(marker.offscale and '>' or ''))
      button:setVisible(true)
      style(button,'button',marker.selected)
    end
  end

  local function render()
    if not uiReady then return end
    if socket.gettime()>resetArmedUntil then resetArmedUntil=0 end
    local selectedCount=0
    for _,target in ipairs(targets) do if target.selected then selectedCount=selectedCount+1 end end
    for _, entry in ipairs(controls) do
      local enabled=ready and not paused
      if entry.action=='xmit' and entry.value=='ON' and (tonumber(state.lockoutSeconds) or 0)>0 then enabled=false end
      if entry.action=='clear_targets' then enabled=enabled and state.targetingMode=='MANUAL' and selectedCount>0 end
      entry.item:setEnabled(enabled)
      local current = state[entry.field]
      if type(current) == 'boolean' then current = current and 'ON' or 'OFF' end
      entry.item:setText(entry.action=='reset_defaults' and resetArmedUntil>0 and 'CONFIRM RESET' or entry.label)
      local active=current==entry.value and not (entry.action=='xmit' and entry.value=='OFF')
      style(entry.item,entry.role,active)
    end
    targetPage = math.max(1, math.min(targetPage, math.max(1, math.ceil(#targets / 8))))
    for i, button in ipairs(targetButtons) do
      local target = targets[(targetPage-1)*8+i]
      button:setText(target and ((target.selected and 'SELECTED  |  ' or '') .. tostring(target.name)
                     .. (target.rangeNm and string.format('  |  %.1f nm', target.rangeNm) or '')) or '')
      button:setEnabled(ready and not paused and state.targetingMode == 'MANUAL' and target ~= nil)
      button:setVisible(shown and page=='EMITTERS' and target~=nil)
      style(button,'button',target and target.selected==true)
    end
    emptyLabel:setVisible(shown and page=='EMITTERS' and #targets==0)
    previousButton:setEnabled(targetPage>1)
    nextButton:setEnabled(targetPage*8<#targets)
    selectionLabel:setText(string.format('%d emitters  |  %d selected  |  Page %d / %d',
      #targets,selectedCount,targetPage,math.max(1,math.ceil(#targets/8))))
    selectionHint:setText(state.targetingMode=='MANUAL' and 'Click an emitter to select or deselect it.'
      or 'Automatic targeting is active. Choose PICK MANUALLY to select specific emitters.')
    statusLabel:setText(paused and 'PAUSED' or (ready and 'READY' or (linkUp and 'NO GROWLER SLOT' or 'LINK OFFLINE')))
    style(statusLabel,ready and not paused and 'good' or 'warning',false)
    contextLabel:setText(ready and (tostring(state.player or 'Pilot')..'  /  '..tostring(state.unit or 'Growler'))
      or 'Connect to the server and occupy your Growler slot.')
    local cooling=tonumber(state.lockoutSeconds) or 0
    transmissionLabel:setText(not ready and 'EMISSION  --' or (cooling>0 and string.format('COOLDOWN  %.0fs',cooling)
      or (state.xmit and 'TRANSMIT ENABLED' or 'STANDBY')))
    style(transmissionLabel,cooling>0 and 'warning' or (state.xmit and ready and 'good' or 'status'),false)
    heatLabel:setText(ready and string.format('HEAT  %.0f%%',tonumber(state.heat) or 0) or 'HEAT  --')
    style(heatLabel,ready and (tonumber(state.heat) or 0)>=80 and 'warning' or 'status',false)
    allocationLabel:setText(ready and string.format('PODS  %s attack / %s protect',tostring(state.offPods or 0),tostring(state.defPods or 0))
      or 'PODS  --')
    local jammed = state.jammedSams or {}
    local lines = {}
    for i=1,math.min(2,#jammed) do lines[#lines+1] = tostring(jammed[i]) end
    emitterLabel:setText(#lines > 0 and ('JAMMING '..#jammed..'  |  '..table.concat(lines, ' / '))
      or (ready and 'No emitters currently reported as jammed.' or 'Jamming status appears when your Growler is ready.'))
    if emitterLabel.setTooltipText then emitterLabel:setTooltipText(table.concat(jammed,'\n')) end
    renderMap()
  end

  local function create()
    DialogLoader = DialogLoader or require('DialogLoader')
    window = assert(DialogLoader.spawnDialogFromFile(base .. 'Growler_NativePanel.dlg'), 'Cannot load native panel dialog')
    theme = assert(loadfile(base .. 'Growler_NativeTheme.lua'), 'Native theme missing; rerun installer')()
    tactical = assert(loadfile(base .. 'Growler_TacticalMap.lua'), 'Tactical map module missing; rerun installer')()
    normalSkin = theme.window(window:getSkin())
    baseWindowSkin = normalSkin
    lastWidth, lastHeight = baseWidth, baseHeight
    hiddenSkin = assert(require('Skin').getSkin('windowSkinChatMin'), 'Hidden window skin unavailable')
    window.onClose = function() setShown(false) end
    window:addCloseCallback(function() setShown(false) end)
    widget('Static','GROWLER  /  EW CONTROL',20,12,400,30,nil,'title')
    statusLabel=widget('Static','LINK OFFLINE',434,16,206,26,nil,'warning')
    contextLabel=widget('Static','Waiting for your Growler slot',20,47,620,22,nil,'muted')
    transmissionLabel=widget('Static','EMISSION  --',20,78,208,30,nil,'status')
    heatLabel=widget('Static','HEAT  --',238,78,146,30,nil,'status')
    allocationLabel=widget('Static','PODS  --',394,78,246,30,nil,'status')
    messageLabel=widget('Static','Start the Growler relay to connect.',20,114,620,26,nil,'muted')
    for i,name in ipairs({'OPERATE','EMITTERS','MAP','CONFIGURE','DISPLAY'}) do
      local selectedPage=name
      local tab=widget('Button',name,20+(i-1)*126,150,116,38,nil,'tab')
      tab:addChangeCallback(function() setPage(selectedPage) end)
      tabs[name]=tab
    end

    row('OPERATE',206,'TRANSMISSION','xmit','xmit',{
      {'TRANSMIT','ON',role='primary'},{'STOP TRANSMISSION','OFF',role='danger'}})
    widget('Static','Heat and cooldown follow the live jammer state.',20,278,620,22,'OPERATE','muted')
    row('OPERATE',310,'EMISSION POWER','power','power',{{'LOW','LOW'},{'NORMAL','NORM'},{'HIGH','HIGH'}})
    row('OPERATE',384,'POD STRATEGY','preset','preset',{
      {'ATTACK','OFFENSIVE'},{'BALANCED','BALANCED'},{'PROTECT','DEFENSIVE'}})
    widget('Static','ATTACK uses offensive pods. PROTECT uses defensive pods.',20,456,620,24,'OPERATE','muted')
    row('OPERATE',502,'TARGET SELECTION','targeting','targetingMode',{
      {'AUTOMATIC','AUTO'},{'SELECT EMITTERS','MANUAL',page='EMITTERS'}})
    emitterLabel=widget('Static','No emitters currently reported as jammed.',20,584,620,48,'OPERATE','body')

    row('EMITTERS',206,'TARGET SELECTION','targeting','targetingMode',{
      {'AUTO SELECT','AUTO'},{'PICK MANUALLY','MANUAL'}})
    selectionLabel=widget('Static','0 emitters  |  0 selected  |  Page 1 / 1',20,279,620,20,'EMITTERS','body')
    selectionHint=widget('Static','Choose PICK MANUALLY to select specific emitters.',20,301,620,18,'EMITTERS','muted')
    emptyLabel=widget('Static','No emitters available. Live contacts will appear here.',20,368,620,70,'EMITTERS','muted')
    byWidget[emptyLabel].empty=true
    for i=1,8 do
      local index=i
      local button=widget('Button','',20,328+(i-1)*32,620,29,'EMITTERS')
      button:setEnabled(false)
      byWidget[button].targetIndex=i
      button:addChangeCallback(function()
        local target=targets[(targetPage-1)*8+index]
        if target and state.targetingMode=='MANUAL' then command('target',target.name) end
      end)
      targetButtons[i]=button
    end
    previousButton=widget('Button','Previous',20,596,144,36,'EMITTERS')
    nextButton=widget('Button','Next',496,596,144,36,'EMITTERS')
    previousButton:addChangeCallback(function() targetPage=targetPage-1; render() end)
    nextButton:addChangeCallback(function() targetPage=targetPage+1; render() end)
    local clear=widget('Button','Clear selection',172,596,316,36,'EMITTERS')
    clear._growlerAction='clear_targets'; clear._growlerValue=''
    clear:addChangeCallback(function() command('clear_targets','') end)
    controls[#controls+1]={item=clear,label='Clear selection',action='clear_targets',field='',value='',role='button'}

    widget('Static','TACTICAL MAP / GRID NORTH',20,206,302,22,'MAP','section')
    locationButton=widget('Button','LOCATION: OFF',330,202,152,28,'MAP')
    backgroundButton=widget('Button','BG: CLEAN',490,202,150,28,'MAP')
    locationButton:addChangeCallback(function() locationWanted=not locationWanted; renderMap() end)
    backgroundButton:addChangeCallback(function() terrainWanted=not terrainWanted; mapError=nil; renderMap() end)
    mapMessage=widget('Static','Waiting for tactical positions',20,230,620,22,'MAP','muted')
    local zoomOut=widget('Button','-',20,258,44,28,'MAP')
    mapRangeLabel=widget('Static','50 nm outer ring',72,258,160,28,'MAP','body')
    local zoomIn=widget('Button','+',240,258,44,28,'MAP')
    mapFitButton=widget('Button','FIT SELECTED',296,258,166,28,'MAP')
    widget('Static','Cyan = your aircraft',472,258,168,28,'MAP','muted')
    zoomOut:addChangeCallback(function() mapRangeIndex=math.min(#tactical.ranges,mapRangeIndex+1); renderMap() end)
    zoomIn:addChangeCallback(function() mapRangeIndex=math.max(1,mapRangeIndex-1); renderMap() end)
    mapFitButton:addChangeCallback(function() mapRangeIndex=tactical.fit(mapData); renderMap() end)
    local canvas=widget('Static','',20,296,620,286,'MAP','plot')
    canvas._mapLayer=true
    mapRenderer=assert(loadfile(base..'Growler_MapRenderer.lua'))()
    mapOverlay=mapRenderer.new(window,canvas,function()
      local item=widget('Static','',20,296,1,1,'MAP','muted')
      item._mapLayer=true; byWidget[item].mapDynamic=true
      item:setVisible(false)
      return item
    end,base)
    for i=1,12 do
      local index=i
      local button=widget('Button',tostring(i),20,296,22,22,'MAP')
      button._mapLayer=true; byWidget[button].mapMarker=true
      button:addChangeCallback(function()
        local marker=mapMarkers[index]
        if marker then mapFocus=marker.name; renderMap() end
      end)
      mapButtons[i]=button
    end
    mapDetail=widget('Static','Select an emitter, then open MAP.',20,594,620,44,'MAP','body')

    row('CONFIGURE',206,'INSTALLED PODS','loadout','loadout',{
      {'1x ALQ-99','1xALQ99'},{'2x ALQ-99','2xALQ99'},{'3x ALQ-99','3xALQ99'},
      {'2x ALQ-249','2xALQ249'},{'MIXED PODS','2xALQ249_1xALQ99'}})
    widget('Static','Mixed pods = 2x ALQ-249 + 1x ALQ-99.',20,278,620,22,'CONFIGURE','muted')
    row('CONFIGURE',310,'JAMMING BAND','band','band',{{'BOTH','BOTH'},{'S-BAND','S-BAND'},{'X-BAND','X-BAND'}})
    row('CONFIGURE',384,'ATTACK DIRECTION','offensive_bias','offensiveBias',{
      {'AUTO','AUTO'},{'FORWARD','FORWARD'},{'LEFT','LEFT'},{'RIGHT','RIGHT'},{'AFT','AFT'}})
    row('CONFIGURE',458,'PROTECTION SECTOR','defensive_sector','defensiveSector',{
      {'ANY','ANY'},{'FORWARD','FORWARD'},{'LEFT','LEFT'},{'RIGHT','RIGHT'},{'AFT','AFT'}})
    widget('Static','Set up pod availability and coverage here. Return to OPERATE for transmission and power.',20,548,620,60,'CONFIGURE','muted')

    row('DISPLAY',206,'RWR / HTS FEED','rwr','rwr',{{'ON','ON'},{'OFF','OFF'}})
    row('DISPLAY',280,'RWR MARKERS','rwr_mode','rwrMode',{{'NORMAL','NORMAL'},{'STICKY','STICKY'}})
    row('DISPLAY',354,'MARKER CLEANUP','clear_markers','',{{'CLEAR MARKERS',''}})
    row('DISPLAY',428,'IN-GAME STATUS DISPLAY','display','displayMode',{{'COMPACT','COMPACT'},{'FULL','FULL'}})
    row('DISPLAY',502,'MESSAGE DETAIL','messages','messages',{{'LOW','LOW'},{'NORMAL','NORM'},{'DEBUG','DEBUG'}})
    row('DISPLAY',576,'RESTORE JAMMER SETTINGS','reset_defaults','',{{'RESET JAMMER SETTINGS','',role='danger'}})

    local resetSize=widget('Button','Reset size',20,660,150,30,nil,'tab')
    resetSize:addChangeCallback(function() resize(1) end)
    local close=widget('Button','Hide  /  Ctrl+Shift+J',180,660,460,30,nil,'tab')
    close:addChangeCallback(function() setShown(false) end)
    window:addHotKeyCallback('Ctrl+Shift+J', function()
      if running then setShown(not shown) end
    end)
    window:addSizeCallback(onResize)
    page='OPERATE'; setShown(false)
    uiReady = true
    render()
    log.write('GrowlerNativePanel', log.INFO, 'Native DCS widgets ready; toggle Ctrl+Shift+J')
  end

  local function ensureUi(now)
    if uiReady or now-lastUiAttempt < 2 then return end
    lastUiAttempt = now
    local ok, err = pcall(create)
    if ok then
      uiError = ''
    else
      local message = tostring(err):sub(1,500)
      if message ~= uiError then log.write('GrowlerNativePanel',log.ERROR,'GUI creation failed: '..message) end
      uiError = message
      if window then pcall(function() window:destroy() end) end
      window=nil; controls={}; targetButtons={}; groups={}; byWidget={}; tabs={}; mapButtons={}; mapOverlay=nil; mapError=nil
    end
  end

  function hook.onSimulationStart() running=true; paused=false; ensureUi(socket.gettime()) end
  function hook.onMissionLoadEnd() running=true; paused=false; ensureUi(socket.gettime()) end
  function hook.onSimulationStop()
    if mapOverlay then mapOverlay:resetTerrain() end
    mapError=nil; mapFocus=nil; mapSelection=''
    running=false; ready=false; linkUp=false; shown=false; state={}; targets={}; mapData={available=false,message='No active mission'}
    if uiReady then setShown(false); render() end
  end
  function hook.onMissionLoadBegin() hook.onSimulationStop() end
  function hook.onSimulationPause() paused=true; render() end
  function hook.onSimulationResume() paused=false; render() end
  function hook.onSimulationFrame()
    if not running then return end
    local now = socket.gettime()
    ensureUi(now)
    if now-lastPoll >= 0.25 then send('poll'); lastPoll=now end
    for _=1,16 do
      local raw = udp:receive(60001)
      if not raw then break end
      if #raw <= 60000 then
        local ok, data = pcall(net.json2lua,raw)
        if ok and type(data)=='table' and data.v==1 and data.session==session
           and type(data.id)=='number' and data.id>lastAccepted and data.id<=sequence
           and type(data.status)=='table' and type(data.targets)=='table' then
          lastAccepted=data.id; lastReply=now
          ready=data.ready==true; linkUp=data.connected==true or ready
          state=data.status or {}; targets=data.targets or {}
          mapData=type(data.map)=='table' and data.map or {available=false,message='Update the native relay for tactical positions'}
          local names={}
          for _,contact in ipairs(type(mapData.contacts)=='table' and mapData.contacts or {}) do
            if type(contact)=='table' and contact.selected and type(contact.name)=='string' then names[#names+1]=contact.name end
          end
          table.sort(names)
          local signature=table.concat(names,'|')
          if signature~=mapSelection and signature~='' then mapRangeIndex=tactical.fit(mapData) end
          mapSelection=signature
          if uiReady then
            statusLabel:setText(state.message or (ready and 'Connected' or 'Waiting for authenticated Growler slot'))
            messageLabel:setText(resetArmedUntil>now and 'Press CONFIRM RESET within 5 seconds to restore jammer settings.'
              or tostring(data.message or ''))
          end
          render()
        end
      end
    end
    if now-lastReply > 2 then
      ready=false; linkUp=false; state={}; targets={}; mapData={available=false,message='Relay unavailable; tactical positions hidden'}
      if uiReady then
        statusLabel:setText('Native relay unavailable; controls disabled')
        messageLabel:setText('Start: python -m overlay.native_panel --config config/connection.lan.json')
      end
      render()
    end
  end
  DCS.setUserCallbacks(hook)
  log.write('GrowlerNativePanel',log.INFO,'Loaded: DCS owns mouse and rendering; no input capture')
end

local ok, err = pcall(boot)
if not ok then log.write('GrowlerNativePanel',log.ERROR,tostring(err)) end
