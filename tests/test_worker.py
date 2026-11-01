"""Run the real worker and batch collector against the real Lua hook limiter."""
import json
import unittest
from unittest.mock import patch
from urllib.parse import quote, unquote

from overlay.jet_transfer import JetTransfer
from overlay.protocol import BridgeError
from overlay.worker import NetworkWorker
from tests import test_dcs_pairing


class WorkerBatchTests(unittest.TestCase):
    def run_batch(self, interval, setup_manual=False):
        hook=test_dcs_pairing.PairingTests()
        hook.setUp()
        client=hook.pair(2,'a'*32,'c'*32)
        clock=[100.0]
        requests=[]
        uploaded=[]
        hook.lua.globals().makeSnapshot=lambda player,action,value: json.dumps(dict(
            ok=True,unit='Hornet',unitId=123,name=value,displayName='SA-10',
            latitude=40.1,longitude=44.2,elevationFt=100,rangeNm=30))
        hook.lua.execute('''sandbox.GROWLER_AEA_VR_API.command=function(player,action,value)
          return makeSnapshot(player,action,value) end''')

        class Remote:
            sequence=0
            def __init__(self, **kwargs): pass
            def connect(self): pass
            def close(self): pass
            def request(self, kind, action='', value=''):
                self.sequence+=1
                hook.lua.globals().now=clock[0]
                fields=['REQ',str(self.sequence),kind]
                if kind=='SET': fields += [quote(action,safe=''),quote(value,safe='')]
                requests.append((clock[0],kind,action,value))
                reply=hook.globals.send(client,'|'.join(fields)).strip().split('|',3)
                message=unquote(reply[3])
                if reply[2]!='OK': raise BridgeError(message)
                return json.loads(message)

        class Worker(NetworkWorker):
            def msleep(self, milliseconds):
                clock[0]+=milliseconds/1000
                if clock[0]>110: raise AssertionError('Worker batch did not finish')

        worker=Worker(dict(host='localhost',token='a'*32))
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
                if setup_manual: worker.submit('targeting','MANUAL')
                jet.start([f'Site {i}' for i in range(8)],51,'Hornet',100,'Alpha')
        worker.link_changed.connect(connected)
        with patch('overlay.worker.BridgeClient',Remote), patch('overlay.worker.time.monotonic',lambda:clock[0]):
            worker.run()
        return requests,uploaded,jet

    def test_unpaced_batch_reproduces_real_hook_rate_limit_after_first_emitter(self):
        requests,uploaded,jet=self.run_batch(0.0)
        self.assertFalse(uploaded)
        self.assertEqual(len(jet.records),1)
        self.assertEqual(jet.message,'Rate limited')

    def test_eight_waypoints_pass_existing_hook_limiter_without_retries(self):
        requests,uploaded,jet=self.run_batch(NetworkWorker.COMMAND_INTERVAL)
        commands=[entry for entry in requests if entry[1]=='SET']
        self.assertEqual([entry[3] for entry in commands],[f'Site {i}' for i in range(8)])
        self.assertTrue(all(b[0]-a[0]>=.15 for a,b in zip(commands,commands[1:])))
        self.assertEqual([p['slot'] for p in uploaded],list(range(51,59)))
        self.assertEqual([p['playerName'] for p in uploaded],['Alpha']*8)
        self.assertGreaterEqual(sum(entry[1]=='STATUS' for entry in requests),2)
        self.assertLess(commands[-1][0]-commands[0][0],4)

    def test_manual_setup_and_waypoint_snapshots_share_the_same_command_spacing(self):
        requests,uploaded,jet=self.run_batch(NetworkWorker.COMMAND_INTERVAL,setup_manual=True)
        commands=[entry for entry in requests if entry[1]=='SET']
        self.assertEqual([(entry[2],entry[3]) for entry in commands],
                         [('targeting','MANUAL')]+[('waypoint',f'Site {i}') for i in range(8)])
        self.assertTrue(all(b[0]-a[0]>=.15 for a,b in zip(commands,commands[1:])))
        self.assertEqual(len(uploaded),8)

