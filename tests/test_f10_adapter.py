"""F10 visibility and coordinate paging tests against the actual mission adapter."""
import json
from pathlib import Path
import unittest
from lupa.lua51 import LuaRuntime


class F10AdapterTests(unittest.TestCase):
    def setUp(self):
        self.lua=LuaRuntime(unpack_returned_tuples=True)
        source=Path('dcs/Growler_AEA_Script.lua').read_text(encoding='utf-8')
        helpers=source[source.index('local function vrJsonString'):source.index('local function vrStatus')]
        self.lua.execute('''
          NAME_PREFIX='[EA-18G]'; now=100; live={}; removed={}; callbacks={}
          timer={getTime=function() return now end,scheduleFunction=function(cb) callbacks[#callbacks+1]=cb end}
          trigger={action={removeMark=function(id) removed[#removed+1]=id; live[id]=nil end,
            markToGroup=function(id,text,point,group,readonly,message)
              assert(readonly and message==''); live[id]={text=text,x=point.x,z=point.z,group=group}
            end}}
          function unit(player,group,x,z)
            return {player=player,x=x,z=z,getPlayerName=function(self) return self.player end,
              isActive=function() return true end,getRadar=function() return true end,
              getGroup=function() return {getID=function() return group end} end,
              getPoint=function(self) return {x=self.x,y=0,z=self.z} end}
          end
          alpha=unit('Alpha',101,0,0); bravo=unit('Bravo',202,0,0)
          siteA=unit(nil,0,1000,2000); siteB=unit(nil,0,8000,9000)
          siteA.getID=function() return 11 end; siteB.getID=function() return 12 end
          units={['[EA-18G] A']=alpha,['[EA-18G] B']=bravo}
          Unit={getByName=function(name) return units[name] end}
          safeExists=function(u) return u~=nil end
          AEA={jammers={['[EA-18G] A']={rwr=true,rwrMode='STICKY'},['[EA-18G] B']={}}}
          eligibleA={Site={bestUnit=siteA}}; eligibleB={Private={bestUnit=siteB}}
          emitterTargetMapForJammer=function(u) return u==alpha and eligibleA or eligibleB end
          ensureJammerState=function(u) return u==alpha and AEA.jammers['[EA-18G] A'] or AEA.jammers['[EA-18G] B'] end
          radarAvailable=function(u) return safeExists(u) and u:isActive() and u:getRadar() end
          alpha.getCoalition=function() return alpha end
          bravo.getCoalition=function() return bravo end
          enemySideOf=function(u) return u end
          hasLOS=function() return true end
          scanEmitters=function(u)
            local result={}
            for name,gm in pairs(u==alpha and eligibleA or eligibleB) do
              local emitter=gm.bestUnit
              local original=emitter:getGroup()
              original.getName=function() return name end
              emitter.getGroup=function() return original end
              emitter.getName=function() return name end
              emitter.getCoalition=function() return u end
              result[#result+1]=emitter
            end
            return result
          end
          function located(u,id)
            return {object=u,unitId=tostring(u:getID()),id=id,category='SAM',
              lastObserved=100,fitTime=100,localSeconds=100,positionReady=true,
              sensors={},looks={},bearing={n=0,e=0,angle=0},
              estimate={n=1200,e=2400,nn=10000,ne=0,ee=2500,geometry=40,looks=8}}
          end
          track=located(siteA,'T1')
          ensureJammerState(alpha).esm={tracks={Site=track}}
          ensureJammerState(bravo).esm={tracks={Private=located(siteB,'T2')}}
        '''+helpers+'\ncommand=vrCommand')

    def command(self,pilot,value):
        return json.loads(self.lua.globals().command(pilot,'f10_markers',value))

    def test_show_hide_only_affects_own_group_and_has_no_rwr_feed(self):
        self.assertTrue(self.command('Alpha','ON')['ok'])
        self.assertTrue(self.command('Bravo','ON')['ok'])
        marks=list(self.lua.globals().live.values())
        self.assertEqual({m['group'] for m in marks},{101,202})
        self.assertFalse(self.lua.eval("AEA.jammers['[EA-18G] A'].rwr"))
        self.assertEqual(self.lua.eval("AEA.jammers['[EA-18G] A'].rwrMode"),'NORMAL')
        self.assertTrue(self.command('Alpha','OFF')['ok'])
        self.assertEqual([m['group'] for m in self.lua.globals().live.values()],[202])
        self.assertFalse(self.command('Unknown','ON')['ok'])

    def test_marker_uses_estimated_position_and_follows_grade_and_freshness(self):
        self.command('Alpha','ON')
        mark=next(self.lua.globals().live.values())
        self.assertIn('T1 Q3',mark['text'])
        self.assertEqual((mark['x'],mark['z']),(1200,2400))
        self.lua.execute('track.localSeconds=40; callbacks[1](nil,102)')
        self.assertIn('T1 Q2',next(self.lua.globals().live.values())['text'])
        for change in ('track.localSeconds=6','now=116','track.unitId="99"'):
            self.lua.execute('now=100; track.localSeconds=100; callbacks[1](nil,100)')
            self.assertTrue(list(self.lua.globals().live.values()))
            self.lua.execute(change+'; callbacks[1](nil,now)')
            self.assertFalse(list(self.lua.globals().live.values()))

    def test_marker_moves_and_is_removed_when_emitter_or_pilot_leaves(self):
        self.command('Alpha','ON')
        self.assertEqual(next(self.lua.globals().live.values())['x'],1200)
        self.lua.execute('track.estimate.n=4000; callbacks[1](nil,102)')
        self.assertEqual(next(self.lua.globals().live.values())['x'],4000)
        self.lua.execute('eligibleA={}; callbacks[1](nil,104)')
        self.assertEqual(len(self.lua.globals().live),0)
        self.lua.execute('eligibleA={Site={bestUnit=siteA}}; alpha.player="Alpha"')
        self.command('Alpha','ON')
        self.lua.execute('alpha.player="Replacement"; callbacks[1](nil,106)')
        self.assertEqual(len(self.lua.globals().live),0)
        self.assertFalse(self.lua.eval("AEA.jammers['[EA-18G] A'].vrF10Enabled"))
