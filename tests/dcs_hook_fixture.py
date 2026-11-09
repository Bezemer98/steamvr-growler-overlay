"""Simulated DCS GUI and mission Lua environments."""
from pathlib import Path
from lupa.lua51 import LuaRuntime


class DcsHookFixture:
    def __init__(self):
        self.lua = LuaRuntime(unpack_returned_tuples=True)
        self.lua.execute('''
          now = 100
          calls, events = {}, {}
          players = { [2]={ucid="pilot-a",name="Alpha"}, [3]={ucid="pilot-b",name="Bravo"} }
          logs={}
          log = {ERROR=1, WARNING=2, INFO=3, write=function(tag,level,msg) logs[#logs+1]=msg end}
          lfs = {writedir=function() return "unused/" end}
          dofile = function() error("No manual credentials configured") end
          net = {
            get_player_info=function(id) return players[id] end,
            get_player_list=function() return {2,3} end,
            dostring_in=function(zone,code)
              assert(zone=="mission", "wrong Lua environment")
              local fn, err=loadstring(code)
              assert(fn,err)
              setfenv(fn,missionInterface)
              return fn(), true
            end
          }
          -- Separate globals reproduce DCS's interface/DO SCRIPT boundary.
          -- a_do_script deliberately discards every return value, as in the logs.
          sandbox={type=type,pcall=pcall,error=error,string=string,tostring=tostring}
          sandbox.env={info=function(msg) logs[#logs+1]=msg end}
          sandbox.trigger={action={userEvent=function(...)
            -- DCS's native event boundary coerces numeric-looking strings.
            local args={...}
            for i,value in ipairs(args) do
              if type(value)=="string" and tonumber(value) then args[i]=tonumber(value) end
            end
            events[#events+1]=args
          end}}
          sandbox.GROWLER_AEA_VR_API={
            status=function(player)
              calls[#calls+1]='status(' .. string.format('%q',player) .. ')'
              return '{"ready":true}'
            end,
            targets=function(player) return '[]' end,
            command=function(player,action,value)
              calls[#calls+1]='command(' .. string.format('%q',player) .. ')'
              return '{"ok":true}'
            end
          }
          missionInterface={type=type,a_do_script=function(code)
            local fn,err=loadstring(code)
            assert(fn,err)
            setfenv(fn,sandbox)
            fn()
            return ""
          end}
          function deliverEvents()
            while #events>0 do
              local event=table.remove(events,1)
              hook.onGameEvent('user_event',unpack(event))
            end
          end
          DCS = {setUserCallbacks=function(value) hook=value end, isServer=function() return true end}
          net.get_server_id=function() return 1 end
          net.send_rpc_request=function() end
          offers={}
          rpc={method={},sendEvent=function(to,method,...)
            assert(method=='GrowlerEWReplyV1')
            offers[#offers+1]={to=to, ...}
          end}
          DCS.getRealTime=function() return now end
          DCS.UNIT_NAME=1
          DCS.getUnitProperty=function(slot) return 'Growler-'..slot end
          sandbox.GROWLER_AEA_VR_API.slotIdentityVersion=1
          local oldRequire=require
          require=function(name)
            assert(name~='socket','Session hook must not load LuaSocket')
            return oldRequire(name)
          end
          package.loaded.RPC=rpc
        ''')
        self.lua.execute(Path("dcs/Growler_AEA_Hook.lua").read_text(encoding="utf-8"))
        self.globals = self.lua.globals()
