import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

from overlay.native_panel import NativePanelRelay
from overlay.settings import load_settings


class NativeRelayTests(unittest.TestCase):
    def setUp(self):
        self.worker = Mock()
        self.worker.submit.return_value = True
        self.socket = Mock()
        factory = patch('overlay.native_panel.socket.socket', return_value=self.socket)
        factory.start()
        self.addCleanup(factory.stop)
        self.relay = NativePanelRelay(self.worker, 'a'*64)
        self.addCleanup(self.relay.close)
        self.relay.link_changed(True, 'Authenticated')
        self.relay.status_received({'ready': True, 'targetingMode': 'MANUAL'})
        self.relay.targets_received([{'name': 'SA-10 Group', 'selected': False}])

    def request(self, **fields):
        request = dict(v=1, token='a'*64, session='client', id=1, kind='poll')
        request.update(fields)
        return json.dumps(request).encode()

    def call(self, **fields):
        return json.loads(self.relay.handle(self.request(**fields), ('127.0.0.1', 50000)))

    def test_dlink_expires_and_is_scoped_to_the_current_slot_and_display(self):
        identity=dict(unit='[EA-18G]1-1',slotId='42',coalition=2,missionGeneration='mission-a')
        status=dict(ready=True,targetingMode='MANUAL',ewDatalink=True,**identity)
        self.relay.status_received(status)
        snapshot=dict(available=True,version=1,scope='FLIGHT',**identity)
        self.relay.dlink_received(snapshot)
        self.assertEqual(self.call(map_visible=True,dlink_scope='FLIGHT')['dlink'],snapshot)
        self.assertEqual(self.call(map_visible=True,dlink_scope='GLOBAL')['dlink'],{})
        self.assertEqual(self.call(map_visible=False,dlink_scope='FLIGHT')['dlink'],{})
        self.relay._dlink_time-=5
        self.assertEqual(self.call(map_visible=True,dlink_scope='FLIGHT')['dlink'],{})
        for key,value in (('missionGeneration','mission-b'),('slotId','43'),('coalition',1)):
            self.relay.status_received(status)
            self.relay.dlink_received(snapshot)
            self.relay.status_received(dict(status,**{key:value}))
            self.relay.dlink_received(snapshot)
            self.assertEqual(self.call(map_visible=True,dlink_scope='FLIGHT')['dlink'],{})
        self.relay.status_received(status)
        self.relay.dlink_received(snapshot)
        self.relay.link_changed(False,'Disconnected')
        self.assertEqual(self.call(map_visible=True,dlink_scope='FLIGHT')['dlink'],{})

    def test_poll_reports_real_state_and_binds_only_loopback(self):
        self.socket.bind.assert_called_once_with(('127.0.0.1', 44324))
        state = self.call()
        self.assertTrue(state['ready'])
        self.assertEqual(state['targets'][0]['name'], 'SA-10 Group')
        self.worker.submit.assert_not_called()

    def test_large_local_responses_are_paced_and_bounded(self):
        self.relay.targets_received([dict(name='Radar '+str(i),displayName='Long label '*15) for i in range(90)])
        raw=self.request(local_frames=1)
        self.socket.recvfrom.side_effect=[(raw,('127.0.0.1',50000)),BlockingIOError()]
        self.relay.poll()
        sent=[c.args[0] for c in self.socket.sendto.call_args_list]
        self.assertEqual(len(sent),4)
        self.assertTrue(all(len(p)<=7000 for p in sent))
        while self.relay._outgoing:
            self.socket.recvfrom.side_effect=BlockingIOError()
            self.relay.poll()
        sent=[c.args[0] for c in self.socket.sendto.call_args_list]
        frames=[json.loads(p) for p in sent]
        self.assertTrue(all(p['kind']=='local_frame' for p in frames))
        payload=''.join(p['body'] for p in sorted(frames,key=lambda p:p['part']))
        self.assertEqual(len(json.loads(payload)['targets']),90)

    def test_continuous_polling_completes_large_replies_and_processes_inputs(self):
        self.relay.targets_received([dict(name='Radar '+str(i),displayName='Long label '*15) for i in range(90)])
        for seq in range(1,9):
            action=dict(kind='set',action='f10_debug',value='OFF') if seq==2 else {}
            raw=self.request(local_frames=1,id=seq,**action)
            self.socket.recvfrom.side_effect=[(raw,('127.0.0.1',50000)),BlockingIOError()]
            self.relay.poll()
        self.worker.submit.assert_called_once_with('f10_debug','OFF')
        frames=[json.loads(c.args[0]) for c in self.socket.sendto.call_args_list]
        first=frames[:frames[0]['total']]
        self.assertEqual({f['id'] for f in first},{1})
        self.assertEqual(len(json.loads(''.join(f['body'] for f in first))['targets']),90)
        self.assertGreater(frames[-1]['id'],1)

    def test_expired_status_is_distinguished_from_link_loss_and_logged_once(self):
        self.relay._state_time-=5
        with self.assertLogs('overlay.native_panel',level='INFO') as captured:
            first=self.call(id=1)
            self.call(id=2)
            self.relay.status_received(dict(ready=True,targetingMode='MANUAL'))
            recovered=self.call(id=3)
        self.assertFalse(first['ready'])
        self.assertTrue(self.relay.connected)
        self.assertTrue(recovered['ready'])
        self.assertEqual(len(captured.output),2)
        self.assertIn('transport remains connected',captured.output[0])
        self.assertIn('without a transport reconnect',captured.output[1])

    def test_esm_history_selection_and_completion_only_accept_current_reported_ids(self):
        self.relay.status_received(dict(ready=True,targetingMode='MANUAL',esmSettingsVersion=4,
            esmSettingsTransportVersion=4,esm=dict(events=[[1,110,'REACQUIRED','T7','Radar',0,0,0]],
                tdoaSlots=[dict(kind='OWN',requestId='R9')],options=[])))
        self.assertTrue(self.call(id=1,kind='set',action='esm_focus',value='T7')['accepted'])
        self.assertFalse(self.call(id=2,kind='set',action='esm_focus',value='T8')['accepted'])
        self.assertTrue(self.call(id=3,kind='set',action='esm_tdoa_finish',value='R9:RELEASE')['accepted'])
        self.assertFalse(self.call(id=4,kind='set',action='esm_tdoa_finish',value='R8:RELEASE')['accepted'])
        self.assertFalse(self.call(id=5,kind='set',action='esm_tdoa_auto',value='R9:INVALID')['accepted'])

    def test_jet_pilot_identity_comes_from_server_status_not_widget_request(self):
        self.relay.status_received(dict(ready=True,unit='Hornet',player='Pilot Alpha',waypointExport=True))
        reply=self.call(kind='jet_send',value=['SA-10 Group'],waypoint_start=51,player='Forged pilot')
        self.assertTrue(reply['accepted'])
        with patch.object(self.relay.jet,'_launch'):
            self.relay.jet.snapshot('SA-10 Group',dict(ok=True,name='SA-10 Group',unit='Hornet',unitId=123,
                latitude=40,longitude=44,elevationFt=100,rangeNm=50))
        self.assertEqual(self.relay.jet.records[0]['playerName'],'Pilot Alpha')

    def test_gui_health_is_reported_separately_from_server_connection(self):
        with self.assertLogs("overlay.native_panel", level="INFO") as output:
            self.call(ui_ready=False, ui_error='Invalid bounds')
            self.call(id=2, ui_ready=False, ui_error='Invalid bounds')
            self.call(id=3, ui_ready=True, ui_error='')
        text = "\n".join(output.output)
        self.assertEqual(text.count('GUI creation failed: Invalid bounds'), 1)
        self.assertIn('GUI ready; in DCS press Ctrl+Shift+J', text)

    def test_unauthenticated_and_malformed_requests_do_nothing(self):
        for raw in (b'bad json', b'[]', self.request(token='wrong'), self.request(token='\u2603'),
                    self.request(id=True), self.request(id=-1), self.request(session=[]),
                    self.request(kind='lua'), b'x'*4097):
            self.assertIsNone(self.relay.handle(raw, ('127.0.0.1', 50000)))
        self.assertIsNone(self.relay.handle(self.request(), ('192.0.2.1', 50000)))
        self.worker.submit.assert_not_called()

    def test_duplicate_and_out_of_order_commands_are_not_replayed(self):
        self.assertTrue(self.call(id=2, kind='set', action='xmit', value='ON')['accepted'])
        self.assertFalse(self.call(id=2, kind='set', action='xmit', value='ON')['accepted'])
        self.assertFalse(self.call(id=1, kind='set', action='xmit', value='ON')['accepted'])
        self.worker.submit.assert_called_once_with('xmit', 'ON')

    def test_invalid_actions_and_unknown_targets_are_rejected(self):
        for i, (action, value) in enumerate((('lua', 'os.execute()'), ('xmit','BAD'),
                                            ('target','unseen'), ('xmit', [])), 1):
            self.assertFalse(self.call(id=i, kind='set', action=action, value=value)['accepted'])
        self.worker.submit.assert_not_called()

    def test_esm_requires_capabilities_and_accepts_only_current_request(self):
        self.assertFalse(self.call(kind='set',action='esm_task',value='FOCUS')['accepted'])
        self.relay.status_received(dict(ready=True,targetingMode='MANUAL',esmSettingsVersion=4,
            esmSettingsTransportVersion=4,esm=dict(incoming=dict(id='R7'))))
        self.assertTrue(self.call(id=2,kind='set',action='esm_task',value='FOCUS')['accepted'])
        self.assertFalse(self.call(id=3,kind='set',action='esm_accept',value='R6')['accepted'])
        self.assertTrue(self.call(id=4,kind='set',action='esm_accept',value='R7')['accepted'])
        self.assertFalse(self.call(id=5,kind='set',action='esm_share',value='GLOBAL')['accepted'])
        self.assertEqual(self.worker.submit.call_count,2)

    def test_pod_settings_require_matching_capabilities_and_current_pod(self):
        status = dict(ready=True, targetingMode='MANUAL', commandContext='current',
                      loadoutSource='MANUAL', jammingVersion=1, jammingTransportVersion=1,
                      jammingPods=[dict(id='P3', type='ALQ99_HIGH', mode='BARRAGE'),
                                   dict(id='P9', type='ALQ249_MID', mode='DECEPTION', role='PROTECT')])
        self.assertFalse(self.call(kind='set', action='pod_mode', value='P3:DECEPTION')['accepted'])
        self.relay.status_received(status)
        cases = [('pod_mode', 'P3:DECEPTION', True), ('pod_band', 'P3:X', True),
                 ('pod_band', 'P3:VHF_UHF', False), ('pod_band', 'P9:KU', False),
                 ('pod_power', 'P3:HIGH', True), ('pod_power', 'P9:HIGH', False),
                 ('pod_role', 'P3:PROTECT', False), ('pod_role', 'P9:PROTECT', True),
                 ('pod_type', 'P3:ALQ99_LOW', True), ('pod_type', 'P9:ALQ99_LOW', False),
                 ('pod_mode', 'P6:DECEPTION', False), ('pod_band', 'P3:X:KU', False),
                 ('pod_mode', 'P3:INVALID', False), ('pod_mode', 'P9:BARRAGE', False)]
        for sequence, (action, value, expected) in enumerate(cases, 2):
            self.assertEqual(self.call(id=sequence, kind='set', action=action, value=value)['accepted'],
                             expected, (action, value))
        self.worker.submit.assert_any_call('pod_mode', 'P3:DECEPTION')
        self.relay.status_received(dict(status, loadoutSource='LIVE'))
        self.assertFalse(self.call(id=20, kind='set', action='pod_type', value='P3:ALQ99_LOW')['accepted'])
        # A rearm or a hook/adapter mismatch invalidates the previously displayed controls.
        self.relay.status_received(dict(status, jammingPods=[]))
        self.assertFalse(self.call(id=21, kind='set', action='pod_power', value='P3:LOW')['accepted'])
        self.relay.status_received(dict(status, jammingTransportVersion=0))
        self.assertFalse(self.call(id=22, kind='set', action='pod_mode', value='P3:BARRAGE')['accepted'])
        self.relay.status_received(status)
        self.relay._state_time -= 5
        self.assertFalse(self.call(id=23, kind='set', action='pod_mode', value='P3:BARRAGE')['accepted'])

    def test_channel_selection_is_bound_to_current_pod_track_and_capabilities(self):
        status=dict(ready=True,targetingMode='MANUAL',podAssignmentVersion=1,podAssignmentTransportVersion=1,
            jammingPods=[dict(id='P3',role='ATTACK',mode='BARRAGE',band='X',capacity=2,channels=[['T11']]),
                         dict(id='P9',role='PROTECT',mode='DECEPTION',band='X',capacity=2,channels=[])])
        self.relay.status_received(status)
        self.relay.targets_received([dict(name='Hawk',band='X',jamSupported=True,
            track=dict(id='T13',state='FRESH',quality=4,age=0))])
        cases=[('P3:2:T13',True),('P3:2:NONE',True),('P3:2:T11',False),('P9:1:T13',False),
               ('P3:3:T13',False),('P6:1:T13',False),('P3:2:T999',False),('P3:2:T13:EXTRA',False)]
        for sequence,(value,expected) in enumerate(cases,1):
            self.assertEqual(self.call(id=sequence,kind='set',action='pod_target',value=value)['accepted'],expected,value)
        self.relay.status_received(dict(status,podAssignmentTransportVersion=0))
        self.assertFalse(self.call(id=20,kind='set',action='pod_target',value='P3:2:T13')['accepted'])

    def test_only_known_manual_targets_can_be_toggled(self):
        self.assertTrue(self.call(kind='set', action='target', value='SA-10 Group')['accepted'])
        self.relay.status_received({'ready': True, 'targetingMode': 'AUTO'})
        self.assertFalse(self.call(id=2, kind='set', action='target', value='SA-10 Group')['accepted'])
        self.worker.submit.assert_called_once_with('target', 'SA-10 Group')

    def test_manual_targeting_is_requested_once_and_reapplied_after_reset_or_slot_change(self):
        auto=dict(ready=True,unit='Alpha',player='Pilot Alpha',targetingMode='AUTO')
        self.relay.status_received(auto)
        self.relay.status_received(auto)
        self.worker.submit.assert_called_once_with('targeting','MANUAL')
        self.relay.status_received({**auto,'targetingMode':'MANUAL'})
        self.relay.status_received(auto)
        self.assertEqual(self.worker.submit.call_count,2)
        self.relay.status_received({**auto,'unit':'Bravo'})
        self.assertEqual(self.worker.submit.call_count,3)
        self.relay.link_changed(False,'Disconnected')
        self.relay.status_received(auto)
        self.assertEqual(self.worker.submit.call_count,3)

    def test_auto_selection_and_transmit_before_manual_confirmation_are_rejected(self):
        self.relay.status_received(dict(ready=True,unit='Alpha',targetingMode='AUTO'))
        self.worker.submit.reset_mock()
        self.assertFalse(self.call(kind='set',action='targeting',value='AUTO')['accepted'])
        self.assertFalse(self.call(id=2,kind='set',action='xmit',value='ON')['accepted'])
        self.worker.submit.assert_not_called()
        self.assertTrue(self.call(id=3,kind='set',action='xmit',value='OFF')['accepted'])

    def test_stale_slot_or_disconnected_link_disables_commands(self):
        for i, condition in enumerate(('stale', 'slot', 'offline'), 1):
            self.relay.status_received({'ready': True})
            if condition == 'stale':
                self.relay._state_time = time.monotonic()-5
            elif condition == 'slot':
                self.relay.status_received({'ready': False})
            else:
                self.relay.link_changed(False, 'Disconnected')
            self.assertFalse(self.call(id=i, kind='set', action='xmit', value='ON')['accepted'])
        self.worker.submit.assert_not_called()

    def test_queue_full_rejects_command_without_retry(self):
        self.worker.submit.return_value = False
        self.assertFalse(self.call(kind='set', action='xmit', value='ON')['accepted'])
        self.call(kind='set', action='xmit', value='ON')
        self.worker.submit.assert_called_once()

    def test_old_connection_profile_is_rejected_without_creating_credentials(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as directory:
            config = Path(directory) / 'connection.json'
            config.write_text(json.dumps({'host': '127.0.0.1'}))
            with self.assertRaisesRegex(ValueError, 'Select the DCS session profile'):
                load_settings(config)
            self.assertEqual(list(Path(directory).iterdir()), [config])

    def test_map_polling_is_requested_only_while_visible_and_expires(self):
        self.call(map_visible=True)
        self.worker.set_map_enabled.assert_called_with(True)
        self.relay._map_wanted_at=time.monotonic()-2
        self.socket.recvfrom.side_effect=BlockingIOError
        self.relay.poll()
        self.worker.set_map_enabled.assert_called_with(False)

    def test_map_cache_expires_and_is_cleared_on_slot_change(self):
        self.relay.status_received({'ready':True,'unit':'Alpha'})
        self.relay.map_received({'available':True,'unit':'Alpha','ownship':{'northM':0,'eastM':0},'contacts':[]})
        self.assertTrue(self.call()['map']['available'])
        self.relay._map_time=time.monotonic()-5
        self.assertFalse(self.call()['map']['available'])
        self.relay.map_received({'available':True,'unit':'Alpha','ownship':{},'contacts':[]})
        self.relay.status_received({'ready':True,'unit':'Bravo'})
        self.assertFalse(self.call()['map']['available'])
        self.relay.map_received({'available':True,'unit':'Alpha','ownship':{},'contacts':[]})
        self.assertFalse(self.call()['map']['available'])

    def test_esm_snapshots_reject_delayed_slot_mission_and_coalition_replies(self):
        identity = dict(unit='Alpha', slotId='42', coalition=2, missionGeneration='mission-a')
        self.relay.status_received(dict(ready=True, **identity))
        snapshot = dict(available=True, version=2, trackVersion=1, contacts=[], **identity)
        self.relay.map_received(snapshot)
        self.assertTrue(self.call()['map']['available'])
        for field, value in (('slotId','43'), ('coalition',1), ('missionGeneration','mission-b')):
            self.relay.map_received(dict(snapshot, **{field:value}))
            self.assertFalse(self.call()['map']['available'])
            self.relay.map_received(snapshot)
            self.assertTrue(self.call()['map']['available'])

    def test_unsupported_map_message_does_not_expire_into_a_false_waiting_state(self):
        self.relay.map_received({'available':False,'unsupported':True,'message':'Update server mission adapter'})
        self.relay._map_time=time.monotonic()-10
        self.assertEqual(self.call()['map']['message'],'Update server mission adapter')

    def test_transmitter_pages_do_not_replace_hsd_and_expire_on_slot_change(self):
        self.relay.status_received({'ready':True,'unit':'Alpha'})
        self.relay.map_received({'available':True,'unit':'Alpha','page':0,'contacts':[]})
        self.relay.map_received({'available':True,'unit':'Alpha','page':2,'contacts':[{'name':'Site'}]})
        result=self.call(map_visible=True,map_page=2)
        self.worker.set_map_page.assert_called_with(2,"ALL")
        self.assertTrue(result['map']['available'])
        self.assertEqual(result['locations']['contacts'][0]['name'],'Site')
        self.assertFalse(self.call(map_page=1)['locations']['available'])
        self.assertFalse(self.call(map_page=2,map_filter='SEA')['locations']['available'])
        self.relay._locations_time=time.monotonic()-5
        self.assertFalse(self.call(map_page=2)['locations']['available'])
        self.relay.status_received({'ready':True,'unit':'Bravo'})
        self.assertFalse(self.call(map_page=2)['locations']['available'])
