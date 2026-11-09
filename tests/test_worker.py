"""Run the real worker and single-waypoint collector against the real Lua hook limiter."""
import json
import unittest
from unittest.mock import patch

from overlay.jet_transfer import JetTransfer
from overlay.session_transport import TransportError
from overlay.worker import NetworkWorker
from tests.dcs_hook_fixture import DcsHookFixture


class WorkerBatchTests(unittest.TestCase):
    def run_batch(self, interval, setup_manual=False):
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
                if clock[0]>110: raise AssertionError('Worker batch did not finish')

        worker=Worker(None)
        worker.COMMAND_INTERVAL=interval
        jet=JetTransfer(worker,'a'*64)
        def launch():
            uploaded.extend(jet.records)
            jet.fail('Batch staged')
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
        requests,uploaded,jet=self.run_batch(0.0,setup_manual=True)
        self.assertFalse(uploaded)
        self.assertEqual(len(jet.records),0)
        self.assertEqual(jet.message,'Rate limited')

    def test_one_waypoint_passes_existing_hook_limiter_without_retries(self):
        requests,uploaded,jet=self.run_batch(NetworkWorker.COMMAND_INTERVAL)
        commands=[entry for entry in requests if entry[1]=='SET']
        self.assertEqual([entry[3] for entry in commands],['Site 0'])
        self.assertTrue(all(b[0]-a[0]>=.15 for a,b in zip(commands,commands[1:])))
        self.assertEqual([p['slot'] for p in uploaded],[51])
        self.assertEqual([p['playerName'] for p in uploaded],['Alpha'])
        self.assertGreaterEqual(sum(entry[1]=='STATUS' for entry in requests),1)
        self.assertLess(commands[-1][0]-commands[0][0],4)

    def test_manual_setup_and_waypoint_snapshots_share_the_same_command_spacing(self):
        requests,uploaded,jet=self.run_batch(NetworkWorker.COMMAND_INTERVAL,setup_manual=True)
        commands=[entry for entry in requests if entry[1]=='SET']
        self.assertEqual([(entry[2],entry[3]) for entry in commands],
                         [('targeting','MANUAL')]+[('waypoint','Site 0')])
        self.assertTrue(all(b[0]-a[0]>=.15 for a,b in zip(commands,commands[1:])))
        self.assertEqual(len(uploaded),1)
