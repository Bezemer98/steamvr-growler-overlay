import json
from pathlib import Path
import unittest
from lupa.lua51 import LuaRuntime

from overlay.local_frames import datagrams, MAX_PACKET


class LocalFrameTests(unittest.TestCase):
    def setUp(self):
        self.lua=LuaRuntime()
        self.frames=self.lua.execute(Path('dcs/Growler_LocalFrames.lua').read_text()).new()

    def table(self, value):
        return self.lua.table_from(value)

    def payload(self, identity=3):
        return json.dumps(dict(v=1,session='s',id=identity,ew_token='a'*64,local_frames=1,
            ready=True,status=dict(ready=True),targets=[dict(name='Radar '+str(i),label='"\\\u00e9'*20) for i in range(90)]),
            ensure_ascii=True,separators=(',',':')).encode('ascii')

    def push(self, packet, last=0, sent=10, now=0):
        return self.frames.accept(self.frames,self.table(json.loads(packet)),'s','a'*64,last,sent,now)

    def test_large_legacy_datagram_truncates_but_small_frames_reassemble_exactly(self):
        payload=self.payload()
        self.assertGreater(len(payload),8192)
        with self.assertRaises(ValueError): json.loads(payload[:8192])
        packets=datagrams(payload)
        self.assertGreater(len(packets),1)
        self.assertTrue(all(len(p)<=MAX_PACKET for p in packets))
        result=None
        for packet in reversed(packets):
            result=self.push(packet)
        self.assertEqual(result.encode('ascii'),payload)
        self.assertEqual(json.loads(result)['targets'][0]['label'],'"\\\u00e9'*20)

    def test_missing_duplicate_and_next_snapshot_recovery(self):
        packets=datagrams(self.payload())
        self.assertIsNone(self.push(packets[0]))
        self.assertIsNone(self.push(packets[0]))
        for p in packets[2:]: self.assertIsNone(self.push(p))
        result=None
        for p in datagrams(self.payload(4)): result=self.push(p,now=.3)
        self.assertEqual(json.loads(result)['id'],4)

    def test_authentication_session_replay_bounds_and_timeout(self):
        packets=datagrams(self.payload())
        for changes in [dict(ew_token='wrong'),dict(session='old'),dict(id=11),dict(total=21),dict(part=0),dict(body='x'*3001)]:
            frame=json.loads(packets[0]);frame.update(changes)
            self.assertIsNone(self.push(json.dumps(frame)))
            self.assertIsNone(self.frames.pending)
        for p in packets: self.assertIsNone(self.push(p,last=3))
        self.push(packets[0])
        for p in packets[1:]: self.assertIsNone(self.push(p,now=1.1))
        self.frames.reset(self.frames)
        self.assertIsNone(self.frames.pending)

    def test_conflicting_duplicates_are_discarded(self):
        packets=datagrams(self.payload())
        self.push(packets[0]); frame=json.loads(packets[0]);frame['body']='different'
        self.assertIsNone(self.push(json.dumps(frame)))
        self.assertIsNone(self.frames.pending)

    def test_small_reply_and_legacy_update_notice(self):
        small=b'{"v":1}'
        self.assertEqual(datagrams(small),[small])
        old=json.loads(self.payload());del old['local_frames']
        packets=datagrams(json.dumps(old).encode())
        self.assertEqual(len(packets),1)
        self.assertLessEqual(len(packets[0]),MAX_PACKET)
        self.assertFalse(json.loads(packets[0])['ready'])
        self.assertIn('Update',json.loads(packets[0])['message'])
