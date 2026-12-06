-- Opt-in, mission-only one-client test. The generated test mission loads this
-- before the normal adapter. Do not include it in ordinary multiplayer missions.
local cfg=assert(GROWLER_ESM_TEST,'Test mission configuration missing')
assert(cfg.version==1 and type(cfg.ownerName)=='string' and type(cfg.unitName)=='string')
cfg.helperVersion=2
cfg.lastAction='Helper ready'
local built={}
local function controls(_,now)
  local owner=Unit.getByName(cfg.ownerName)
  if owner and owner:isExist() and owner:getPlayerName() then
    local groupId=owner:getGroup():getID()
    if not built[groupId] then
      built[groupId]=true
      local root=missionCommands.addSubMenuForGroup(groupId,'ESM TEST - SIMULATED PARTNER')
      local function message(text)
        trigger.action.outTextForGroup(groupId,'[ESM TEST]\n'..text,12)
      end
      local function option(label,fn)
        missionCommands.addCommandForGroup(groupId,label,root,function()
          fn(); cfg.lastAction=label; cfg.lastRequestResult=nil
          message(label..' requested. Wait 2 seconds, then inspect ESM TDOA / SIM PARTNER feedback.')
        end)
      end
      option('Partner ENABLED',function() cfg.enabled=true end)
      option('Partner DISABLED',function() cfg.enabled=false end)
      option('Partner slots BUSY (2 of 2)',function() cfg.busy=true end)
      option('Partner slots FREE',function() cfg.busy=false end)
      option('Partner requests your selected track',function() cfg.requestSelected=true end)
      missionCommands.addCommandForGroup(groupId,'Print partner slot usage',root,function()
        message(type(cfg.status)=='function' and cfg.status() or 'Receiver service not started yet')
      end)
      message('One-client TDOA test. Partner is an AI receiver, not a network client.\nKeep TX OFF. Select TDOA targets manually in ESM SETUP.\nUse this F10 menu for slot capacity and contributor-loss checks.')
    end
  end
  return now+2
end
timer.scheduleFunction(controls,nil,timer.getTime()+2)
env.info('[GrowlerESMTest] Mission-only simulated partner helper loaded')
