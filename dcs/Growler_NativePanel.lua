-- CLIENT ONLY: DCS renders and hit-tests this panel using its native VR mouse.
-- No OS mouse hooks, desktop focus calls, device disabling or keyboard locking.
local function boot()
  package.path = package.path .. ';.\\Scripts\\?.lua;.\\Scripts\\UI\\?.lua;'
  local socket = require('socket')
  local DialogLoader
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
  local window, statusLabel, messageLabel, emitterLabel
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
  local page, targetPage = 'MAIN', 1
  local controls, targets, targetButtons, groups = {}, {}, {}, {}
  local state = {}
  local hook = {}
  local uiReady, uiError, lastUiAttempt = false, '', -math.huge

  local function send(kind, action, value)
    sequence = sequence + 1
    local request = {v=1, token=token, session=session, id=sequence,
                     kind=kind, action=action, value=value, ui_ready=uiReady, ui_error=uiError}
    udp:send(net.lua2json(request))
    -- A command is never retried automatically: toggles must execute once.
  end

  local function widget(kind, text, x, y, w, h, group)
    local name = 'GrowlerWidget' .. tostring(#groups + 1)
    local item = DialogLoader.spawnWidget(name, {
      type=kind, params={text=text, bounds={x=x,y=y,w=w,h=h}, visible=true, enabled=true},
      skin={params={name=kind == 'Button' and 'buttonSkinAwacs' or 'staticSkin'}},
    }, nil, 'GrowlerNativePanel')
    window:insertWidget(item)
    groups[#groups+1] = {item=item, page=group, bounds={x,y,w,h}, skin=item:getSkin()}
    return item
  end

  local function setPage(name)
    page = name
    for _, entry in ipairs(groups) do
      entry.item:setVisible(shown and (entry.page == nil or entry.page == page))
    end
  end

  local function setShown(value)
    shown = value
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
        entry.item:setSkin(scaledSkin(entry.skin, scale))
      end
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
      send('set', action, value)
      messageLabel:setText('Command sent; waiting for server')
    end
  end

  local function row(group, y, label, action, field, values)
    widget('Static', label, 12, y, 628, 22, group)
    local width = math.floor(628 / #values)
    for i, option in ipairs(values) do
      local value = option[2]
      local button = widget('Button', option[1], 12+(i-1)*width, y+23, width-5, 35, group)
      button:addChangeCallback(function() command(action, value) end)
      button:setEnabled(false)
      controls[#controls+1] = {item=button, label=option[1], field=field, value=value}
    end
  end

  local function render()
    if not uiReady then return end
    for _, entry in ipairs(controls) do
      entry.item:setEnabled(ready and not paused)
      local current = state[entry.field]
      if type(current) == 'boolean' then current = current and 'ON' or 'OFF' end
      entry.item:setText((current == entry.value and '* ' or '') .. entry.label)
    end
    targetPage = math.max(1, math.min(targetPage, math.max(1, math.ceil(#targets / 8))))
    for i, button in ipairs(targetButtons) do
      local target = targets[(targetPage-1)*8+i]
      button:setText(target and ((target.selected and '[X] ' or '[ ] ') .. tostring(target.name)
                     .. (target.rangeNm and string.format('  %.1f nm', target.rangeNm) or '')) or '-')
      button:setEnabled(ready and not paused and state.targetingMode == 'MANUAL' and target ~= nil)
    end
    if ready then
      statusLabel:setText(string.format('%s | %s | Heat %.0f%% | OFF %s / DEF %s | Cool %.0fs',
        tostring(state.player or 'Pilot'), tostring(state.unit or 'Growler'), tonumber(state.heat) or 0,
        tostring(state.offPods or 0), tostring(state.defPods or 0), tonumber(state.lockoutSeconds) or 0))
    end
    local jammed = state.jammedSams or {}
    local lines = {}
    for i=1,math.min(6,#jammed) do lines[#lines+1] = tostring(jammed[i]) end
    emitterLabel:setText(#lines > 0 and table.concat(lines, '\n') or 'No live jammed emitters')
  end

  local function create()
    DialogLoader = DialogLoader or require('DialogLoader')
    window = assert(DialogLoader.spawnDialogFromFile(base .. 'Growler_NativePanel.dlg'), 'Cannot load native panel dialog')
    normalSkin = window:getSkin()
    baseWindowSkin = normalSkin
    lastWidth, lastHeight = baseWidth, baseHeight
    hiddenSkin = assert(require('Skin').getSkin('windowSkinChatMin'), 'Hidden window skin unavailable')
    window.onClose = function() setShown(false) end
    window:addCloseCallback(function() setShown(false) end)
    statusLabel = widget('Static', 'Waiting for native relay', 12, 12, 628, 28)
    messageLabel = widget('Static', 'Start the Growler native relay on this PC', 12, 43, 628, 42)
    for i, name in ipairs({'MAIN','TARGETS','RWR','ADVANCED'}) do
      local selectedPage = name
      local tab = widget('Button', name, 12+(i-1)*158, 88, 152, 32)
      tab:addChangeCallback(function() setPage(selectedPage) end)
    end
    row('MAIN',130,'Transmission','xmit','xmit',{{'OFF','OFF'},{'TRANSMIT','ON'}})
    row('MAIN',192,'Power','power','power',{{'LOW','LOW'},{'NORMAL','NORM'},{'HIGH','HIGH'}})
    row('MAIN',254,'Pod allocation','preset','preset',{{'OFFENSIVE','OFFENSIVE'},{'BALANCED','BALANCED'},{'DEFENSIVE','DEFENSIVE'}})
    row('MAIN',316,'Targeting','targeting','targetingMode',{{'AUTO','AUTO'},{'MANUAL','MANUAL'}})
    emitterLabel = widget('Static','No live jammed emitters',12,390,628,170,'MAIN')
    row('MAIN',580,'Manual selection','clear_targets','',{{'CLEAR TARGETS',''}})
    row('TARGETS',130,'Targeting','targeting','targetingMode',{{'AUTO','AUTO'},{'MANUAL','MANUAL'}})
    for i=1,8 do
      local index = i
      local button = widget('Button','-',12,202+(i-1)*40,628,36,'TARGETS')
      button:setEnabled(false)
      button:addChangeCallback(function()
        local target = targets[(targetPage-1)*8+index]
        if target and state.targetingMode == 'MANUAL' then command('target',target.name) end
      end)
      targetButtons[i] = button
    end
    local prev = widget('Button','Previous',12,530,307,34,'TARGETS')
    local nextPage = widget('Button','Next',331,530,309,34,'TARGETS')
    prev:addChangeCallback(function() targetPage=targetPage-1; render() end)
    nextPage:addChangeCallback(function() targetPage=targetPage+1; render() end)
    row('TARGETS',580,'Manual selection','clear_targets','',{{'CLEAR TARGETS',''}})
    row('RWR',130,'RWR / HTS feed','rwr','rwr',{{'ON','ON'},{'OFF','OFF'}})
    row('RWR',192,'Markers','rwr_mode','rwrMode',{{'NORMAL','NORMAL'},{'STICKY','STICKY'}})
    row('RWR',254,'Marker cleanup','clear_markers','',{{'CLEAR MARKERS',''}})
    row('ADVANCED',130,'Loadout','loadout','loadout',{{'1 ALQ99','1xALQ99'},{'2 ALQ99','2xALQ99'},{'3 ALQ99','3xALQ99'},{'2 ALQ249','2xALQ249'},{'2x249+99','2xALQ249_1xALQ99'}})
    row('ADVANCED',192,'Band','band','band',{{'BOTH','BOTH'},{'S-BAND','S-BAND'},{'X-BAND','X-BAND'}})
    row('ADVANCED',254,'Offensive bias','offensive_bias','offensiveBias',{{'AUTO','AUTO'},{'FORWARD','FORWARD'},{'LEFT','LEFT'},{'RIGHT','RIGHT'},{'AFT','AFT'}})
    row('ADVANCED',316,'Defensive sector','defensive_sector','defensiveSector',{{'ANY','ANY'},{'FORWARD','FORWARD'},{'LEFT','LEFT'},{'RIGHT','RIGHT'},{'AFT','AFT'}})
    row('ADVANCED',378,'Status display','display','displayMode',{{'COMPACT','COMPACT'},{'FULL','FULL'}})
    row('ADVANCED',440,'Messages','messages','messages',{{'LOW','LOW'},{'NORMAL','NORM'},{'DEBUG','DEBUG'}})
    row('ADVANCED',502,'Defaults','reset_defaults','',{{'RESET DEFAULTS',''}})
    local resetSize = widget('Button','Reset size',12,652,152,32)
    resetSize:addChangeCallback(function() resize(1) end)
    local close = widget('Button','Hide (Ctrl+Shift+J)',172,652,468,32)
    close:addChangeCallback(function() setShown(false) end)
    window:addHotKeyCallback('Ctrl+Shift+J', function()
      if running then setShown(not shown) end
    end)
    window:addSizeCallback(onResize)
    page='MAIN'; setShown(false)
    uiReady = true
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
      window=nil; controls={}; targetButtons={}; groups={}
    end
  end

  function hook.onSimulationStart() running=true; paused=false; ensureUi(socket.gettime()) end
  function hook.onMissionLoadEnd() running=true; paused=false; ensureUi(socket.gettime()) end
  function hook.onSimulationStop()
    running=false; ready=false; shown=false; state={}; targets={}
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
          ready=data.ready==true; state=data.status or {}; targets=data.targets or {}
          if uiReady then
            statusLabel:setText(state.message or (ready and 'Connected' or 'Waiting for authenticated Growler slot'))
            messageLabel:setText(tostring(data.message or ''))
          end
          render()
        end
      end
    end
    if now-lastReply > 2 then
      ready=false; state={}; targets={}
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
