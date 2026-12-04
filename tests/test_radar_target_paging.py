"""Run the actual worker's paging loop, including a slot change mid-collection."""
import unittest
from unittest.mock import patch

from overlay.worker import NetworkWorker


class RadarTargetPagingTests(unittest.TestCase):
    def collect(self, change_slot=False, hook_support=True):
        clock=[100.0]
        requests=[]
        emitted=[]
        failures=[]
        slot=['A']

        class Remote:
            identity='session'
            def __init__(self, channel): pass
            def connect(self): pass
            def check(self): pass
            def close(self): pass
            def request(self, kind, action='', value=''):
                requests.append((clock[0],kind,action,value,slot[0]))
                if kind=='STATUS':
                    return dict(ready=True,unit=slot[0],slotId=slot[0],missionGeneration='mission',
                                targetScope='RADAR',targetPagingVersion=1,
                                targetPagingTransportVersion=1 if hook_support else None)
                self.assert_page(kind,action)
                offset=int(value)
                page=dict(version=1,offset=offset,nextOffset=2 if offset==1 else 0,
                          items=[dict(name=slot[0]+str(offset),parentGroup='Battery')])
                if change_slot and slot[0]=='A' and offset==1:
                    slot[0]='B'
                    clock[0]+=.85
                return page
            @staticmethod
            def assert_page(kind,action):
                assert (kind,action)==('TARGETS','PAGE')

        class Worker(NetworkWorker):
            def msleep(self, milliseconds):
                clock[0]+=milliseconds/1000
                if clock[0]>105: raise AssertionError('Paging did not finish')

        worker=Worker(None)
        def received(targets):
            emitted.append(targets)
            if len(targets)==2: worker._stopping=True
        def link(ready,message):
            if not ready:
                failures.append(message)
                worker._stopping=True
        worker.targets_received.connect(received)
        worker.link_changed.connect(link)
        with patch('overlay.worker.DcsSessionClient',Remote), patch('overlay.worker.time.monotonic',lambda:clock[0]):
            worker.run()
        return requests,emitted,failures

    def test_collects_pages_without_changing_request_or_set_context(self):
        requests,emitted,failures=self.collect()
        self.assertFalse(failures)
        self.assertEqual([t['name'] for t in emitted[-1]],['A1','A2'])
        pages=[r for r in requests if r[1]=='TARGETS']
        self.assertEqual([r[3] for r in pages],['1','2'])
        self.assertGreaterEqual(pages[1][0]-pages[0][0],.20)
        self.assertFalse(any(r[1]=='SET' for r in requests))

    def test_slot_change_discards_the_incomplete_old_aircraft_list(self):
        requests,emitted,failures=self.collect(change_slot=True)
        self.assertFalse(failures)
        self.assertEqual([t['name'] for t in emitted[-1]],['B1','B2'])
        self.assertFalse(any(t['name'].startswith('A') for batch in emitted for t in batch))
        self.assertEqual([(r[3],r[4]) for r in requests if r[1]=='TARGETS'],[('1','A'),('1','B'),('2','B')])

    def test_incompatible_hook_is_reported_before_requesting_pages(self):
        requests,_,failures=self.collect(hook_support=False)
        self.assertIn('Update the server hook',failures[0])
        self.assertFalse(any(r[1]=='TARGETS' for r in requests))


if __name__=='__main__':
    unittest.main()
