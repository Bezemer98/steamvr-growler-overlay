-- CLIENT ONLY: DCS renders and hit-tests this panel using its native VR mouse.
-- No OS mouse hooks, desktop focus calls, device disabling or keyboard locking.
local function boot()
  package.path = package.path .. ';.\\Scripts\\?.lua;.\\Scripts\\UI\\?.lua;'
  local socket = require('socket')
  local DialogLoader
  local theme
  local base = lfs.writedir() .. [[Scripts\GrowlerNativePanel\]]
  local localFrames=assert(loadfile(base..'Growler_LocalFrames.lua'))().new()
  local framesLogged,lastDecodeWarning=false,-math.huge
  local keyFile = assert(io.open(base .. 'local.key', 'r'), 'Native panel key missing; rerun installer')
  local token = keyFile:read('*a'):gsub('%s', '')
  keyFile:close()
  assert(#token == 64 and token:match('^[a-f0-9]+$'), 'Invalid native panel key')
  local udp = assert(socket.udp())
  assert(udp:setpeername('127.0.0.1', 44324))
  udp:settimeout(0)
  pcall(function() udp:setoption('recv-buffer-size',262144) end)
  local session = tostring(socket.gettime())
  local sequence, lastAccepted, lastPoll, lastReply = 0, 0, 0, 0
  local running, paused, shown, ready = false, false, false, false
  local window, statusLabel, messageLabel, contextLabel, transmissionLabel, heatLabel, allocationLabel, loadoutLabel
  local selectionLabel, selectionHint, emptyLabel, previousButton, nextButton
  local tactical, mapOverlay, mapRangeLabel, mapFitButton, mapRenderer, mapBackground
  local hsd={declutter='NORMAL',preset='TACTICAL',dlinkScope='FLIGHT',dlink={},mapView=true,pending={},rangeIndex=4,filter='ALL',filterButtons={},jamCards={},emitterRange=100,jetSelection={},jetStart=51}
  local esm={section='SETUP',controls={},sections={}}
  local jamming={controls={},selectors={},selected=nil}
  esm.jamming=jamming
  local renderESM
  local mapData={available=false,message='Open MAP to request tactical positions'}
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
  local page, targetPage, currentScale = 'MAP', 1, 1
  local controls, targets, targetButtons, groups = {}, {}, {}, {}
  local byWidget, tabs = {}, {}
  local state = {}
  local linkUp, resetArmedUntil = false, 0
  local hook = {}
  local ew = {generation=0, linkStatus='RELAY OFFLINE'}
  local rpcOk, rpc = pcall(require, 'RPC')
  local rpcAvailable = rpcOk and type(rpc)=='table' and type(rpc.method)=='table' and type(rpc.sendEvent)=='function'
    and type(net.send_rpc_request)=='function' and type(net.get_server_id)=='function'
  local function currentEndpoint()
    if ew.disconnected or type(net.get_server_host)~='function' then return '' end
    local host=net.get_server_host()
    return type(host)=='string' and #host<=80 and host or ''
  end
  local function matchHex(value)
    return type(value)=='string' and #value==32 and value:match('^[a-f0-9]+$')
  end
  ew.available = rpcAvailable and rpc.method.GrowlerEWReplyV1==nil
  if ew.available then
    rpc.method.GrowlerEWReplyV1=function(sender,version,correlation,id,ok,payload)
      local pending=ew.pending
      if not pending or ew.reply or version~=1 or sender~=net.get_server_id()
        or ew.host=='' or ew.host~=currentEndpoint() or socket.gettime()-pending.sentAt>5
        or id~=pending.id or correlation~=pending.correlation
        or type(ok)~='boolean' or type(payload)~='string' or #payload>4096 then return end
      ew.reply={ticket=pending.ticket,ok=ok,payload=payload}
    end
  end
  local function sendSessionRequest(request, now)
    if not ew.available or type(request)~='table' or not matchHex(request.ticket)
      or (ew.pending and ew.pending.ticket==request.ticket)
      or not ew.host or ew.host=='' or ew.host~=currentEndpoint() then return end
    local dest=net.get_server_id()
    if type(dest)~='number' then return end
    local id, correlation=request.id,request.generation
    if id==0 then
      correlation=request.ticket
    elseif type(id)~='number' or id<1 or id>2147483647 or id%1~=0
      or type(correlation)~='string' or #correlation>64
      or type(request.kind)~='string' or #request.kind>7
      or type(request.action)~='string' or #request.action>40
      or type(request.value)~='string' or #request.value>256
      or type(request.context)~='string' or #request.context>128 then return end
    ew.reply=nil
    ew.pending={ticket=request.ticket,id=id,correlation=correlation,sentAt=now}
    if id==0 then
      pcall(rpc.sendEvent,dest,'GrowlerEWHelloV1',1,correlation)
    else
      pcall(rpc.sendEvent,dest,'GrowlerEWRequestV1',1,correlation,id,request.kind,request.action,request.value,request.context)
    end
  end
  local uiReady, uiError, lastUiAttempt = false, '', -math.huge

  local function send(kind, action, value)
    sequence = sequence + 1
    local request = {v=1, token=token, session=session, id=sequence,
                     kind=kind, action=action, value=value, ui_ready=uiReady, ui_error=uiError,
                     local_frames=1,map_visible=shown,dlink_scope=shown and page=='MAP' and not hsd.jetBusy and hsd.dlinkScope or 'OFF',
                     map_page=page=='EMITTERS' and targetPage or 0,map_filter=hsd.filter,
                     map_range=hsd.emitterRange,waypoint_start=hsd.jetStart,
                     command_context=state.commandContext,ew_active=currentEndpoint()~='',
                     ew_supported=ew.available,ew_reply=ew.reply}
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
    if group and group~='MAP' then y=y-72 end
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
    if name~='MAP' or not shown then
      hsd.expandMode=false; hsd.mapMotion=nil; hsd.dlinkMotion=nil
    end
    if name~='ESM' then esm.popup=nil end
    page = name
    jamming.popup=nil
    if mapOverlay then mapOverlay:hide() end
    if mapBackground then mapBackground:hide() end
    for _, entry in ipairs(groups) do
      local visible=shown and not hsd.jetBusy and not entry.transfer and (entry.page == nil or entry.page == page)
      if entry.transfer then visible=shown and hsd.jetBusy==true end
      if entry.targetIndex then visible=visible and (hsd.filtered or targets)[(targetPage-1)*8+entry.targetIndex]~=nil end
      if entry.hideOnHsd then visible=visible and page~='MAP' end
      if entry.empty then visible=visible and #(hsd.filtered or targets)==0 end
      if entry.mapMarker or entry.mapDynamic then visible=false end
      if entry.mapAdjust then visible=visible and hsd.mapSettings==true and (not entry.terrainAdjust or hsd.mapView) end
      if entry.esmSection then visible=visible and entry.esmSection==esm.section end
      if entry.esmFocus then visible=visible and (type(state.esm)=='table' and state.esm.task=='FOCUS') end
      if entry.esmPopup then visible=false end
      if entry.jammingNew then visible=visible and state.jammingVersion~=nil end
      if entry.podPopup then visible=false end
      if entry.jammingLegacy then visible=visible and state.jammingVersion==nil end
      entry.item:setVisible(visible)
    end
    for name,tab in pairs(tabs) do style(tab,'tab',page==name) end
    if renderMap then renderMap() end
    if renderESM then renderESM() end
    if jamming.render then jamming.render() end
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
        entry.item._mapBounds=nil
        entry.item:setBounds(math.floor(b[1]*scale+0.5), math.floor(b[2]*scale+0.5),
                             math.floor(b[3]*scale+0.5), math.floor(b[4]*scale+0.5))
        if entry.skin then entry.item:setSkin(scaledSkin(entry.skin, scale)) end
      end
      if renderMap then renderMap() end
      if renderESM then renderESM() end
      if jamming.render then jamming.render() end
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
    if ready and not paused and not hsd.jetBusy then
      if action:sub(1,4)=='esm_' and (state.esmSettingsVersion~=4 or state.esmSettingsTransportVersion~=4) then return false end
      if action:sub(1,4)=='esm_' and (state.esm or {}).detailOmitted then return false end
      if action=='pod_target' and (state.podAssignmentVersion~=1 or state.podAssignmentTransportVersion~=1) then return false end
      if action:sub(1,4)=='pod_' and (state.jammingVersion~=1 or state.jammingTransportVersion~=1) then return false end
      if action=='preset' and state.jammingVersion~=nil and (state.jammingVersion~=1 or state.jammingTransportVersion~=1) then return false end
      if action=='xmit' and value=='ON' and not jamming.canTransmit() then return false end
      if action=='xmit' and value=='ON' and state.targetingMode~='MANUAL' then return false end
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
      hsd.notice='Command sent; waiting for server'; hsd.noticeUntil=socket.gettime()+5
      return true
    end
    return false
  end

  local function pickTarget(name)
    if not ready or paused or state.targetingMode~='MANUAL' or hsd.pending[name] then return false end
    for _,target in ipairs(targets) do
      if target.name==name then
        if command('target',name) then
          hsd.pending[name]={before=target.selected==true,time=socket.gettime(),id=sequence}
          return true
        end
        return false
      end
    end
    messageLabel:setText('Emitter list refreshing; this target is not currently selectable.')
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

  jamming.bands={ALQ99_LOW={'VHF_UHF','L_S'},ALQ99_HIGH={'C','X','KU'},ALQ249_MID={'L_S','C','X'}}
  jamming.names={ALQ99_LOW='ALQ-99 LOW',ALQ99_HIGH='ALQ-99 HIGH',ALQ249_MID='ALQ-249 MID'}
  jamming.bandNames={VHF_UHF='VHF / UHF',L_S='L / S',C='C',X='X',KU='Ku / HIGH'}
  function jamming.canTransmit()
    return state.jammingVersion==nil or (state.jammingVersion==1 and state.jammingTransportVersion==1 and #(state.jammingPods or {})>0)
  end
  function jamming.legacyStart() return #groups+1 end
  function jamming.legacyEnd(first) for i=first,#groups do groups[i].jammingLegacy=true end end
  function jamming.selectedPod()
    local pods=type(state.jammingPods)=='table' and state.jammingPods or {}
    for i,pod in ipairs(pods) do if i<=3 and pod.id==jamming.selected then return pod end end
    jamming.selected=pods[1] and pods[1].id or nil
    return pods[1]
  end
  function jamming.allowed(pod,action,value)
    if not pod then return false end
    if action=='pod_power' then return pod.mode=='BARRAGE' end
    if action=='pod_role' and value=='PROTECT' then return pod.mode=='DECEPTION' end
    if action=='pod_mode' and value=='BARRAGE' then return pod.role~='PROTECT' end
    if action=='pod_type' then
      return state.loadoutSource=='MANUAL' and (pod.type=='ALQ99_LOW' or pod.type=='ALQ99_HIGH')
    end
    if action=='pod_band' then
      for _,band in ipairs(jamming.bands[pod.type] or {}) do if band==value then return true end end
      return false
    end
    return jamming.bands[pod.type]~=nil
  end
  function jamming.select(index)
    local pods=type(state.jammingPods)=='table' and state.jammingPods or {}
    if ready and not paused and state.jammingVersion==1 and state.jammingTransportVersion==1 and pods[index] then
      jamming.selected=pods[index].id; jamming.render()
    end
  end
  function jamming.place(item,x,y,w,h)
    local entry=byWidget[item]
    entry.bounds={x,y,w,h}
    item:setBounds(math.floor(x*currentScale+.5),math.floor(y*currentScale+.5),math.floor(w*currentScale+.5),math.floor(h*currentScale+.5))
  end
  function jamming.identity(pod)
    return table.concat({tostring(state.missionGeneration),tostring(state.slotId),tostring(state.unit),
      tostring((state.esm or {}).eventEpoch),pod.id,pod.type,pod.mode,pod.role,pod.band,tostring(pod.capacity)},'|')
  end
  function jamming.pod(id)
    for _,pod in ipairs(state.jammingPods or {}) do if pod.id==id then return pod end end
  end
  function jamming.editable()
    return ready and not paused and not hsd.jetBusy and state.jammingVersion==1 and state.jammingTransportVersion==1
  end
  function jamming.open(id,slot)
    local pod=jamming.pod(id)
    if not jamming.editable() or not pod or pod.role~='ATTACK' or slot>pod.capacity then return end
    if state.podAssignmentVersion~=1 or state.podAssignmentTransportVersion~=1 then
      messageLabel:setText('Update server mission and hook for pod channel assignments.'); return
    end
    if jamming.pending then return end
    jamming.popup={pod=id,slot=slot,page=1,identity=jamming.identity(pod)}
    jamming.render()
  end
  function jamming.reason(pod,target,slot)
    local track=type(target.track)=='table' and target.track or {}
    if not track.id then return 'NO ESM TRACK' end
    if not target.jamSupported then return 'UNSUPPORTED' end
    if target.band~=pod.band then return 'BAND '..(jamming.bandNames[target.band] or 'MISMATCH') end
    if track.state~='FRESH' or (tonumber(track.age) or 100)>6 then return 'STALE' end
    if (tonumber(track.quality) or 0)<(pod.mode=='DECEPTION' and 4 or (state.barrageMinQuality or 3)) then return 'QUALITY REQUIRED' end
    for _,other in ipairs(state.jammingPods or {}) do
      if other.role=='ATTACK' then
        for index,ch in ipairs(other.channels or {}) do
          if ch[1]==track.id and (other.id~=pod.id or index~=slot) then return 'IN '..other.id..' / CH'..index end
        end
      end
    end
  end
  function jamming.choose(trackId)
    local popup=jamming.popup
    local pod=popup and jamming.pod(popup.pod)
    if not pod or popup.identity~=jamming.identity(pod) or not jamming.editable() then return end
    if trackId~='NONE' then
      local valid=false
      for _,t in ipairs(targets) do if t.track and t.track.id==trackId and not jamming.reason(pod,t,popup.slot) then valid=true end end
      if not valid then return end
    end
    local value=pod.id..':'..popup.slot..':'..trackId
    if command('pod_target',value) then
      jamming.pending={pod=pod.id,slot=popup.slot,track=trackId,time=socket.gettime(),identity=jamming.identity(pod)}
      jamming.popup=nil
    end
    jamming.render()
  end
  function jamming.make(kind,text,x,y,w,h,role,popup)
    local item=widget(kind,text,x,y+72,w,h,'OPERATE',role)
    byWidget[item].jammingNew=true
    byWidget[item].podPopup=popup==true
    return item
  end
  function jamming.createCards()
    jamming.cards={}
    for i=1,3 do
      local card={items={},controls={},index=i}; jamming.cards[i]=card
      local function make(kind,label,role)
        local w=jamming.make(kind,label,20,140,200,30,role)
        card.items[#card.items+1]=w; return w
      end
      card.bg=make('Button','','button')
      card.bg._esmLayer=true
      card.title=make('Static','','compactTitle')
      card.role=make('Button','','button')
      card.role:addChangeCallback(function()
        local pod=jamming.pod(card.id)
        if pod and jamming.editable() and pod.mode=='DECEPTION' then
          command('pod_role',pod.id..':'..(pod.role=='ATTACK' and 'PROTECT' or 'ATTACK'))
        end
      end)
      for _,spec in ipairs({{'pod_mode','mode',{'BARRAGE','DECEPTION'}},
          {'pod_band','band',{'VHF_UHF','L_S','C','X','KU'}},{'pod_power','power',{'LOW','NORM','HIGH'}}}) do
        for _,value in ipairs(spec[3]) do
          local action,field,choice=spec[1],spec[2],value
          local label=action=='pod_band' and jamming.bandNames[value] or value=='NORM' and 'MID' or value
          local w=make('Button',label,'button')
          w._growlerAction=action
          w:addChangeCallback(function()
            local pod=jamming.pod(card.id)
            if jamming.editable() and jamming.allowed(pod,action,choice) and not jamming.popup then command(action,pod.id..':'..choice) end
          end)
          card.controls[#card.controls+1]={item=w,action=action,field=field,value=choice}
        end
      end
      card.bandLabel=make('Static','BAND','section'); card.powerLabel=make('Static','POWER','section')
      card.channelsLabel=make('Static','','section'); card.heat=make('Static','','muted')
      card.channels={}
      for slot=1,2 do
        local index=slot
        local w=make('Button','','button'); card.channels[slot]=w
        w:addChangeCallback(function() jamming.open(card.id,index) end)
      end
    end
    jamming.notice=jamming.make('Static','',20,132,620,48,'muted')
    jamming.popupWidgets={}; jamming.popupRows={}
    local function popup(kind,label,role)
      local w=jamming.make(kind,label,20,140,306,30,role,true)
      w._esmLayer=true; jamming.popupWidgets[#jamming.popupWidgets+1]=w; return w
    end
    jamming.popupBg=popup('Button','','focus')
    jamming.popupTitle=popup('Static','','body')
    jamming.popupClose=popup('Button','X','button')
    jamming.popupClose:addChangeCallback(function() jamming.popup=nil; jamming.render() end)
    for i=1,3 do
      local w=popup('Button','','button'); jamming.popupRows[i]=w
      w:addChangeCallback(function() if w._growlerTrack and w._growlerEligible then jamming.choose(w._growlerTrack) end end)
    end
    jamming.popupPrevious=popup('Button','<','button'); jamming.popupNext=popup('Button','>','button')
    jamming.popupPage=popup('Static','','muted')
    jamming.popupPrevious:addChangeCallback(function() if jamming.popup then jamming.popup.page=math.max(1,jamming.popup.page-1); jamming.render() end end)
    jamming.popupNext:addChangeCallback(function() if jamming.popup then jamming.popup.page=jamming.popup.page+1; jamming.render() end end)
    jamming.popupClear=popup('Button','CLEAR CHANNEL','button')
    jamming.popupClear:addChangeCallback(function() jamming.choose('NONE') end)
  end
  function jamming.renderPopup()
    local popup=jamming.popup
    local pod=popup and jamming.pod(popup.pod)
    if not jamming.editable() or page~='OPERATE' or not shown or not pod or popup.identity~=jamming.identity(pod) then
      popup=nil; jamming.popup=nil
    end
    for _,w in ipairs(jamming.popupWidgets) do w:setVisible(popup~=nil) end
    if not popup then return end
    local choices={}
    for i,t in ipairs(targets) do if i<=180 then choices[#choices+1]={target=t,reason=jamming.reason(pod,t,popup.slot)} end end
    table.sort(choices,function(a,b)
      if (a.reason==nil)~=(b.reason==nil) then return a.reason==nil end
      return tostring((a.target.track or {}).id or a.target.name)<tostring((b.target.track or {}).id or b.target.name)
    end)
    local total=math.max(1,math.ceil(#choices/3)); popup.page=math.max(1,math.min(total,popup.page))
    local x=20
    for _,card in ipairs(jamming.cards) do if card.id==pod.id then x=math.min(334,byWidget[card.bg].bounds[1]) end end
    local y=230
    jamming.place(jamming.popupBg,x,y,306,300)
    jamming.place(jamming.popupTitle,x+10,y+8,236,26)
    jamming.popupTitle:setText(pod.id..' / CH'..popup.slot..' / SELECT TARGET')
    jamming.place(jamming.popupClose,x+258,y+8,38,26)
    for i,w in ipairs(jamming.popupRows) do
      local choice=choices[(popup.page-1)*3+i]
      jamming.place(w,x+10,y+44+(i-1)*54,286,48)
      w:setVisible(choice~=nil)
      if choice then
        local t=choice.target; local tr=t.track or {}
        local estimate=tonumber(tr.rangeNm)
        local detail=choice.reason or ('Q'..tostring(tr.quality or 0)..' / '..(jamming.bandNames[t.band] or '?')..(estimate and string.format(' / EST %.0f NM',estimate) or ''))
        w:setText(tostring(tr.id or '?')..' / '..tactical.shortName(t.displayName or t.name,24)..'\n'..detail)
        w._growlerTrack=tr.id; w._growlerEligible=choice.reason==nil
        w:setEnabled(choice.reason==nil); w:setTooltipText((t.displayName or t.name)..' | '..detail)
        style(w,'button',false)
      end
    end
    jamming.place(jamming.popupPrevious,x+10,y+214,42,28); jamming.popupPrevious:setEnabled(popup.page>1)
    jamming.place(jamming.popupPage,x+60,y+214,176,28); jamming.popupPage:setText('PAGE '..popup.page..' / '..total)
    jamming.place(jamming.popupNext,x+254,y+214,42,28); jamming.popupNext:setEnabled(popup.page<total)
    jamming.place(jamming.popupClear,x+10,y+254,286,32)
  end
  jamming.render=function()
    if not jamming.cards then return end
    local active=state.jammingVersion~=nil
    local pods=type(state.jammingPods)=='table' and state.jammingPods or {}
    local compatible=state.jammingVersion==1 and state.jammingTransportVersion==1
    if jamming.pending then
      local pending=jamming.pending; local pod=jamming.pod(pending.pod)
      local ch=pod and (pod.channels or {})[pending.slot] or {}
      if not ready or not pod or pending.identity~=jamming.identity(pod) or socket.gettime()-pending.time>5 or
          ch[1]==(pending.track=='NONE' and '' or pending.track) then jamming.pending=nil end
    end
    for _,card in ipairs(hsd.jamCards) do
      card.title:setVisible(shown and not hsd.jetBusy and not active)
      card.status:setVisible(shown and not hsd.jetBusy and not active)
    end
    for _,tab in pairs(tabs) do local b=byWidget[tab].bounds; jamming.place(tab,b[1],active and 68 or 94,b[3],b[4]) end
    -- Retain the existing manual subtype selector on CONFIGURE.
    for _,entry in ipairs(jamming.selectors) do
      local pod=pods[entry.index]
      entry.item:setText(pod and (pod.id..' | '..(jamming.names[pod.type] or pod.type)) or 'NO POD')
      entry.item:setEnabled(jamming.editable() and pod~=nil)
      style(entry.item,'button',pod~=nil and pod.id==jamming.selected)
    end
    local selected=jamming.selectedPod()
    for _,entry in ipairs(jamming.controls) do
      entry.item:setEnabled(jamming.editable() and jamming.allowed(selected,entry.action,entry.value))
      entry.item._growlerValue=selected and selected.id..':'..entry.value or ''
      style(entry.item,'button',selected~=nil and selected[entry.field]==entry.value)
    end
    jamming.typeLabel:setText(selected and ('SIMULATED POD TYPE | '..selected.id) or 'SIMULATED POD TYPE')
    jamming.configHint:setText(state.loadoutSource=='MANUAL' and 'Manual simulation: choose installed pods above, then their low/high type here.' or 'Detected pod types follow the installed CJS loadout.')
    local visible=shown and page=='OPERATE' and active and not hsd.jetBusy
    local narrow=#pods>=3
    for i,card in ipairs(jamming.cards) do
      local pod=pods[i]; card.id=pod and pod.id
      for _,w in ipairs(card.items) do w:setVisible(visible and pod~=nil) end
      if pod then
        local width=narrow and 200 or #pods==1 and 620 or 306
        local x=20+(i-1)*(width+8); local inner=width-24
        jamming.place(card.bg,x,118,width,narrow and 510 or 410)
        jamming.place(card.title,x+10,128,inner,24); card.title:setText(pod.id..' / '..(jamming.names[pod.type] or pod.type))
        style(card.title,narrow and 'body' or 'compactTitle',false)
        local roleWidth=narrow and inner or pod.role=='PROTECT' and 104 or 84
        jamming.place(card.role,x+width-12-roleWidth,narrow and 164 or 154,roleWidth,26)
        card.role:setText(pod.role..' v'); card.role:setEnabled(jamming.editable() and pod.mode=='DECEPTION')
        card.role:setTooltipText('PROTECT uses automatic DECEPTION channels. Select DECEPTION before changing role.')
        card.role._growlerAction='pod_role'; card.role._growlerValue=pod.id..':'..(pod.role=='ATTACK' and 'PROTECT' or 'ATTACK')
        local modeY=narrow and 204 or 182; local bandY=narrow and 264 or 232; local powerY=narrow and 326 or 288
        local modes=0; local powers=0
        for _,entry in ipairs(card.controls) do
          local index,count,y
          if entry.action=='pod_mode' then modes=modes+1; index=modes; count=2; y=modeY
          elseif entry.action=='pod_power' then powers=powers+1; index=powers; count=3; y=powerY
          else
            local bands=jamming.bands[pod.type] or {}
            count=#bands; y=bandY
            for n,band in ipairs(bands) do if band==entry.value then index=n end end
          end
          entry.item:setVisible(visible and index~=nil)
          if index then
            local bw=(inner-(count-1)*6)/count
            jamming.place(entry.item,x+12+(index-1)*(bw+6),y,bw,28)
          end
          entry.item:setEnabled(jamming.editable() and jamming.allowed(pod,entry.action,entry.value))
          entry.item._growlerValue=pod.id..':'..entry.value
          style(entry.item,'button',pod[entry.field]==entry.value)
        end
        jamming.place(card.bandLabel,x+12,bandY-22,inner,18)
        jamming.place(card.powerLabel,x+12,powerY-22,inner,18)
        card.powerLabel:setText(pod.mode=='DECEPTION' and 'POWER / FIXED OUTPUT' or 'BARRAGE POWER')
        jamming.place(card.channelsLabel,x+12,narrow and 370 or 328,inner,20)
        card.channelsLabel:setText(pod.role=='PROTECT' and 'GUARD / AUTOMATIC' or 'TARGET CHANNELS')
        for slot,w in ipairs(card.channels) do
          local ch=(pod.channels or {})[slot] or {''}
          local assigned=type(ch[1])=='string' and ch[1]~=''
          local limit=narrow and math.max(8,17-#tostring(ch[1] or '')) or 25
          local title=assigned and (ch[1]..' / '..tactical.shortName(ch[2] or 'UNKNOWN',limit)) or pod.role=='PROTECT' and 'AUTO / WAITING' or 'SELECT TARGET'
          local stateText=assigned and tostring(ch[3] or 'STANDBY') or pod.role=='PROTECT' and 'NO QUALIFIED THREAT' or 'CLICK TO ASSIGN'
          if pod.role=='PROTECT' and not assigned and ch[3] then
            title='AUTO / PROTECT'
            stateText=ready and tostring(ch[3]) or 'UNAVAILABLE'
          end
          local quality=assigned and (' / Q'..tostring(ch[4] or 0)) or ''
          if stateText=='ANALYSING' then stateText=stateText..' '..tostring(ch[5] or 0)..'%' end
          local estimate=tonumber(ch[6]); local range=estimate and string.format('EST %.0f NM',estimate) or ''
          local detail=stateText..quality
          w:setText(slot..'  '..title..(pod.role=='ATTACK' and ' v' or '')..'\n'..detail..(range~='' and ((narrow and '\n' or ' / ')..range) or ''))
          jamming.place(w,x+12,(narrow and 400 or 360)+(slot-1)*(narrow and 84 or 64),inner,narrow and 74 or 56)
          w:setVisible(visible and slot<=(tonumber(pod.capacity) or 0))
          w._growlerPodChannel=pod.id..':'..slot
          w:setEnabled(jamming.editable() and (pod.role=='PROTECT' or (state.podAssignmentVersion==1 and state.podAssignmentTransportVersion==1 and not jamming.pending)))
          w:setTooltipText(pod.id..' / CHANNEL '..slot..' | '..title..' | '..detail..' | '..range..(pod.role=='ATTACK' and ' | Click to select or clear this channel.' or ' | Automatic missile defence. Each attempt occupies this channel for 10 seconds.'))
          style(w,pod.role=='PROTECT' and 'pod_guard' or assigned and ch[3]=='JAMMED' and 'pod_jammed' or assigned and ch[3]=='REACQ' and 'pod_reacq' or 'button',false)
        end
        jamming.place(card.heat,x+12,narrow and 582 or 492,inner,22)
        card.heat:setText(string.format('HEAT %.0f%% / %d OF %d',tonumber(pod.heat) or 0,tonumber(pod.used) or 0,tonumber(pod.capacity) or 0))
      end
    end
    local notice=not compatible and 'UPDATE SERVER AND CLIENT FOR POD CONTROLS' or #pods==0 and 'NO JAMMER PODS AVAILABLE' or
      (state.podAssignmentVersion~=1 or state.podAssignmentTransportVersion~=1) and 'UPDATE SERVER MISSION AND HOOK FOR CHANNEL TARGET SELECTION' or ''
    jamming.notice:setText(notice); jamming.notice:setVisible(visible and notice~='')
    if #pods>0 then jamming.place(jamming.notice,20,102,620,16) end
    heatLabel:setTooltipText((tonumber(state.jamReportsOmitted) or 0)>0 and (tostring(state.jamReportsOmitted)..' REPORTS OMITTED from supplemental jam text; pod channel state remains authoritative.') or 'Hottest pod heat')
    jamming.renderPopup()
    local height=active and page=='OPERATE' and not hsd.jetBusy and (#pods>=3 and 680 or 570) or 720
    if active and page=='OPERATE' and not hsd.jetBusy then jamming.place(messageLabel,20,height-46,620,18)
    else jamming.place(messageLabel,20,674,620,18) end
    if baseHeight~=height and not resizing then baseHeight=height; resize(currentScale) end
  end

  renderMap=function(frameTime)
    if not tactical or not hsd.mapNote then return end
    if hsd.jetBusy then
      if mapOverlay then mapOverlay:hide() end
      if mapBackground then mapBackground:hide() end
      for _,button in ipairs(mapButtons) do button:setVisible(false) end
      return
    end
    if not shown or page~='MAP' then return end
    for _,button in ipairs(mapButtons) do button:setVisible(false) end
    local selected=false
    local targetByName,ownSelections={},{}
    for _,target in ipairs(targets) do
      if target.selected then ownSelections[target.name]=true end
    end
    if type(state.selectedTargets)=='table' then
      ownSelections={}
      for _,name in ipairs(state.selectedTargets) do ownSelections[name]=true end
    end
    for _,target in ipairs(targets) do targetByName[target.name]=target end
    for _,contact in ipairs(type(mapData.contacts)=='table' and mapData.contacts or {}) do
      if type(contact)=='table' then
        local target=targetByName[contact.name]
        contact.displayName=contact.displayName or (target and target.displayName) or
          (type(state.targetLabels)=='table' and state.targetLabels[contact.name])
        if state.targetingMode=='MANUAL' then contact.selected=ownSelections[contact.name]==true end
        contact.harmCode=target and type(target.harmCodes)=='string' and target.harmCodes:match('^%d[%d/]*$')
        contact.jamming=tactical.jamming(ready and state.xmit and state.jammedSams or {},contact.name or '')
        if contact.selected then selected=true end
      end
    end
    mapFitButton:setEnabled(selected and mapData.available==true)
    if not paused then hsd.animationTime=frameTime or socket.gettime() end
    hsd.lastMapDraw=hsd.animationTime
    local dl=hsd.dlink.scope==hsd.dlinkScope and hsd.dlink or {}
    local peers=dl.wingmen or {}
    local inspected
    for _,peer in ipairs(peers) do if peer.id==hsd.dlinkInspect then inspected=peer; break end end
    if not inspected then hsd.dlinkInspect=nil end
    hsd.dlinkButton:setText('DL '..hsd.dlinkScope)
    hsd.dlinkButton:setTooltipText(hsd.dlinkScope=='OFF' and 'EW datalink hidden' or
      not state.ewDatalink and 'EW datalink unavailable with this server adapter' or
      dl.available and 'Cycle Flight / Global / Off' or 'Waiting for fresh EW datalink')
    hsd.dlinkInspectButton:setEnabled(#peers>0)
    hsd.dlinkInspectButton:setText(inspected and (inspected.label..(inspected.tx and ' TX' or ' STBY')) or 'DL INFO')
    local detail={}
    if inspected then
      detail[1]=inspected.id..(inspected.tx and ' / TX ON' or ' / TX OFF')
      local picks={}
      for _,link in ipairs(dl.associations) do
        local target=dl.targets[link.target]
        if dl.wingmen[link.wingman]==inspected and target then
          picks[#picks+1]=target.displayName or target.name
        end
      end
      detail[2]=#picks>0 and 'Selected: '..table.concat(picks,', ') or 'No plotted selections'
    end
    hsd.dlinkInspectButton:setTooltipText(#detail>0 and table.concat(detail,'\n') or 'Cycle friendly aircraft and inspect EW selections')
    local displayedMap,displayedDl=mapData,dl
    if not paused then
      local previous,fraction=tactical.motion(hsd.mapMotion,hsd.animationTime)
      if previous then
        displayedMap=setmetatable({ownship=tactical.pose(previous.ownship,mapData.ownship,fraction)},{__index=mapData})
      end
      previous,fraction=tactical.motion(hsd.dlinkMotion,hsd.animationTime)
      if previous and previous.scope==dl.scope and dl.wingmen then
        local prior={}
        for _,peer in ipairs(previous.wingmen or {}) do prior[peer.id]=peer end
        local wingmen={}
        for i,peer in ipairs(dl.wingmen) do wingmen[i]=tactical.pose(prior[peer.id],peer,fraction) end
        displayedDl=setmetatable({wingmen=wingmen},{__index=dl})
      end
    end
    local scene=tactical.scene(displayedMap,tactical.ranges[hsd.rangeIndex],hsd.focus,hsd.expandName,hsd.animationTime,
      displayedDl,hsd.dlinkInspect,ownSelections,hsd.declutter,hsd.decentered,hsd.esmGuide)
    hsd.guideButton:setText(hsd.esmGuide and 'GUIDE ON' or 'GUIDE OFF')
    style(hsd.guideButton,'button',hsd.esmGuide==true)
    hsd.guideButton:setTooltipText(scene.guide and string.format('ESM guide for %s | %s | GRID HDG %s | 10 NM line; 2 NM cooperative projection',scene.guide.displayName,scene.guide.status,tactical.bearingText(scene.guide.headingDeg)) or
      'Toggle ESM lateral-baseline guide for the focused fresh track. Uses measured/estimated geometry. Terrain and threats are outside this guide.')
    hsd.orientationButton:setText(hsd.decentered and 'DCNTR' or 'N UP')
    style(hsd.orientationButton,'button',hsd.decentered==true)
    hsd.declutterButton:setText(hsd.declutter)
    hsd.declutterButton:setTooltipText(scene.dlinkCounts or 'Cycle HSD declutter')
    hsd.detail:setText(scene.detail or '')
    local focused=scene.focused
    local track=focused and focused.track
    local td=type(state.esm)=='table' and state.esm or {}
    local fusion=track and (track.tdoa and 'TDOA ACTIVE' or track.tdoaRole and 'TDOA WAIT' or track.source=='FUSED' and 'COOPERATIVE AOA' or 'LOCAL AOA')
    local cue=track and string.format('%s | %d RX',fusion,track.contributors or 1) or ''
    local tooltip={cue}
    for i,job in ipairs(td.tdoaSlots or {}) do
      if track and job.id==track.id and job.kind~='EMPTY' then
        cue=cue..' | SLOT '..i
        tooltip[#tooltip+1]=job.status or ''
        if not track.tdoa then cue=cue..' | '..(({['POOR CROSSING ANGLE']='GEOMETRY',['PARTNER NOT OBSERVING']='NO SIGNAL',['WAITING FOR PARTNER']='WAIT PARTNER'})[job.status] or 'WAIT') end
        if job.sharedBy then cue=cue..' | Shared by '..tactical.shortName(job.sharedBy,12) end
      end
    end
    if cue=='' then cue=focused and (focused.dlinkBadge or (focused.selected and 'YOU' or '')) or '' end
    hsd.participants:setText(cue)
    hsd.participants:setTooltipText(table.concat(tooltip,'\n')..(track and track.sharedBy and '\nShared by '..track.sharedBy or '')..
      (focused and focused.dlinkBadge and '\n'..focused.dlinkBadge or ''))
    hsd.tdoaBadge:setText(type(td.tdoaUsed)=='number' and ('TDOA '..td.tdoaUsed..'/2') or 'TDOA --')
    hsd.tdoaBadge:setVisible(not hsd.mapSettings)
    local guidance=track and track.guidance
    hsd.guideStatus:setText(hsd.esmGuide and guidance and guidance.status or '')
    hsd.guideStatus:setVisible(not hsd.mapSettings and hsd.esmGuide==true)
    hsd.tdoaBadge:setTooltipText('TDOA slots in use, including partner jobs. TD = timing active; TD? = assigned and waiting. Open ESM TDOA to manage completion and release.')
    hsd.detail:setTooltipText((hsd.backgroundError and hsd.backgroundError..'\n' or '')..(scene.detail or '')..(scene.focused and scene.focused.dlinkBadge and '\n'..scene.focused.dlinkBadge or ''))
    hsd.scene=scene
    if not scene.expanded then hsd.expandName=nil end
    mapRangeLabel:setText(string.format('%g NM',scene.rangeNm or tactical.ranges[hsd.rangeIndex]))
    hsd.expandButton:setText(scene.expanded and 'RETURN' or hsd.expandMode and 'CANCEL EXPAND' or 'EXPAND x4')
    hsd.expandButton:setEnabled(ready and not paused and scene.available==true)
    style(hsd.expandButton,'button',hsd.expandMode==true)
    if hsd.expandButton.setTooltipText then
      hsd.expandButton:setTooltipText(scene.expanded and ('Return from '..tostring(scene.focused and scene.focused.displayName or 'transmitter')) or
        (hsd.expandMode and 'Choose an entity to expand. Manual jammer picks stay unchanged.' or 'Press Expand, then choose an entity. Manual jammer picks stay unchanged.'))
    end
    if mapBackground then
      mapBackground:hide()
      local terrainVisible,rotationError=hsd.mapView,nil
      if hsd.mapView then
        local drawn,err=mapBackground:draw(scene,currentScale)
        terrainVisible=drawn
        if not drawn then
          if scene.decentered then rotationError='DCNTR terrain unavailable: '..err
          else hsd.mapView=false; hsd.backgroundError='MAP unavailable: '..err end
        end
      end
      if scene.decentered and not terrainVisible then scene.title.text=scene.title.text..' / BLACK' end
      hsd.viewButton:setText(terrainVisible and hsd.preset or 'BLACK')
      style(hsd.viewButton,'button',terrainVisible)
      hsd.viewButton:setEnabled(not rotationError)
      hsd.viewButton:setTooltipText(rotationError or hsd.backgroundError or 'Cycle TACTICAL / CHART / BLACK')
      hsd.orientationButton:setTooltipText(rotationError or 'Switch grid north-up / aircraft heading-up with ownship offset')
      for _,entry in ipairs(groups) do
        if entry.mapAdjust then entry.item:setVisible(hsd.mapSettings==true and (not entry.terrainAdjust or terrainVisible)) end
      end
      hsd.brightnessLabel:setText('BRT '..mapBackground.brightness)
      hsd.contrastLabel:setText('CON '..mapBackground.contrast)
      hsd.mapStyle:setText(({map='STREET',altitude='ELEV',satellite='SAT'})[mapBackground.mode])
    end
    if mapOverlay then
      local drawn,drawError=pcall(mapOverlay.draw,mapOverlay,scene,currentScale,theme)
      if not drawn then
        mapOverlay:hide()
        local message='HSD drawing failed: '..tostring(drawError):sub(1,160)
        if message~=mapError then log.write('GrowlerNativePanel',log.ERROR,message) end
        mapError=message
      else mapError=nil end
    end
    hsd.mapNote:setText(mapError or hsd.backgroundError or (hsd.expandMode and not scene.expanded and 'Select an entity to expand. Jammer picks stay unchanged.' or scene.message))
    local showNote=not scene.available or mapError~=nil or (hsd.expandMode==true and not scene.expanded)
    hsd.mapNote:setVisible(showNote)
    hsd.detail:setVisible(not showNote)
    mapMarkers=scene.markers
    for i,marker in ipairs(scene.markers) do
      local button=mapButtons[i]
      local size=tactical.markerSize
      local bounds={tactical.x+marker.x-size/2,tactical.y+marker.y-size/2,size,size}
      byWidget[button].bounds=bounds
      button:setBounds(math.floor(bounds[1]*currentScale+.5),math.floor(bounds[2]*currentScale+.5),
                       math.floor(size*currentScale+.5),math.floor(size*currentScale+.5))
      local pending=hsd.pending[marker.name]~=nil
      button._growlerMapTarget=marker.name
      button:setText((hsd.cardNumbers and hsd.cardNumbers[marker.name] or '')..
        (pending and '*' or marker.bearingOnly and '?' or marker.offscale and '>' or marker.track and '+' or ''))
      button:setVisible(true)
      button:setEnabled(ready and not paused and (hsd.expandMode or not pending))
      style(button,'track_'..marker.jamming.state..(marker.track and '_estimate' or '')..
        (scene.focused==marker and '_focus' or ''),marker.selected)
      if button.setTooltipText then button:setTooltipText(marker.displayName..' | '..
        (tactical.trackText(marker) or string.format('%.1f NM | BRG %03.0f | %s',marker.rangeNm,marker.bearingDeg,marker.jamming.label))..
        (marker.track and ' | '..marker.jamming.label or '')..
        (pending and ' / awaiting server' or marker.selected and ' / picked' or ' / eligible')..
        (marker.dlinkBadge and ' / '..marker.dlinkBadge or '')) end
    end
  end

  renderESM=function()
    if not esm.focusLabel then return end
    local supported=state.esmSettingsVersion==4 and state.esmSettingsTransportVersion==4
    local e=ready and supported and type(state.esm)=='table' and state.esm or {}
    local f=e.focus
    if not ready or hsd.jetBusy or page~='ESM' or e.detailOmitted then esm.popup=nil end
    local available=ready and supported and not paused and not hsd.jetBusy and not esm.popup and not e.detailOmitted
    esm.focusLabel:setText(f and (f.id..' | '..f.label..' | Q'..f.quality..'  v') or 'Select track  v')
    esm.status:setText(string.format('%s | %d / %d building | %.2fx speed | %d TDOA slots / 2',
      e.task or 'BALANCED',e.activeCount or 0,e.capacity or 5,e.rate or 1,e.tdoaUsed or 0))
    local test=e.testReceiver
    if test then
      esm.status:setText(string.format('SIM %s | PARTNER %d/2 slots | %s | YOU %d/2 TDOA',
        not test.enabled and 'OFF' or test.busy and 'BUSY' or 'ON',test.used or 0,
        test.pending and 'APPLYING' or test.live and 'RECEIVER ACTIVE' or 'RECEIVER DISABLED',e.tdoaUsed or 0))
    end
    esm.coopHeader:setText(test and ('SIM PARTNER '..(test.enabled and 'ENABLED' or 'DISABLED')..' | '..
      (not test.enabled and 'RECEIVER OFF' or test.busy and 'SLOTS BUSY' or 'SLOTS FREE')..(test.pending and ' | APPLYING' or ' | APPLIED')..'\n'..
      (test.lastResult or ('Last F10: '..tostring(test.lastAction or 'Helper ready')))) or
      'TDOA COOPERATION\nOwn requests and accepted partner jobs share two timing slots.')
    esm.limiting:setText(not ready and 'ESM unavailable' or not supported and 'Update server hook, mission and client for ESM settings v4.' or
      e.detailOmitted and 'Detail exceeds reply capacity; use F10 or shorten mission names.' or
      f and ('Q'..f.quality..' | '..f.limiting..' | '..(f.tdoa and 'TDOA ACTIVE' or f.source=='FUSED' and 'COOPERATIVE AOA' or 'LOCAL AOA')) or 'Background bearing warnings remain available.')
    esm.details:setText(f and string.format('QUALITY          Q%d\nEST. POSITION    %s\n95%% ELLIPSE      %s\nAGE              %ds\nCONTRIBUTORS     %d\nFUSION           %s',
      f.quality,f.latitude and string.format('%.4f / %.4f',f.latitude,f.longitude) or 'RANGE UNRESOLVED',
      f.majorM and string.format('%.2f x %.2f km (full size)',f.majorM*2/1000,(f.minorM or 0)*2/1000) or 'BEARING ONLY',
      f.age or 0,f.contributors or 0,f.tdoa and 'TDOA ACTIVE' or f.source=='FUSED' and 'COOPERATIVE AOA' or 'LOCAL AOA') or 'Select a track for its estimated location, uncertainty and contributors.')
    esm.coop:setText(f and f.guidance and (f.guidance.status..(f.guidance.separationNm and
      string.format(' | %.1f NM / %d DEG',f.guidance.separationNm,f.guidance.crossingDeg or 0) or '')) or 'LOCAL BASELINE')
    local eventPage=math.max(1,e.eventPage or 1)
    esm.eventsTitle:setText(string.format('ACTIVITY HISTORY  |  %d events  |  %d / %d',e.eventTotal or 0,eventPage,math.max(1,math.ceil((e.eventTotal or 0)/4))))
    esm.eventsPrevious:setEnabled(available and eventPage>1)
    esm.eventsNext:setEnabled(available and eventPage*4<(e.eventTotal or 0))
    esm.eventsEmpty:setVisible(shown and page=='ESM' and esm.section=='EVENTS' and not hsd.jetBusy and #(e.events or {})==0)
    for i,row in ipairs(esm.eventRows) do
      local event=e.events and e.events[i]
      row:setVisible(shown and page=='ESM' and esm.section=='EVENTS' and not hsd.jetBusy and not esm.popup and event~=nil)
      row:setEnabled(available and event~=nil)
      row._esmTrackId=event and event[4]
      if event then
        local seconds=event[2]
        row:setText(string.format('%02d:%02d:%02d  %s  %s\n%s%s',math.floor(seconds/3600),math.floor(seconds/60)%60,seconds%60,
          event[4],event[5],event[3]:gsub('_',' '),event[6]>0 and (' Q'..event[6]) or ''))
        row:setTooltipText(event[7]>0 and string.format('95%% ellipse %.2f x %.2f km (full size). Select to inspect the live track.',event[7]*2/1000,event[8]*2/1000) or
          'Receiver observation event; silence does not confirm destruction. Select to inspect the live track.')
      end
    end
    for slot,card in ipairs(esm.jobCards) do
      local job=e.tdoaSlots and e.tdoaSlots[slot] or {}
      card.detail:setText(job.kind and job.kind~='EMPTY' and string.format('%s%s\nQ%d objective | LIVE Q%d | %ds until expiry%s',
        job.status or 'WAITING',job.sharedBy and (' | Shared by '..job.sharedBy) or '',job.goal or 4,job.liveQuality or 0,job.expiresIn or 0,
        job.completed and (' | Met at '..job.completed..'s') or '') or 'AVAILABLE\nSelect a target above. Each request uses one slot per receiver.')
      for kind,button in pairs(card.buttons) do
        button._esmRequestId=job.requestId
        button._esmPartner=job.kind=='PARTNER'
        button:setEnabled(available and (job.kind=='OWN' or (kind=='RELEASE' and job.kind=='PARTNER')) and (kind~='HOLD' or job.completed~=nil))
        if kind=='AUTO' then button:setText('AUTO RELEASE '..(job.autoRelease and 'ON' or 'OFF')); button._esmNextAuto=job.autoRelease and 'OFF' or 'ON' end
      end
    end
    local fix=e.completedFix
    esm.completed:setText(fix and string.format('LAST FIX: %s %s / Q%d at %ds\nEST. COORD %s\n95%% ellipse %.2f x %.2f km (full size)\nSnapshot retained; live quality continues to age.',
      fix.id,fix.label,fix.goal,fix.at,fix.latitude and string.format('%.5f / %.5f',fix.latitude,fix.longitude) or 'See stored grid estimate',
      (fix.majorM or 0)*2/1000,(fix.minorM or 0)*2/1000) or 'Completed fixes appear here.\nHOLD TDOA retains timing slots until release or request expiry.\nTrack-memory HOLD is a separate setting.')
    for _,c in ipairs(esm.controls) do
      local enabled=available
      if c.action=='esm_memory' then enabled=enabled and f~=nil end
      if c.action=='esm_heading' then enabled=enabled and e.sector=='SELECTED' end
      c.item:setEnabled(enabled)
      local selected=c.field and e[c.field]==c.value or false
      if c.action=='esm_memory' then selected=f~=nil and (c.value=='HOLD' and f.held or c.value=='AUTO' and not f.held) end
      style(c.item,c.role,selected)
    end
    for _,drop in ipairs(esm.drops or {}) do
      local text=drop.label
      if drop.action=='esm_focus' then text=f and (f.id..' | '..f.label..' | Q'..f.quality) or 'Select track'
      elseif drop.action=='esm_plan' then text=({ALL='ALL',EWR='EWR',SAM='SAM',SHORAD='SHORAD',SEA='SEA',OTHER='OTHER',CUSTOM='CUSTOM WATCHLIST'})[e.plan] or 'ALL THREATS'
      elseif drop.action=='esm_sector' then text=({ALL='ALL ROUND',FORWARD='FORWARD',SELECTED='SELECTED SECTOR'})[e.sector] or 'ALL ROUND'
      elseif drop.action=='esm_share' then text=e.sharing=='OFF' and 'OFF' or 'FLIGHT (SHARE & RECEIVE)'
      elseif drop.action=='esm_focus1' or drop.action=='esm_focus2' then text=e['focusLabel'..drop.action:sub(-1)] or 'Select emitter'
      elseif drop.action=='esm_tdoa1' or drop.action=='esm_tdoa2' then
        local job=e.tdoaSlots and e.tdoaSlots[tonumber(drop.action:sub(-1))]
        text=job and (job.label..(job.kind=='PARTNER' and (' | Shared by '..tostring(job.sharedBy or 'Unavailable')) or '')) or 'Empty'
        drop.item:setTooltipText(job and ((job.sharedBy and 'Shared by '..job.sharedBy..' | ' or '')..job.status) or 'Select an emitter. Partners auto-accept if a TDOA slot is free.')
      end
      drop.item:setText(text..'  v'); drop.item:setEnabled(available)
    end
    esm.guide:setText('GUIDE '..(hsd.esmGuide and 'ON' or 'OFF'))
    esm.guide:setEnabled(available); style(esm.guide,'button',hsd.esmGuide==true)
    for name,item in pairs(esm.sections) do style(item,'tab',name==esm.section) end
    for _,entry in ipairs(groups) do
      if entry.page=='ESM' and entry.esmSection=='SETUP' and not entry.esmFocus and entry.bounds[2]>=278 then
        entry.esmOriginalY=entry.esmOriginalY or entry.bounds[2]
        if entry.esmOriginalY>=354 then
          local y=entry.esmOriginalY-(e.task=='FOCUS' and 0 or 76)
          entry.bounds[2]=y
          local b=entry.bounds
          entry.item:setBounds(math.floor(b[1]*currentScale+.5),math.floor(y*currentScale+.5),math.floor(b[3]*currentScale+.5),math.floor(b[4]*currentScale+.5))
        end
      end
      if entry.esmEllipse then entry.item:setVisible(false) end
      if entry.esmFocus then entry.item:setVisible(shown and page=='ESM' and esm.section=='SETUP' and e.task=='FOCUS' and not hsd.jetBusy) end
      if entry.esmPopup then entry.item:setVisible(shown and page=='ESM' and esm.popup~=nil and not hsd.jetBusy) end
    end
    if esm.ellipse then
      esm.ellipse:hide()
      if shown and page=='ESM' and esm.section=='STATUS' and not hsd.jetBusy and not esm.popup and f and f.majorM then
        local scene={x=400,y=275,width=230,height=180,lines={},labels={}}
        local function line(x1,y1,x2,y2,role) scene.lines[#scene.lines+1]={x1=x1,y1=y1,x2=x2,y2=y2,role=role} end
        line(12,90,218,90,'grid'); line(115,5,115,90,'grid'); line(115,90,115,175,'grid')
        local theta=math.rad(f.headingDeg or 0)
        local minor=88*math.max(.02,math.min(1,(f.minorM or f.majorM)/math.max(1,f.majorM)))
        local function point(angle)
          return 115+88*math.cos(angle)*math.sin(theta)+minor*math.sin(angle)*math.cos(theta),
            90-88*math.cos(angle)*math.cos(theta)+minor*math.sin(angle)*math.sin(theta)
        end
        for i=0,35 do local x1,y1=point(i*math.pi/18); local x2,y2=point((i+1)*math.pi/18); line(x1,y1,x2,y2,'uncertainty') end
        line(111,90,119,90,'uncertainty'); line(115,86,115,94,'uncertainty')
        esm.ellipse:draw(scene,currentScale,theme)
      end
    end
    if esm.popup then
      local popup=esm.popup
      local choices={}
      if popup.options then choices=popup.options
      else
        if not popup.watch then choices[#choices+1]={'NONE / RELEASE SLOT','NONE'} end
        local seen={}
        for _,option in ipairs(e.options or {}) do
          local id=popup.watch and option.family or option.id
          if not seen[id] then
            seen[id]=true
            choices[#choices+1]={((popup.watch and popup.draft[id]) and '[X] ' or popup.watch and '[ ] ' or '')..option.id..' | '..option.label..' | Q'..option.quality,id}
          end
        end
      end
      popup.choices=choices
      esm.popupTitle:setText(popup.watch and 'CUSTOM WATCHLIST (max 8 types)' or popup.title)
      for i,item in ipairs(esm.popupItems) do
        local choice=choices[i]
        item:setVisible(shown and choice~=nil)
        item:setText(choice and choice[1] or '')
        item:setEnabled(ready and supported and not paused)
      end
      esm.popupPage:setText('PAGE '..tostring(e.choicesPage or 1)..' / '..math.max(1,math.ceil((e.choicesTotal or 0)/4)))
      for _,item in ipairs({esm.popupPrev,esm.popupNext,esm.popupPage}) do item:setVisible(shown and popup.options==nil) end
      esm.popupApply:setVisible(shown and popup.watch==true)
      esm.popupSelect:setVisible(shown and popup.watch==true); esm.popupClear:setVisible(shown and popup.watch==true)
    end
  end

  local function render()
    if not uiReady then return end
    local transferring=hsd.jetBusy==true
    if hsd.transferShown~=transferring then
      hsd.transferShown=transferring
      setPage(page)
    end
    if socket.gettime()>resetArmedUntil then resetArmedUntil=0 end
    for name,pending in pairs(hsd.pending) do
      local found=false
      for _,target in ipairs(targets) do
        if target.name==name then
          found=true
          if (target.selected==true)~=pending.before then hsd.pending[name]=nil end
          break
        end
      end
      if not ready or not found or socket.gettime()-pending.time>5 then hsd.pending[name]=nil end
    end
    local selectedCount=0
    for _,target in ipairs(targets) do if target.selected then selectedCount=selectedCount+1 end end
    for _, entry in ipairs(controls) do
      local enabled=ready and not paused
      if entry.action=='xmit' and entry.value=='ON' and state.targetingMode~='MANUAL' then enabled=false end
      if entry.action=='xmit' and entry.value=='ON' and (tonumber(state.lockoutSeconds) or 0)>0 then enabled=false end
      if entry.action=='xmit' and entry.value=='ON' and not jamming.canTransmit() then enabled=false end
      if byWidget[entry.item].jammingNew and (state.jammingVersion~=1 or state.jammingTransportVersion~=1) then enabled=false end
      if entry.action=='loadout' and state.loadoutAuto then enabled=false end
      if entry.action=='clear_targets' then enabled=enabled and state.targetingMode=='MANUAL' and selectedCount>0 end
      entry.item:setEnabled(enabled)
      local current = state[entry.field]
      if type(current) == 'boolean' then current = current and 'ON' or 'OFF' end
      entry.item:setText(entry.action=='reset_defaults' and resetArmedUntil>0 and 'CONFIRM RESET' or entry.label)
      local active=current==entry.value and not (entry.action=='xmit' and entry.value=='OFF')
      style(entry.item,entry.role,active)
    end
    if not state.transmitterFilters then hsd.filter='ALL' end
    hsd.filtered={}
    for _,target in ipairs(targets) do
      local category=target.category or 'OTHER'
      if (not tonumber(target.rangeNm) or tonumber(target.rangeNm)<=hsd.emitterRange) and (hsd.filter=='ALL' or category==hsd.filter) then
        hsd.filtered[#hsd.filtered+1]=target
      end
    end
    local visibleTargets=hsd.filtered
    hsd.filterButton:setText('FILTER: '..hsd.filter)
    hsd.filterButton:setEnabled(ready and not paused and state.transmitterFilters==true)
    hsd.rangeButton:setText('RANGE: '..hsd.emitterRange..' NM')
    hsd.rangeButton:setEnabled(ready and not paused)
    if hsd.rangeButton.setTooltipText then hsd.rangeButton:setTooltipText(state.transmitterRange and 'Cycle 100 / 80 / 60 / 40 / 20 NM. Existing emitter eligibility checks still apply.' or 'Update server for the 100 NM export ceiling. This filter cannot extend the old server data.') end
    targetPage = math.max(1, math.min(targetPage, math.max(1, math.ceil(#visibleTargets / 8))))
    local positions={}
    local positionOwn
    local locationData=hsd.locations or {}
    if locationData.available and locationData.page==targetPage and (locationData.filter or 'ALL')==hsd.filter and (locationData.rangeNm or 100)==hsd.emitterRange then
      positionOwn=locationData.ownship
      for _,point in ipairs(locationData.contacts or {}) do positions[point.name]=point end
    elseif not state.transmitterLocations and mapData.available and mapData.trackVersion~=1 then
      positionOwn=mapData.ownship
      for _,point in ipairs(mapData.contacts or {}) do positions[point.name]=point end
    end
    hsd.f10Button:setText('SHOW ON F10: '..(state.f10Markers and 'ON' or 'OFF'))
    hsd.f10Button:setEnabled(ready and not paused and state.f10Available==true)
    style(hsd.f10Button,'button',state.f10Markers==true)
    if hsd.f10Button.setTooltipText then hsd.f10Button:setTooltipText(state.f10Available and 'Show current transmitters on F10. No sticky markers or RWR messages.' or 'Update server mission adapter for F10 visibility.') end
    for i, button in ipairs(targetButtons) do
      local target = visibleTargets[(targetPage-1)*8+i]
      local code=target and type(target.harmCodes)=='string' and target.harmCodes:match('^%d[%d/]*$') and target.harmCodes or '---'
      local designation=target and tostring(target.displayName or target.name)
      local picked=target and (hsd.jetMode and hsd.jetSelection[target.name] or not hsd.jetMode and target.selected)
      local track=target and target.track
      local located=track and track.northM and track.latitude and track.longitude
      local text=target and ((picked and (hsd.jetMode and 'TO JET  |  ' or 'SELECTED  |  ') or '')..tactical.shortName(designation,32)..' ['..code..']'
        ..(target.rangeNm and string.format('  |  %.1f nm',target.rangeNm) or '')
        ..'  |  BRG '..tactical.bearingText(tactical.bearing(positionOwn,positions[target.name]))) or ''
      if target then
        text=(picked and (hsd.jetMode and 'TO JET | ' or 'SELECTED | ') or '')..
          (track and (track.id..' Q'..track.quality..' | ') or 'UNASSOCIATED | ')..tactical.shortName(designation,24)..' ['..code..']'..
          (located and string.format(' | EST %.1f NM',track.rangeNm or 0) or '')
        text=text..' | BRG '..tactical.bearingText(track and track.bearing and track.bearing.deg)
        text=text..'\n'..(located and string.format('EST %.5f / %.5f | AGE %ds',track.latitude,track.longitude,track.age or 0) or 'BEARING ONLY - LOCATION UNRESOLVED')
        if located and track.ellipse then text=text..string.format(' | 95%% %.1f x %.1f km',track.ellipse.majorM*2/1000,track.ellipse.minorM*2/1000) end
      end
      button._growlerEmitterTarget=target and target.name or nil
      button:setText(text)
      if button.setTooltipText then button:setTooltipText(target and (designation..' ['..code..']\n'..
        (target.parentGroup and ('Group: '..target.parentGroup..'\nRadar: '..target.name..'\n') or '')..
        (code=='---' and 'HARM ID unavailable for this emitter; update the server if all IDs are missing.' or
          (state.targetScope=='RADAR' and 'HARM / ALIC ID of this radar. One offensive channel per radar.' or
            'Legacy group target. Update the server mission for individual radar picks.'))) or '') end
      button:setEnabled((ready and not paused and not hsd.jetBusy and (hsd.jetMode or state.targetingMode == 'MANUAL') and target ~= nil and not hsd.pending[target.name]
        and (not hsd.jetMode or state.waypointEstimateVersion~=1 or (located and (track.age or 999)<=15 and track.quality>=2)))==true)
      button:setVisible(shown and page=='EMITTERS' and target~=nil)
      style(button,'button',picked==true)
    end
    emptyLabel:setText(#targets>0 and ('No '..hsd.filter..' emitters match this range/filter.') or 'No emitters available. Existing eligibility checks apply; discovery continues with TX off.')
    emptyLabel:setVisible(shown and page=='EMITTERS' and #visibleTargets==0)
    previousButton:setEnabled(targetPage>1)
    nextButton:setEnabled(targetPage*8<#visibleTargets)
    local jetCount=0
    for _ in pairs(hsd.jetSelection) do jetCount=jetCount+1 end
    selectionLabel:setText(string.format('%d shown / %d eligible  |  %d %s  |  %d / %d',
      #visibleTargets,#targets,hsd.jetMode and jetCount or selectedCount,hsd.jetMode and 'to jet' or 'jam picks',targetPage,math.max(1,math.ceil(#visibleTargets/8))))
    selectionHint:setText(hsd.jetMode and ('Select one emitter for WPT '..hsd.jetStart..' (overwrites). WPT 59 reserved for bullseye.') or
      ((tonumber(state.targetListOmitted) or 0)>0 and (tostring(state.targetListOmitted)..' radars omitted by the local payload limit.') or
        state.targetingMode=='MANUAL' and 'Filters change visibility only. Jamming picks remain selected.' or 'Waiting for manual targeting confirmation. SEND TO JET uses separate selections.'))
    hsd.jetButton:setText(hsd.jetBusy and 'SENDING TO JET...' or hsd.jetMode and ('SEND '..jetCount..' TO JET') or 'SEND TO JET')
    hsd.jetButton:setEnabled(ready and not paused and not hsd.jetBusy and hsd.jetAvailable~=false and (not hsd.jetMode or jetCount>0) and state.waypointExport==true)
    hsd.jetSlot:setText('WPT '..hsd.jetStart)
    hsd.jetSlot:setEnabled(ready and not paused and hsd.jetMode==true and not hsd.jetBusy and jetCount==0)
    hsd.jetCancel:setEnabled(hsd.jetMode==true or hsd.jetBusy==true)
    if hsd.jetMode then
      hsd.clearButton:setText('Clear jet selection')
      hsd.clearButton:setEnabled(ready and not paused and not hsd.jetBusy and jetCount>0)
    end
    statusLabel:setText(paused and ready and 'PAUSED' or (ready and 'READY' or (linkUp and 'NO GROWLER SLOT' or
      (#ew.linkStatus>16 and 'EW UNAVAILABLE' or ew.linkStatus))))
    statusLabel:setTooltipText(not ready and (state.message or hsd.lastMessage or '') or '')
    style(statusLabel,ready and not paused and 'badgegood' or 'badgewarning',false)
    local fixNotice=ready and (state.esm or {}).alerts~='OFF' and socket.gettime()<(esm.noticeUntil or 0) and esm.notice
    contextLabel:setText(fixNotice or (hsd.notice and hsd.notice~='' and socket.gettime()<(hsd.noticeUntil or 0)) and (fixNotice or hsd.notice) or (ready and (tostring(state.player or 'Pilot')..'  /  '..tostring(state.unit or 'Growler'))
      or (linkUp and state.message) or 'Connect / occupy your Growler slot.'))
    if contextLabel.setTooltipText then contextLabel:setTooltipText(fixNotice and esm.noticeDetail or (not ready and linkUp and state.message) or hsd.notice or tostring(state.player or '')..' / '..tostring(state.unit or '')) end
    local cooling=tonumber(state.lockoutSeconds) or 0
    transmissionLabel:setText(not ready and 'TX --' or (cooling>0 and 'COOLDOWN'
      or (state.xmit and 'TX ON / STOP' or 'TX OFF / START')))
    style(transmissionLabel,cooling>0 and 'warning' or (state.xmit and ready and 'good' or 'status'),false)
    transmissionLabel:setEnabled(ready and not paused and (state.xmit or (cooling<=0 and state.targetingMode=='MANUAL' and jamming.canTransmit())))
    heatLabel:setText(ready and string.format('HEAT  %.0f%%',tonumber(state.heat) or 0) or 'HEAT  --')
    style(heatLabel,ready and (tonumber(state.heat) or 0)>=80 and 'warning' or 'status',false)
    loadoutLabel:setText(state.loadoutMessage or 'Automatic detection unavailable. Select installed pods manually.')
    allocationLabel:setText(ready and string.format('PODS %s ATTACK / %s PROTECT',tostring(state.offPods or 0),tostring(state.defPods or 0))
      or 'PODS  --')
    local bearings={}
    if mapData.available then
      for _,contact in ipairs(mapData.contacts or {}) do bearings[contact.name]=tactical.bearing(mapData.ownship,contact) end
    end
    for name,point in pairs(positions) do bearings[name]=tactical.bearing(positionOwn,point) end
    local reports={}
    for _,report in ipairs(state.jammedSams or {}) do
      local parsed=tactical.report(report)
      if parsed then reports[#reports+1]=parsed end
      if #reports==3 then break end
    end
    if not (ready and state.xmit) then reports={} end
    local used={}
    for _,report in ipairs(reports) do used[report.name]=true end
    if ready and state.targetingMode=='MANUAL' then
      for _,target in ipairs(targets) do
        if #reports>=3 then break end
        if target.selected and not used[target.name] then
          reports[#reports+1]={name=target.name,state='unknown',label=state.xmit and 'NO JAM REPORT' or 'STANDBY',rangeNm=target.rangeNm,bearingDeg=bearings[target.name]}
          used[target.name]=true
        end
      end
    end
    local designations={}
    for name,label in pairs(type(state.targetLabels)=='table' and state.targetLabels or {}) do designations[name]=label end
    for _,contact in ipairs(mapData.contacts or {}) do if contact.displayName then designations[contact.name]=contact.displayName end end
    for _,target in ipairs(targets) do if target.displayName then designations[target.name]=target.displayName end end
    hsd.cardNumbers={}
    for i,card in ipairs(hsd.jamCards) do
      local report=reports[i]
      if report then hsd.cardNumbers[report.name]=i end
      local designation=report and tostring(designations[report.name] or report.name)
      local role='card_'..(report and report.state or 'unknown')
      card.title:setText(tostring(i)..' | '..(designation and tactical.shortName(designation,25) or 'NO TARGET'))
      card.status:setText(report and (report.label..' | '..tactical.bearingText(report.bearingDeg)..(report.rangeNm and string.format(' | %.0f NM',report.rangeNm) or '')) or (ready and (state.xmit and 'NO JAM REPORT' or 'STANDBY') or 'OFFLINE'))
      style(card.title,role,false); style(card.status,role,false)
      for _,item in ipairs({card.title,card.status}) do
        if item.setTooltipText then item:setTooltipText(report and (designation..' | BRG '..tactical.bearingText(report.bearingDeg)..' | '..report.label) or 'No active target report') end
      end
    end
    renderMap()
    renderESM()
    jamming.render()
    if hsd.transferStatus then
      hsd.transferStatus:setText(hsd.jetCancelPending and 'Stopping transfer; wait for confirmation...' or hsd.jetMessage or 'Preparing waypoint transfer...')
      hsd.transferCancel:setEnabled(not hsd.jetCancelPending)
      for _,entry in ipairs(groups) do
        if entry.transfer then entry.item:setVisible(shown and transferring)
        elseif transferring then entry.item:setVisible(false) end
      end
    end
  end

  local function create()
    local jamming=esm.jamming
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
    widget('Static','GROWLER / EW',20,2,166,26,nil,'compactTitle')
    statusLabel=widget('Static','LINK OFFLINE',416,6,118,22,nil,'warning')
    contextLabel=widget('Static','Waiting for your Growler slot',198,6,210,22,nil,'muted')
    transmissionLabel=widget('Button','TX --',20,32,208,24,nil,'status')
    transmissionLabel:addChangeCallback(function() command('xmit',state.xmit and 'OFF' or 'ON') end)
    heatLabel=widget('Static','HEAT --',236,32,147,24,nil,'status')
    allocationLabel=widget('Static','PODS --',389,32,251,24,nil,'status')
    for i=1,3 do
      hsd.jamCards[i]={title=widget('Static',tostring(i)..' | NO TARGET',20+(i-1)*210,60,200,15,nil,'card_unknown'),
                       status=widget('Static','OFFLINE',20+(i-1)*210,75,200,15,nil,'card_unknown')}
    end
    messageLabel=widget('Static','Waiting for the Growler relay.',20,674,620,18,nil,'muted')
    byWidget[messageLabel].hideOnHsd=true
    local resetSize=widget('Button','1:1',542,5,44,24,nil,'mini')
    if resetSize.setTooltipText then resetSize:setTooltipText('Reset size') end
    resetSize:addChangeCallback(function() resize(1) end)
    local close=widget('Button','HIDE',594,5,46,24,nil,'mini')
    if close.setTooltipText then close:setTooltipText('Hide / Ctrl+Shift+J') end
    close:addChangeCallback(function() setShown(false) end)
    for i,name in ipairs({'OPERATE','EMITTERS','MAP','ESM','CONFIGURE','DISPLAY'}) do
      local selectedPage=name
      local tab=widget('Button',name=='MAP' and 'HSD' or name,20+(i-1)*105,94,95,28,nil,'tab')
      tab:addChangeCallback(function() setPage(selectedPage) end)
      tabs[name]=tab
    end

    -- ESM widgets use the shared native skins. Section changes are local;
    -- collection settings and track actions wait for authoritative STATUS.
    esm.controls={}; esm.sections={}
    local function esmWidget(kind,text,x,y,w,h,section,role)
      local item=widget(kind,text,x,y+72,w,h,'ESM',role)
      byWidget[item].esmSection=section
      return item
    end
    local function esmButton(label,x,y,w,h,section,action,value,field,role)
      role=role or 'button'
      local item=esmWidget('Button',label,x,y,w,h,section,role)
      item._growlerAction=action; item._growlerValue=value
      item:addChangeCallback(function()
        local current=state.esm or {}
        local argument=value
        if action=='esm_accept' or action=='esm_decline' then argument=current.incoming and current.incoming.id or '' end
        command(action,argument)
      end)
      esm.controls[#esm.controls+1]={item=item,action=action,value=value,field=field,role=role}
      return item
    end
    local function esmRow(section,y,label,action,field,values)
      esmWidget('Static',label,20,y,620,20,section,'section')
      local width=math.floor((620-(#values-1)*8)/#values)
      for i,option in ipairs(values) do
        esmButton(option[1],20+(i-1)*(width+8),y+25,width,36,section,action,option[2],field,option.role)
      end
    end
    esm.drops={}
    local function dropdown(label,y,section,action,options,focusOnly)
      local title=esmWidget('Static',label,20,y,140,32,section,'muted')
      local item=esmWidget('Button','Select  v',164,y,476,32,section,'button')
      byWidget[title].esmFocus=focusOnly; byWidget[item].esmFocus=focusOnly
      item._growlerDropdownAction=action
      esm.drops[#esm.drops+1]={item=item,action=action,label=label}
      item:addChangeCallback(function()
        if not ready or paused or hsd.jetBusy or state.esmSettingsVersion~=4 or esm.popup then return end
        esm.popup={title=label,action=action,options=options}
        renderESM()
      end)
      return item
    end
    esmWidget('Static','ESM CONTROL',20,132,400,24,nil,'compactTitle')
    esmWidget('Static','AN/ALQ-218',464,134,176,22,nil,'muted')
    for i,name in ipairs({'SETUP','STATUS','TDOA','EVENTS','OPTIONS'}) do
      local section=name
      local item=esmWidget('Button',name,20+(i-1)*126,164,116,28,nil,'tab')
      item:addChangeCallback(function()
        esm.section=section; esm.popup=nil
        local eventPage=(state.esm or {}).eventPage or 0
        if section=='EVENTS' then command('esm_events','1') elseif eventPage>0 then command('esm_events','0') end
        setPage('ESM')
      end)
      esm.sections[name]=item
    end
    esmRow('SETUP',206,'COLLECTION MODE','esm_task','task',{{'WIDE 10 / 0.75x','WIDE'},{'BALANCED 5 / 1x','BALANCED'},{'FOCUS 2 / 2x','FOCUS'}})
    dropdown('FOCUS TRACK 1',276,'SETUP','esm_focus1',nil,true)
    dropdown('FOCUS TRACK 2',314,'SETUP','esm_focus2',nil,true)
    esmRow('SETUP',354,'ANALYSIS OBJECTIVE','esm_goal','goal',{{'Q3 LOCATION','Q3'},{'Q4 PRECISION','Q4'}})
    dropdown('Threats',422,'SETUP','esm_plan',{{'ALL','ALL'},{'EWR','EWR'},{'SAM','SAM'},{'SHORAD','SHORAD'},{'SEA','SEA'},{'OTHER','OTHER'},{'CUSTOM WATCHLIST','CUSTOM'}})
    dropdown('Sector',460,'SETUP','esm_sector',{{'ALL ROUND','ALL'},{'FORWARD','FORWARD'},{'SELECTED SECTOR','SELECTED'}})
    dropdown('Sharing',498,'SETUP','esm_share',{{'OFF','OFF'},{'FLIGHT (SHARE & RECEIVE)','FLIGHT'}})
    dropdown('TDOA SLOT 1',536,'SETUP','esm_tdoa1')
    dropdown('TDOA SLOT 2',574,'SETUP','esm_tdoa2')
    esm.focusLabel=dropdown('FOCUSED TRACK',206,'STATUS','esm_focus')
    esm.details=esmWidget('Static','No track selected',20,250,370,190,'STATUS','body')
    esm.coop=esmWidget('Static','LOCAL BASELINE',20,448,620,20,'STATUS','muted')
    esmRow('STATUS',470,'TRACK MEMORY','esm_memory',nil,{{'AUTO','AUTO'},{'HOLD SELECTED','HOLD'},{'DROP TRACK','DROP',role='danger'}})
    esm.guide=esmWidget('Button','GUIDE OFF',20,548,200,32,'STATUS','button')
    esm.guide:addChangeCallback(function() hsd.esmGuide=not hsd.esmGuide; renderMap(); renderESM() end)
    esmButton('-30 DEG',230,548,200,32,'STATUS','esm_heading','LEFT')
    esmButton('+30 DEG',440,548,200,32,'STATUS','esm_heading','RIGHT')
    esmButton('ALIGN SECTOR TO TRACK',20,590,306,32,'STATUS','esm_heading','TRACK')
    esmButton('RESTORE ESM DEFAULTS',334,590,306,32,'STATUS','esm_reset','',nil,'danger')
    esm.jobCards={}
    esm.coopHeader=esmWidget('Static','',20,198,620,40,'TDOA','muted')
    for slot=1,2 do
      local y=240+(slot-1)*158
      dropdown('TDOA SLOT '..slot,y,'TDOA','esm_tdoa'..slot)
      local card={detail=esmWidget('Static','AVAILABLE',20,y+40,620,60,'TDOA','body'),buttons={}}
      for i,kind in ipairs({'HOLD','RELEASE','AUTO'}) do
        local action=kind
        local button=esmWidget('Button',kind=='HOLD' and 'HOLD TDOA' or kind=='RELEASE' and 'RELEASE' or 'AUTO RELEASE OFF',
          20+(i-1)*210,y+108,200,32,'TDOA','button')
        button._growlerTdoaSlot=slot; button._growlerTdoaAction=kind
        button:addChangeCallback(function()
          if action=='RELEASE' and button._esmPartner then command('esm_tdoa'..slot,'NONE')
          elseif button._esmRequestId then command(action=='AUTO' and 'esm_tdoa_auto' or 'esm_tdoa_finish',
            button._esmRequestId..':'..(action=='AUTO' and button._esmNextAuto or action)) end
        end)
        card.buttons[kind]=button
      end
      esm.jobCards[slot]=card
    end
    esm.completed=esmWidget('Static','',20,548,620,78,'TDOA','muted')
    esm.eventsTitle=esmWidget('Static','ACTIVITY HISTORY',20,206,620,24,'EVENTS','section')
    esm.eventsEmpty=esmWidget('Static','No events in this receiver session.',20,248,620,50,'EVENTS','muted')
    esm.eventRows={}
    for i=1,4 do
      local row=esmWidget('Button','',20,242+(i-1)*78,620,66,'EVENTS','button')
      row._growlerEventRow=i
      row:addChangeCallback(function()
        if row._esmTrackId and command('esm_focus',row._esmTrackId) then
          command('esm_events','0'); esm.section='STATUS'; setPage('ESM')
        end
      end)
      esm.eventRows[i]=row
    end
    esm.eventsPrevious=esmWidget('Button','NEWER',20,566,306,32,'EVENTS','button')
    esm.eventsNext=esmWidget('Button','OLDER',334,566,306,32,'EVENTS','button')
    esm.eventsPrevious:addChangeCallback(function() command('esm_events',tostring(math.max(1,((state.esm or {}).eventPage or 1)-1))) end)
    esm.eventsNext:addChangeCallback(function() command('esm_events',tostring(math.min(8,((state.esm or {}).eventPage or 1)+1))) end)
    esmRow('OPTIONS',206,'FIX READY ALERTS','esm_alerts','alerts',{{'OFF','OFF'},{'FOCUSED & TDOA','FOCUSED'},{'ALL TRACKS','ALL'}})
    esmRow('OPTIONS',290,'FIX READY SOUND','esm_sound','sound',{{'OFF','OFF'},{'CHIME','ON'}})
    esmRow('OPTIONS',374,'NEW TDOA REQUESTS: AUTO RELEASE','esm_auto_release','autoRelease',{{'OFF (ASK ME)','OFF'},{'ON AT OBJECTIVE','ON'}})
    esmWidget('Static','Alerts require six seconds of stable Q3 / Q4 quality.\nChimes play on your default audio output.\nExisting requests keep their captured objective and release setting.\n\nSilence means no usable observation; it never confirms destruction.\nThe manoeuvre guide considers measured geometry, not safe routing.',20,462,620,148,'OPTIONS','muted')
    esm.status=esmWidget('Static','',20,632,620,18,nil,'muted')
    esm.limiting=esmWidget('Static','',20,652,620,18,nil,'muted')
    -- Bounded native-widget dropdown surface. It consumes underlying mouse
    -- clicks and participates in the same scaling/transfer lifecycle.
    local function popupWidget(kind,label,x,y,w,h,role)
      local item=esmWidget(kind,label,x,y,w,h,nil,role)
      byWidget[item].esmPopup=true; item._esmLayer=true; item:setVisible(false)
      return item
    end
    esm.ellipse=assert(loadfile(base..'Growler_MapRenderer.lua'))().new(function()
      local item=esmWidget('Static','',400,275,1,1,'STATUS','muted')
      item._mapLayer=true; byWidget[item].esmEllipse=true; byWidget[item].skin=nil
      item:setVisible(false)
      return item
    end,base,42,0)
    esm.popupSurface=popupWidget('Button','',20,198,620,472,'button')
    esm.popupTitle=popupWidget('Static','',28,206,604,30,'section')
    esm.popupItems={}
    for i=1,9 do
      local index=i
      local item=popupWidget('Button','',28,244+(i-1)*36,604,32,'button')
      item:addChangeCallback(function()
        local popup=esm.popup
        local choice=popup and popup.choices[index]
        if not choice or not ready or paused then return end
        if popup.watch then
          if popup.draft[choice[2]] then popup.draft[choice[2]]=nil
          else
            local count=0; for _ in pairs(popup.draft) do count=count+1 end
            if count<8 then popup.draft[choice[2]]=true end
          end
        elseif choice[2]=='CUSTOM' and popup.action=='esm_plan' then
          local draft={}; for _,id in ipairs((state.esm or {}).watchIds or {}) do draft[id]=true end
          esm.popup={watch=true,title='CUSTOM WATCHLIST',action='esm_watch_set',draft=draft}
        else command(popup.action,choice[2]); esm.popup=nil end
        renderESM()
      end)
      esm.popupItems[i]=item
    end
    esm.popupPrev=popupWidget('Button','PREVIOUS',28,574,140,32,'button')
    esm.popupNext=popupWidget('Button','NEXT',492,574,140,32,'button')
    esm.popupPage=popupWidget('Static','',176,574,308,32,'muted')
    esm.popupPrev:addChangeCallback(function() command('esm_page',tostring(math.max(1,((state.esm or {}).choicesPage or 1)-1))) end)
    esm.popupNext:addChangeCallback(function() command('esm_page',tostring(math.min(math.max(1,math.ceil(((state.esm or {}).choicesTotal or 0)/4)),((state.esm or {}).choicesPage or 1)+1))) end)
    esm.popupApply=popupWidget('Button','APPLY',336,620,144,32,'primary')
    esm.popupApply:addChangeCallback(function()
      if not esm.popup or not esm.popup.watch then return end
      local ids={}; for id in pairs(esm.popup.draft) do ids[#ids+1]=id end; table.sort(ids)
      command('esm_watch_set',table.concat(ids,',')); esm.popup=nil; renderESM()
    end)
    esm.popupSelect=popupWidget('Button','SELECT PAGE',28,620,144,32,'button')
    esm.popupClear=popupWidget('Button','CLEAR ALL',182,620,144,32,'button')
    esm.popupSelect:addChangeCallback(function()
      if not esm.popup or not esm.popup.watch then return end
      local count=0; for _ in pairs(esm.popup.draft) do count=count+1 end
      for _,choice in ipairs(esm.popup.choices) do
        if not esm.popup.draft[choice[2]] and count<8 then esm.popup.draft[choice[2]]=true; count=count+1 end
      end
      renderESM()
    end)
    esm.popupClear:addChangeCallback(function() if esm.popup and esm.popup.watch then esm.popup.draft={}; renderESM() end end)
    local cancel=popupWidget('Button','CANCEL',488,620,144,32,'button')
    cancel:addChangeCallback(function() esm.popup=nil; renderESM() end)

    local legacyStart=jamming.legacyStart()
    row('OPERATE',206,'TRANSMISSION','xmit','xmit',{
      {'TRANSMIT','ON',role='primary'},{'STOP TRANSMISSION','OFF',role='danger'}})
    widget('Static','Heat and cooldown follow the live jammer state.',20,278,620,22,'OPERATE','muted')
    row('OPERATE',310,'EMISSION POWER','power','power',{{'LOW','LOW'},{'NORMAL','NORM'},{'HIGH','HIGH'}})
    row('OPERATE',384,'POD STRATEGY','preset','preset',{
      {'ATTACK','OFFENSIVE'},{'BALANCED','BALANCED'},{'PROTECT','DEFENSIVE'}})
    widget('Static','ATTACK uses offensive pods. PROTECT uses defensive pods.',20,456,620,24,'OPERATE','muted')

    row('OPERATE',502,'JAMMING BAND','band','band',{{'BOTH','BOTH'},{'S-BAND','S-BAND'},{'X-BAND','X-BAND'}})
    jamming.legacyEnd(legacyStart)

    jamming.controls={}; jamming.selectors={}
    local function jamWidget(kind,text,x,y,w,h,group,role)
      local item=widget(kind,text,x,y,w,h,group or 'OPERATE',role)
      byWidget[item].jammingNew=true
      return item
    end
    local function podSelectors(group,labelY,buttonY)
      jamWidget('Static','SELECT POD',20,labelY,620,18,group,'section')
      for i=1,3 do
        local index=i
        local item=jamWidget('Button','NO POD',20+(i-1)*210,buttonY,200,38,group,'button')
        item:addChangeCallback(function() jamming.select(index) end)
        jamming.selectors[#jamming.selectors+1]={item=item,index=index}
      end
    end
    jamming.createCards()
    for i,option in ipairs({{'PICK MANUALLY','MANUAL'}}) do
      local value=option[2]
      local button=widget('Button',option[1],20,206,380,32,'EMITTERS')
      button._growlerAction='targeting'; button._growlerValue=value
      button:addChangeCallback(function() command('targeting',value) end)
      controls[#controls+1]={item=button,label=option[1],field='targetingMode',value=value,action='targeting',role='button'}
    end
    hsd.f10Button=widget('Button','SHOW ON F10: OFF',408,206,232,32,'EMITTERS')
    hsd.f10Button:addChangeCallback(function()
      if state.f10Available then command('f10_markers',state.f10Markers and 'OFF' or 'ON') end
    end)
    hsd.filterButton=widget('Button','FILTER: ALL',20,246,306,28,'EMITTERS')
    hsd.filterButton:addChangeCallback(function()
      if not ready or paused or not state.transmitterFilters then return end
      local types={'ALL','EWR','SAM','SHORAD','SEA','OTHER'}
      for i,name in ipairs(types) do if name==hsd.filter then hsd.filter=types[i%#types+1]; break end end
      targetPage=1; render()
    end)
    hsd.rangeButton=widget('Button','RANGE: 100 NM',334,246,306,28,'EMITTERS')
    hsd.rangeButton:addChangeCallback(function()
      if not ready or paused then return end
      hsd.emitterRange=hsd.emitterRange==20 and 100 or hsd.emitterRange-20
      targetPage=1; render()
    end)
    selectionLabel=widget('Static','0 emitters  |  0 selected  |  Page 1 / 1',20,278,620,20,'EMITTERS','body')
    selectionHint=widget('Static','Choose PICK MANUALLY to select specific emitters.',20,300,620,18,'EMITTERS','muted')
    emptyLabel=widget('Static','No emitters available. Live contacts will appear here.',20,368,620,70,'EMITTERS','muted')
    byWidget[emptyLabel].empty=true
    for i=1,8 do
      local index=i
      local button=widget('Button','',20,324+(i-1)*42,620,40,'EMITTERS')
      button:setEnabled(false)
      byWidget[button].targetIndex=i
      button:addChangeCallback(function()
        local target=(hsd.filtered or targets)[(targetPage-1)*8+index]
        if target and ready and not paused and not hsd.jetBusy then
          if hsd.jetMode then
            if hsd.jetSelection[target.name] then hsd.jetSelection[target.name]=nil
            else
              hsd.jetSelection={[target.name]=true}
            end
          else pickTarget(target.name) end
          render()
        end
      end)
      targetButtons[i]=button
    end
    previousButton=widget('Button','Previous',20,664,144,34,'EMITTERS')
    nextButton=widget('Button','Next',496,664,144,34,'EMITTERS')
    previousButton:addChangeCallback(function() targetPage=targetPage-1; render() end)
    nextButton:addChangeCallback(function() targetPage=targetPage+1; render() end)
    local clear=widget('Button','Clear selection',172,664,316,34,'EMITTERS')
    clear._growlerAction='clear_targets'; clear._growlerValue=''
    if clear.setTooltipText then clear:setTooltipText('Clear all picked targets, including targets hidden by the filter.') end
    hsd.clearButton=clear
    clear:addChangeCallback(function()
      if hsd.jetMode then if not hsd.jetBusy then hsd.jetSelection={}; render() end
      else command('clear_targets','') end
    end)
    controls[#controls+1]={item=clear,label='Clear selection',action='clear_targets',field='',value='',role='button'}
    hsd.jetSlot=widget('Button','WPT 51',20,706,144,34,'EMITTERS')
    hsd.jetSlot:addChangeCallback(function()
      if not ready or paused or hsd.jetBusy or next(hsd.jetSelection) then return end
      hsd.jetStart=hsd.jetStart==58 and 51 or hsd.jetStart+1; render()
    end)
    hsd.jetButton=widget('Button','SEND TO JET',172,706,316,34,'EMITTERS','primary')
    hsd.jetButton:addChangeCallback(function()
      if not ready or paused or hsd.jetBusy or hsd.jetAvailable==false or not state.waypointExport then return end
      if not hsd.jetMode then hsd.jetMode=true; hsd.jetSelection={}
      else
        local names={}; for name in pairs(hsd.jetSelection) do names[#names+1]=name end
        table.sort(names)
        if #names>0 then
          send('jet_send','',names); hsd.jetBusy=true; hsd.jetRequest=sequence
          hsd.jetCancelPending=false; hsd.jetMessage='Preparing waypoint transfer...'
        end
      end
      render()
    end)
    if hsd.jetButton.setTooltipText then hsd.jetButton:setTooltipText('Select one emitter, then send to a reserved Hornet waypoint using the bundled client export. Waypoint names stay in this panel; the Hornet uploader cannot enter names.') end
    hsd.jetCancel=widget('Button','Cancel jet',496,706,144,34,'EMITTERS')
    hsd.jetCancel:addChangeCallback(function()
      if hsd.jetBusy then send('jet_cancel') else hsd.jetMode=false; hsd.jetSelection={} end
      render()
    end)

    local zoomOut=widget('Button','-',20,130,32,28,'MAP')
    mapRangeLabel=widget('Static','50 NM',60,130,70,28,'MAP','body')
    local zoomIn=widget('Button','+',134,130,32,28,'MAP')
    mapFitButton=widget('Button','FIT',174,130,44,28,'MAP')
    hsd.expandButton=widget('Button','EXPAND x4',226,130,112,28,'MAP')
    hsd.declutterButton=widget('Button','NORMAL',344,130,78,28,'MAP')
    hsd.declutterButton:addChangeCallback(function()
      hsd.declutter=({MIN='NORMAL',NORMAL='ALL',ALL='MIN'})[hsd.declutter]
      renderMap()
    end)
    local settings=widget('Button','MAP SET',548,632,92,26,'MAP')
    settings:addChangeCallback(function() hsd.mapSettings=not hsd.mapSettings; renderMap() end)
    hsd.tdoaBadge=widget('Static','TDOA 0/2',20,666,150,16,'MAP','mapown')
    hsd.guideStatus=widget('Static','',180,666,460,16,'MAP','mapown')
    hsd.detail=widget('Static','',20,632,400,16,'MAP','mapown')
    hsd.participants=widget('Static','',20,648,400,16,'MAP','mapown')
    hsd.guideButton=widget('Button','GUIDE OFF',428,632,114,26,'MAP')
    hsd.guideButton:addChangeCallback(function() hsd.esmGuide=not hsd.esmGuide; renderMap() end)
    hsd.dlinkButton=widget('Button','DL FLIGHT',428,130,78,28,'MAP')
    hsd.dlinkInspectButton=widget('Button','DL INFO',512,130,62,28,'MAP')
    hsd.orientationButton=widget('Button','N UP',580,130,60,28,'MAP')
    hsd.orientationButton:setTooltipText('Switch grid north-up / aircraft heading-up with ownship offset')
    hsd.orientationButton:addChangeCallback(function()
      hsd.decentered=not hsd.decentered
      renderMap()
    end)
    hsd.dlinkButton:addChangeCallback(function()
      hsd.dlinkScope=({FLIGHT='GLOBAL',GLOBAL='OFF',OFF='FLIGHT'})[hsd.dlinkScope]
      hsd.dlink={}; hsd.dlinkInspect=nil; hsd.dlinkMotion=nil
      send('poll')
      renderMap()
    end)
    hsd.dlinkInspectButton:addChangeCallback(function()
      local peers=hsd.dlink.wingmen or {}
      if #peers==0 then return end
      local nextIndex=1
      for i,peer in ipairs(peers) do
        if peer.id==hsd.dlinkInspect then nextIndex=i+1; break end
      end
      hsd.dlinkInspect=peers[nextIndex] and peers[nextIndex].id
      renderMap()
    end)
    hsd.expandButton:addChangeCallback(function()
      if not ready or paused or hsd.jetBusy or not hsd.scene or not hsd.scene.available then return end
      if hsd.expandMode or hsd.expandName then hsd.expandMode=false; hsd.expandName=nil
      else hsd.expandMode=true end
      renderMap()
    end)
    zoomOut:addChangeCallback(function() hsd.rangeIndex=math.min(#tactical.ranges,hsd.rangeIndex+1); renderMap() end)
    zoomIn:addChangeCallback(function() hsd.rangeIndex=math.max(1,hsd.rangeIndex-1); renderMap() end)
    mapFitButton:addChangeCallback(function() hsd.expandMode=false; hsd.expandName=nil; hsd.rangeIndex=tactical.fit(mapData); renderMap() end)
    local canvas=widget('Static','',tactical.x,tactical.y,tactical.width,tactical.height,'MAP','plot')
    canvas._mapLayer=true
    mapBackground=assert(loadfile(base..'Growler_MapBackground.lua'))().new(window,canvas,function()
      local item=widget('Static','',tactical.x,tactical.y,tactical.width,tactical.height,'MAP')
      item._mapLayer=true; byWidget[item].mapDynamic=true; byWidget[item].skin=nil
      return item
    end)
    mapRenderer=assert(loadfile(base..'Growler_MapRenderer.lua'))()
    mapOverlay=mapRenderer.new(function()
      local item=widget('Static','',tactical.x,tactical.y,1,1,'MAP','muted')
      item._mapLayer=true; byWidget[item].mapDynamic=true; byWidget[item].skin=nil
      item:setVisible(false)
      return item
    end,base)
    for i=1,12 do
      local index=i
      local button=widget('Button','',tactical.x,tactical.y,tactical.markerSize,tactical.markerSize,'MAP')
      button._mapLayer=true; byWidget[button].mapMarker=true
      button:addChangeCallback(function()
        local marker=mapMarkers[index]
        if marker and ready and not paused and not hsd.jetBusy and (hsd.expandMode or not hsd.pending[marker.name]) then
          hsd.focus=marker.name
          if hsd.expandMode then
            hsd.expandName=marker.name
            hsd.expandMode=false
          elseif state.targetingMode=='MANUAL' then pickTarget(marker.name) end
          renderMap()
        end
      end)
      mapButtons[i]=button
    end
    hsd.mapNote=widget('Static','Waiting for HSD positions',20,632,520,16,'MAP','mapmuted')
    hsd.mapNote._mapLayer=true; byWidget[hsd.mapNote].mapDynamic=true

    -- Bezel-style display controls live above tactical widgets, at the edges.
    local function bezel(kind,text,x,w,terrainAdjust)
      local item=widget(kind,text,x,666,w,26,'MAP',kind=='Static' and 'mapmuted' or 'mini')
      byWidget[item].mapAdjust=true; byWidget[item].terrainAdjust=terrainAdjust
      return item
    end
    hsd.viewButton=bezel('Button','TACTICAL',20,88)
    hsd.viewButton:addChangeCallback(function()
      hsd.preset=not hsd.mapView and 'TACTICAL' or ({TACTICAL='CHART',CHART='BLACK'})[hsd.preset]
      hsd.mapView=hsd.preset~='BLACK'; hsd.backgroundError=nil
      if hsd.mapView then
        mapBackground.brightness=hsd.preset=='TACTICAL' and 45 or 70
        mapBackground.contrast=hsd.preset=='TACTICAL' and 65 or 100
        mapBackground.mode=hsd.preset=='TACTICAL' and 'altitude' or 'map'
        mapBackground:retry()
      end
      renderMap()
    end)
    mapBackground.brightness=45; mapBackground.contrast=65; mapBackground.mode='altitude'
    hsd.brightnessLabel=bezel('Static','BRT 45',114,58,true)
    hsd.contrastLabel=bezel('Static','CON 65',284,62,true)
    local function adjustment(text,x,field,delta)
      local item=bezel('Button',text,x,50,true)
      item:setTooltipText(field=='brightness' and 'Background brightness, 0-100%' or 'Background contrast, 0-100% of native contrast')
      item:addChangeCallback(function()
        mapBackground[field]=math.max(0,math.min(100,mapBackground[field]+delta))
        renderMap()
      end)
    end
    adjustment('BRT +',176,'brightness',10); adjustment('BRT -',230,'brightness',-10)
    adjustment('CON +',350,'contrast',10); adjustment('CON -',404,'contrast',-10)
    hsd.mapStyle=bezel('Button','ELEV',462,80,true)
    hsd.mapStyle:setTooltipText('Cycle chart / elevation / satellite background')
    hsd.mapStyle:addChangeCallback(function()
      mapBackground.mode=({map='altitude',altitude='satellite',satellite='map'})[mapBackground.mode]
      renderMap()
    end)
    local mapReset=bezel('Button','RESET',550,90)
    mapReset:setTooltipText('Restore background brightness, contrast and chart style')
    mapReset:addChangeCallback(function()
      hsd.preset='TACTICAL'; hsd.mapView=true; hsd.backgroundError=nil
      mapBackground.brightness=45; mapBackground.contrast=65; mapBackground.mode='altitude'
      mapBackground:retry()
      renderMap()
    end)

    row('CONFIGURE',206,'INSTALLED PODS','loadout','loadout',{
      {'1x ALQ-99','1xALQ99'},{'2x ALQ-99','2xALQ99'},{'3x ALQ-99','3xALQ99'},
      {'2x ALQ-249','2xALQ249'},{'MIXED PODS','2xALQ249_1xALQ99'}})
    loadoutLabel=widget('Static','Detecting installed CJS pods...',20,278,620,24,'CONFIGURE','muted')

    row('CONFIGURE',310,'ATTACK DIRECTION','offensive_bias','offensiveBias',{
      {'AUTO','AUTO'},{'FORWARD','FORWARD'},{'LEFT','LEFT'},{'RIGHT','RIGHT'},{'AFT','AFT'}})
    row('CONFIGURE',384,'PROTECTION SECTOR','defensive_sector','defensiveSector',{
      {'ANY','ANY'},{'FORWARD','FORWARD'},{'LEFT','LEFT'},{'RIGHT','RIGHT'},{'AFT','AFT'}})
    local legacyHint=widget('Static','Set up pod availability and coverage here. Return to OPERATE for transmission and power.',20,474,620,60,'CONFIGURE','muted')
    byWidget[legacyHint].jammingLegacy=true
    podSelectors('CONFIGURE',462,483)
    jamming.typeLabel=jamWidget('Static','SIMULATED POD TYPE',20,531,620,18,'CONFIGURE','section')
    for i,option in ipairs({{'ALQ-99 LOW','ALQ99_LOW'},{'ALQ-99 HIGH','ALQ99_HIGH'}}) do
      local value=option[2]
      local item=jamWidget('Button',option[1],20+(i-1)*314,553,306,34,'CONFIGURE','button')
      item._growlerAction='pod_type'
      item:addChangeCallback(function()
        local pod=jamming.selectedPod()
        if jamming.allowed(pod,'pod_type',value) then command('pod_type',pod.id..':'..value) end
      end)
      jamming.controls[#jamming.controls+1]={item=item,action='pod_type',value=value,field='type',role='button'}
    end
    jamming.configHint=jamWidget('Static','',20,599,620,44,'CONFIGURE','muted')

    row('DISPLAY',206,'IN-GAME STATUS DISPLAY','display','displayMode',{{'COMPACT','COMPACT'},{'FULL','FULL'}})
    row('DISPLAY',280,'MESSAGE DETAIL','messages','messages',{{'LOW','LOW'},{'NORMAL','NORM'},{'DEBUG','DEBUG'}})
    row('DISPLAY',354,'RESTORE JAMMER SETTINGS','reset_defaults','',{{'RESET JAMMER SETTINGS','',role='danger'}})

    local function transferWidget(kind,text,x,y,width,height,role)
      local item=widget(kind,text,x,y,width,height,nil,role)
      byWidget[item].transfer=true
      item:setVisible(false)
      return item
    end
    transferWidget('Button','',10,0,640,700,'button') -- Opaque surface consumes clicks over the panel.
    transferWidget('Static','DATA TRANSFER IN PROGRESS',40,220,580,44,'warning')
    transferWidget('Static','DO NOT TOUCH COCKPIT OR PANEL BUTTONS',40,278,580,60,'section')
    transferWidget('Static','The right DDI and UFC are entering waypoints.\nWait until the transfer finishes.',40,352,580,62,'body')
    hsd.transferStatus=transferWidget('Static','Preparing waypoint transfer...',40,432,580,72,'muted')
    hsd.transferCancel=transferWidget('Button','CANCEL TRANSFER',180,542,300,42,'danger')
    hsd.transferCancel:addChangeCallback(function()
      if hsd.jetBusy and not hsd.jetCancelPending then
        send('jet_cancel'); hsd.jetCancelPending=true; render()
      end
    end)

    window:addHotKeyCallback('Ctrl+Shift+J', function()
      if running then setShown(not shown) end
    end)
    window:addSizeCallback(onResize)
    page='MAP'; setShown(false)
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
      if mapBackground then mapBackground:reset(); mapBackground=nil end
      if window then pcall(function() window:destroy() end) end
      window=nil; controls={}; targetButtons={}; groups={}; byWidget={}; tabs={}; mapButtons={}; mapOverlay=nil; mapError=nil
    end
  end

  local function resetSession()
    localFrames:reset()
    ew.generation=ew.generation+1
    session=tostring(socket.gettime())..':'..ew.generation
    ew.pending,ew.reply,ew.host,ew.slot=nil,nil,currentEndpoint(),nil
    ew.hotasEpoch,ew.hotasCount=nil,nil
    ready=false; linkUp=false; lastReply=0
    state={}; targets={}; hsd.dlink={}; hsd.pending={}
  end
  function hook.onSimulationStart() running=true; paused=false; ensureUi(socket.gettime()) end
  function hook.onMissionLoadEnd() running=true; paused=false; ensureUi(socket.gettime()) end
  function hook.onSimulationStop()
    if mapBackground then mapBackground:reset() end
    hsd.backgroundError=nil
    if hsd.jetBusy then send('jet_cancel') end
    hsd.jetMode=false; hsd.jetBusy=false; hsd.jetSelection={}
    mapError=nil; hsd.focus=nil; hsd.expandName=nil; hsd.expandMode=false; hsd.pending={}
    hsd.dlink={}; hsd.dlinkInspect=nil
    jamming.popup=nil; jamming.pending=nil
    running=false; ready=false; linkUp=false; shown=false; state={}; targets={}; mapData={available=false,message='No active mission'}
    resetSession()
    if uiReady then setShown(false); render() end
  end
  function hook.onMissionLoadBegin() hook.onSimulationStop() end
  function hook.onSimulationPause()
    if hsd.jetBusy then send('jet_cancel'); hsd.jetCancelPending=true end
    hsd.mapMotion=nil; hsd.dlinkMotion=nil
    paused=true; render()
  end
  function hook.onSimulationResume() paused=false; render() end
  local function netChanged(disconnected)
    ew.disconnected=disconnected
    resetSession()
    send('poll')
  end
  function hook.onNetConnect() netChanged(false) end
  function hook.onNetDisconnect() netChanged(true) end
  function hook.onSimulationFrame()
    do
      local endpoint=currentEndpoint()
      if ew.host~=endpoint then resetSession() end
      if endpoint~='' and type(net.get_my_player_id)=='function' and type(net.get_player_info)=='function' then
        local info=net.get_player_info(net.get_my_player_id())
        if type(info)=='table' then
          local slot=tostring(info.side)..':'..tostring(info.slot)
          if ew.slot and ew.slot~=slot then resetSession() end
          ew.slot=slot
        end
      end
    end
    if not running and currentEndpoint()=='' then return end
    local now = socket.gettime()
    if running then ensureUi(now) end
    if now-lastPoll >= 0.125 then send('poll'); lastPoll=now end
    for _=1,16 do
      local raw = udp:receive(8192)
      if not raw then break end
      if #raw <= 8192 then
        local ok, data = pcall(net.json2lua,raw)
        if not ok and #raw>=7000 and now-lastDecodeWarning>=10 then
          log.write('GrowlerNativePanel',log.ERROR,'Invalid large loopback JSON: bytes='..#raw..' (possible truncation; update native panel and relay together)')
          lastDecodeWarning=now
        end
        if ok and type(data)=='table' and data.kind=='local_frame' then
          local payload=localFrames:accept(data,session,token,lastAccepted,sequence,now)
          ok=false; data=nil
          if payload then
            ok,data=pcall(net.json2lua,payload)
            if ok and not framesLogged then
              log.write('GrowlerNativePanel',log.INFO,'Local frames v1 reassembled: bytes='..#payload..' socket='..tostring(socket._VERSION))
              framesLogged=true
            end
          end
        end
        if ok and type(data)=='table' and data.v==1 and data.session==session
           and data.ew_token==token
           and type(data.id)=='number' and data.id>lastAccepted and data.id<=sequence
           and type(data.status)=='table' and type(data.targets)=='table' then
          lastAccepted=data.id; lastReply=now; hsd.relayStale=false
          local epoch,count=data.hotas_epoch,data.hotas_count
          if type(epoch)=='string' and #epoch==16 and type(count)=='number' and count>=0 and count%1==0 then
            if ew.hotasEpoch~=epoch then
              ew.hotasEpoch,ew.hotasCount=epoch,count
            elseif count>ew.hotasCount then
              local toggle=(count-ew.hotasCount)%2==1
              ew.hotasCount=count
              if toggle and running and uiReady then setShown(not shown) end
            end
          end
          sendSessionRequest(data.ew_request,now)
          ew.linkStatus=data.connected==true and 'DCS SESSION' or tostring(data.message or '')
          if data.accepted==false then
            for name,pending in pairs(hsd.pending) do
              if pending.id==data.id then hsd.pending[name]=nil end
            end
          end
          if ready and data.ready~=true then
            log.write('GrowlerNativePanel',log.INFO,'EW state became unavailable: relayConnected='..tostring(data.connected==true)..' page='..page)
          elseif not ready and data.ready==true then
            log.write('GrowlerNativePanel',log.INFO,'EW state ready: page='..page)
          end
          ready=data.ready==true; linkUp=data.connected==true or ready
          if state.unit~=data.status.unit or data.ready~=true then hsd.focus=nil; hsd.expandName=nil; hsd.expandMode=false; hsd.pending={}; hsd.jetMode=false; hsd.jetSelection={} end
          if data.jet and (not hsd.jetRequest or data.id>=hsd.jetRequest) then
            hsd.jetBusy=data.jet.busy==true
            if not hsd.jetBusy then hsd.jetCancelPending=false end
            hsd.jetAvailable=data.jet.available
            if data.jet.message then hsd.jetMessage=data.jet.message end
            if messageLabel and messageLabel.setTooltipText then messageLabel:setTooltipText(hsd.jetMessage or '') end
          elseif hsd.jetRequest and data.id>=hsd.jetRequest then hsd.jetBusy=false end
          if state.missionGeneration~=data.status.missionGeneration or state.slotId~=data.status.slotId
              or state.coalition~=data.status.coalition or state.unit~=data.status.unit or not ready then
            hsd.dlinkInspect=nil; hsd.mapMotion=nil; hsd.dlinkMotion=nil
          end
          state=data.status or {}; targets=data.targets or {}
          local currentEsm=ready and state.esmSettingsVersion==4 and state.esm or {}
          local notice=currentEsm.notification
          local number=type(notice)=='table' and notice[1] or 0
          local noticeEpoch=tostring(currentEsm.eventEpoch)..'/'..tostring(state.commandContext)
          if not ready or esm.noticeEpoch~=noticeEpoch then
            esm.noticeEpoch=noticeEpoch; esm.noticeSeq=number; esm.notice=nil; esm.noticeUntil=0
          elseif number>(esm.noticeSeq or 0) then
            esm.noticeSeq=number
            local age=(currentEsm.missionTime or 0)-notice[2]
            if currentEsm.alerts~='OFF' and age>=0 and age<=8 then
              esm.notice=string.format('FIX READY %s %s Q%d',notice[4],tactical.shortName(notice[5],18),notice[6])
              esm.noticeDetail=string.format('FIX READY — %s %s Q%d | 95%% ellipse %.2f x %.2f km (full size)',
                notice[4],notice[5],notice[6],notice[7]*2/1000,notice[8]*2/1000)
              esm.noticeUntil=now+6
            end
          end
          hsd.dlink=ready and type(data.dlink)=='table' and data.dlink or {}
          hsd.locations=type(data.locations)=='table' and data.locations or {}
          mapData=type(data.map)=='table' and data.map or {available=false,message='Update the native relay for tactical positions'}
          if tactical and shown and page=='MAP' and ready and not paused and not hsd.jetBusy then
            hsd.mapMotion=tactical.sample(hsd.mapMotion,mapData,now)
            hsd.dlinkMotion=tactical.sample(hsd.dlinkMotion,hsd.dlink,now)
          else
            hsd.mapMotion=nil; hsd.dlinkMotion=nil
          end
          if state.targetPagingVersion==1 then
            local selected={}
            for _,name in ipairs(state.selectedTargets or {}) do selected[name]=true end
            for _,target in ipairs(targets) do target.selected=selected[target.name]==true end
          elseif state.targetingMode=='MANUAL' and type(state.targets)=='table' then targets=state.targets end
          if mapData.available~=true then hsd.expandName=nil; hsd.expandMode=false; hsd.focus=nil end
          if tostring(data.message or '')~=(hsd.lastMessage or '') then
            hsd.lastMessage=tostring(data.message or ''); hsd.notice=hsd.lastMessage; hsd.noticeUntil=now+5
          end
          if uiReady then
            statusLabel:setText(state.message or (ready and 'Connected' or 'Waiting for authenticated Growler slot'))
            messageLabel:setText(resetArmedUntil>now and 'Press CONFIRM RESET within 5 seconds to restore jammer settings.'
              or (page=='EMITTERS' and hsd.jetMessage or tostring(data.message or '')))
          end
          render()
        end
      end
    end
    if shown and page=='MAP' and not paused and not hsd.jetBusy and ready
        and now-(hsd.lastMapDraw or 0)>=1/30 then
      local last=hsd.lastMapDraw or 0
      local mapMoving=hsd.mapMotion and hsd.mapMotion.previous
        and last<hsd.mapMotion.received+hsd.mapMotion.interval
      local dlMoving=hsd.dlinkMotion and hsd.dlinkMotion.previous
        and last<hsd.dlinkMotion.received+hsd.dlinkMotion.interval
      if mapMoving or dlMoving then renderMap(now) end
    end
    if now-lastReply > 2 and not hsd.relayStale then
      log.write('GrowlerNativePanel',log.INFO,'Local relay replies stale: gap='..(lastReply>0 and string.format('%.2fs',now-lastReply) or 'awaiting first reply')..' page='..page)
      hsd.relayStale=true
      if hsd.jetBusy and not hsd.jetCancelPending then send('jet_cancel'); hsd.jetCancelPending=true end
      hsd.dlink={}; hsd.dlinkInspect=nil; hsd.mapMotion=nil; hsd.dlinkMotion=nil
      ready=false; linkUp=false; state={}; targets={}; mapData={available=false,message='Relay unavailable; tactical positions hidden'}
      ew.linkStatus='RELAY OFFLINE'
      if uiReady then
        statusLabel:setText('Native relay unavailable; controls disabled')
        messageLabel:setText('Check the Growler client supervisor task and logs.')
      end
      render()
    end
  end
  DCS.setUserCallbacks(hook)
  log.write('GrowlerNativePanel',log.INFO,'Loaded: DCS owns mouse and rendering; no input capture')
end

local ok, err = pcall(boot)
if not ok then log.write('GrowlerNativePanel',log.ERROR,tostring(err)) end
