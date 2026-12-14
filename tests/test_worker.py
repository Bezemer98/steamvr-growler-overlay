"""Run the real worker and single-waypoint collector against the real Lua hook limiter."""
import json
import unittest
from unittest.mock import patch

from overlay.jet_transfer import JetTransfer
from overlay.session_transport import TransportError
from overlay.worker import NetworkWorker
from tests.dcs_hook_fixture import DcsHookFixture


class WorkerTransferTests(unittest.TestCase):
    def test_ew_polling_intervals_with_fast_replies(self):
        clock=[100.0]
        times={'STATUS':[], 'TARGETS':[]}

        class Worker(NetworkWorker):
            def msleep(self, milliseconds):
                clock[0]+=milliseconds/1000
                if clock[0]>102: self._stopping=True

        class Remote:
            identity='session'
            def __init__(self, channel): pass
            def connect(self): pass
            def check(self): pass
            def close(self): pass
            def request(self, kind, *args):
                times[kind].append(clock[0])
                return {'ready':True,'unit':'Growler'} if kind=='STATUS' else []

        with patch('overlay.worker.DcsSessionClient',Remote),patch('overlay.worker.time.monotonic',lambda:clock[0]):
            Worker(None).run()
        for kind,interval in [('STATUS',.1),('TARGETS',.2625)]:
            samples=times[kind]
            self.assertGreaterEqual(len(samples),3)
            for a,b in zip(samples,samples[1:]):
                self.assertAlmostEqual(b-a,interval,delta=.026)

    def test_slow_hsd_queries_do_not_starve_status_or_optional_streams(self):
        clock=[100.0]; status_times=[]; kinds=[]
        class Worker(NetworkWorker):
            def msleep(self, milliseconds):
                clock[0]+=milliseconds/1000
                if clock[0]>135: self._stopping=True
        worker=Worker(None)
        worker.set_map_enabled(True); worker.set_dlink_scope('FLIGHT')
        class Remote:
            identity='session'
            def __init__(self, channel): pass
            def connect(self): pass
            def check(self): pass
            def close(self): pass
            def request(self,kind,action='',value='',**kwargs):
                kinds.append(kind); clock[0]+=1.2  # Healthy heartbeat, slow serialized RPC round trips.
                if kind=='STATUS':
                    status_times.append(clock[0])
                    return dict(ready=True,unit='Growler',slotId='1',missionGeneration='m',targetingMode='MANUAL',
                        targetPagingVersion=1,targetPagingTransportVersion=1,ewDatalink=True,ewDatalinkVersion=1,
                        tacticalIntervalMs=500,transmitterLocations=True,transmitterFilters=True,transmitterRange=True)
                if kind=='TARGETS': return dict(version=1,offset=int(value),nextOffset=0,items=[])
                return dict(available=True)
        with patch('overlay.worker.DcsSessionClient',Remote),patch('overlay.worker.time.monotonic',lambda:clock[0]):
            worker.run()
        self.assertTrue({'STATUS','TARGETS','MAP','DLINK'}.issubset(kinds))
        self.assertNotIn('SET',kinds)
        self.assertGreater(len(status_times),5)
        self.assertLess(max(b-a for a,b in zip(status_times,status_times[1:])),4.0)

    def run_transfer(self, interval, setup_manual=False):
        hook = DcsHookFixture()
        g = hook.globals
        g.players[2].slot = 123
        g.rpc.method.GrowlerEWHelloV1(2, 1, 'a'*32)
        generation = g.offers[1][5]
        g.rpc.method.GrowlerEWRequestV1(2, 1, generation, 1, 'STATUS', '', '', '')
        g.deliverEvents()
        g.hook.onSimulationFrame()
        context = json.loads(g.offers[2][5])['commandContext']
        g.now += 1
        clock=[101.0]
        requests=[]
        uploaded=[]
        hook.lua.globals().makeSnapshot=lambda player,action,value: json.dumps(dict(
            ok=True,unit='Hornet',unitId=123,name=value,displayName='SA-10',
            latitude=40.1,longitude=44.2,elevationFt=100,rangeNm=30))
        hook.lua.execute('''sandbox.GROWLER_AEA_VR_API.command=function(player,action,value)
          return makeSnapshot(player,action,value) end''')

        class Remote:
            sequence = 1
            identity = "test-session"

            def __init__(self, channel): pass
            def connect(self): pass
            def check(self): pass
            def close(self): pass

            def request(self, kind, action='', value='', *, command_context=''):
                self.sequence += 1
                g.now = clock[0]
                requests.append((clock[0], kind, action, value))
                g.rpc.method.GrowlerEWRequestV1(2, 1, generation, self.sequence, kind, action, value, command_context)
                g.deliverEvents()
                g.hook.onSimulationFrame()
                reply = g.offers[len(g.offers)]
                assert reply[3] == self.sequence
                if not reply[4]:
                    raise TransportError(reply[5])
                return json.loads(reply[5])

        class Worker(NetworkWorker):
            def msleep(self, milliseconds):
                clock[0]+=milliseconds/1000
                if clock[0]>110: raise AssertionError('Worker transfer did not finish')

        worker=Worker(None)
        worker.COMMAND_INTERVAL=interval
        jet=JetTransfer(worker,'a'*64)
        def launch():
            uploaded.extend(jet.records)
            jet.fail('Waypoint staged')
            worker._stopping=True
        jet._launch=launch
        def snapshot(name,data):
            jet.snapshot(name,data)
            if not jet.busy: worker._stopping=True
        worker.waypoint_received.connect(snapshot)
        def connected(ready,detail):
            if ready:
                if setup_manual: worker.submit('targeting','MANUAL',context)
                jet.start(['Site 0'],51,'Hornet',100,'Alpha', command_context=context)
        worker.link_changed.connect(connected)
        with patch('overlay.worker.DcsSessionClient',Remote), patch('overlay.worker.time.monotonic',lambda:clock[0]):
            worker.run()
        return requests,uploaded,jet

    def test_unpaced_setup_reproduces_real_hook_rate_limit(self):
        requests,uploaded,jet=self.run_transfer(0.0,setup_manual=True)
        self.assertFalse(uploaded)
        self.assertEqual(len(jet.records),0)
        self.assertEqual(jet.message,'Rate limited')

    def test_one_waypoint_passes_existing_hook_limiter_without_retries(self):
        requests,uploaded,jet=self.run_transfer(NetworkWorker.COMMAND_INTERVAL)
        commands=[entry for entry in requests if entry[1]=='SET']
        self.assertEqual([entry[3] for entry in commands],['Site 0'])
        self.assertEqual([p['slot'] for p in uploaded],[51])
        self.assertEqual([p['playerName'] for p in uploaded],['Alpha'])
        self.assertGreaterEqual(sum(entry[1]=='STATUS' for entry in requests),1)

    def test_manual_setup_and_waypoint_snapshots_share_the_same_command_spacing(self):
        requests,uploaded,jet=self.run_transfer(NetworkWorker.COMMAND_INTERVAL,setup_manual=True)
        commands=[entry for entry in requests if entry[1]=='SET']
        self.assertEqual([(entry[2],entry[3]) for entry in commands],
                         [('targeting','MANUAL')]+[('waypoint','Site 0')])
        self.assertTrue(all(b[0]-a[0]>=.15 for a,b in zip(commands,commands[1:])))
        self.assertEqual(len(uploaded),1)
