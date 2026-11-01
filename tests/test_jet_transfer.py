import json
import time
import unittest
from unittest.mock import Mock, patch

from overlay.jet_transfer import JetTransfer


class JetTransferTests(unittest.TestCase):
    def setUp(self):
        self.worker = Mock()
        self.worker.submit.return_value = True
        self.jet = JetTransfer(self.worker, 'a'*64)
        self.jet._probe_status = Mock()

    def snapshot(self, name='Site', **extra):
        result = dict(ok=True, name=name, displayName='SA-10', unit='Hornet', unitId=123,
                      latitude=-12.9999999, longitude=-145.5, elevationFt=123, rangeNm=30)
        result.update(extra)
        return result

    def test_batch_revalidates_each_emitter_and_assigns_slots_without_jammer_commands(self):
        self.assertTrue(self.jet.start(['Site','Second'], 51, 'Hornet', 100))
        with patch.object(self.jet, '_launch') as launch:
            self.jet.snapshot('Site', self.snapshot())
            launch.assert_not_called()
            self.jet.snapshot('Second', self.snapshot('Second', displayName='SA-6'))
            launch.assert_called_once()
        self.assertEqual([(p['slot'],p['label']) for p in self.jet.records], [(51,'SA10'),(52,'SA6')])
        self.assertEqual([p['unitName'] for p in self.jet.records],['Hornet','Hornet'])
        self.assertEqual(self.worker.submit.call_args_list[0].args, ('waypoint','Site'))
        self.assertEqual(self.worker.submit.call_args_list[1].args, ('waypoint','Second'))

    def test_unknown_disappeared_out_of_range_and_changed_aircraft_abort(self):
        for change in [dict(ok=False),dict(unit='Other'),dict(unitId=None),dict(latitude=float('nan')),
                       dict(longitude=181),dict(rangeNm=101),dict(elevationFt=-5)]:
            with self.subTest(change=change):
                self.assertTrue(self.jet.start(['Site'],51,'Hornet',80))
                with patch.object(self.jet,'_launch') as launch:
                    self.jet.snapshot('Site',self.snapshot(**change))
                    launch.assert_not_called()
                self.assertFalse(self.jet.busy)

    def test_display_range_does_not_reject_fresh_position_at_60_nm_boundary(self):
        self.assertTrue(self.jet.start(['Site'],51,'Hornet',60))
        with patch.object(self.jet,'_launch') as launch:
            self.jet.snapshot('Site',self.snapshot(rangeNm=60.04))
            launch.assert_called_once()
        self.assertEqual(self.jet.records[0]['slot'],51)

    def test_hidden_selected_contact_can_transfer_within_server_limit(self):
        self.assertTrue(self.jet.start(['Site'],51,'Hornet',20))
        with patch.object(self.jet,'_launch') as launch:
            self.jet.snapshot('Site',self.snapshot(rangeNm=100))
            launch.assert_called_once()

    def test_whole_valued_lua_aircraft_id_is_normalized(self):
        self.assertTrue(self.jet.start(['Site'],51,'Hornet',100))
        with patch.object(self.jet,'_launch') as launch:
            self.jet.snapshot('Site',self.snapshot(unitId=123.0))
            launch.assert_called_once()
        self.assertIs(type(self.jet.records[0]['unitId']),int)

    def test_dcs_numeric_string_aircraft_ids_are_normalized(self):
        for value in ('123','123.0','000123'):
            with self.subTest(value=value):
                self.assertTrue(self.jet.start(['Site'],51,'Hornet',100))
                with patch.object(self.jet,'_launch') as launch:
                    self.jet.snapshot('Site',self.snapshot(unitId=value))
                    launch.assert_called_once()
                self.assertEqual(self.jet.records[0]['unitId'],123)
                self.jet.cancel()

    def test_invalid_fields_have_specific_error_messages(self):
        for change,expected in [({'rangeNm':100.01},'100 NM transfer limit'),
                                ({'rangeNm':None},'range missing or invalid'),
                                ({'elevationFt':-3},'elevation -3 FT MSL'),
                                ({'unitId':123.5},'Aircraft ID'),
                                ({'unitId':True},'Aircraft ID'),
                                ({'unitId':'123.5'},'Aircraft ID'),
                                ({'unitId':'not-an-id'},'Aircraft ID'),
                                ({'latitude':None},'latitude missing or invalid')]:
            with self.subTest(change=change):
                self.assertTrue(self.jet.start(['Site'],51,'Hornet',60))
                with patch.object(self.jet,'_launch') as launch:
                    self.jet.snapshot('Site',self.snapshot(**change))
                    launch.assert_not_called()
                self.assertFalse(self.jet.busy)
                self.assertIn(expected,self.jet.message)
                self.assertNotIn('outside transfer limits',self.jet.message)

    def test_capacity_duplicates_and_non_string_selection_are_rejected(self):
        for names,start in [(['A'],59),(['A','B'],58),([str(i) for i in range(9)],51),(['A','A'],51),([{}],51),([],51),(['A'],True),(['A'],50)]:
            self.assertFalse(self.jet.start(names,start,'Hornet',100))
        self.worker.submit.assert_not_called()

    def test_final_allowed_waypoint_is_58(self):
        self.assertTrue(self.jet.start(['Site'],58,'Hornet',100))
        with patch.object(self.jet,'_launch'):
            self.jet.snapshot('Site',self.snapshot())
        self.assertEqual(self.jet.records[0]['slot'],58)

    def test_status_probe_contains_no_waypoint_write_request(self):
        udp=Mock()
        with patch('overlay.jet_transfer.socket.socket',return_value=udp), \
             patch('overlay.jet_transfer.threading.Thread') as thread:
            JetTransfer._probe_status(self.jet)
            check_export=thread.call_args.kwargs['target']
        connection=Mock()
        connection.__enter__=Mock(return_value=connection)
        connection.__exit__=Mock(return_value=False)
        with patch('overlay.jet_transfer.socket.create_connection',return_value=connection) as connect:
            check_export()
        connect.assert_called_once_with(('127.0.0.1',44327),timeout=1)
        packet=json.loads(connection.sendall.call_args.args[0])
        self.assertEqual(packet['kind'],'status')
        self.assertNotIn('points',packet)

    def test_startup_status_requires_authenticated_export_reply(self):
        self.assertFalse(self.jet.state()['available'])
        self.assertNotIn('ready',self.jet.state()['message'].lower())
        self.jet._socket=Mock()
        self.jet._probe_nonce='c'*32
        self.jet._socket.recvfrom.side_effect=[
            (json.dumps(dict(token='wrong',probe='c'*32,available=True)).encode(),('127.0.0.1',1)),
            BlockingIOError]
        self.jet.poll(True,'Hornet')
        self.assertFalse(self.jet.state()['available'])
        self.jet._socket.recvfrom.side_effect=[
            (json.dumps(dict(token='a'*64,probe='c'*32,available=True,identityMode='unit-or-pilot-runtime',message='Waypoint export connected')).encode(),('127.0.0.1',1)),
            BlockingIOError]
        self.jet.poll(True,'Hornet')
        self.assertTrue(self.jet.state()['available'])
        self.assertEqual(self.jet.state()['message'],'Waypoint export connected')
        self.jet._health_time=time.monotonic()-9
        self.assertFalse(self.jet.state()['available'])

    def test_old_export_component_requires_client_update(self):
        self.jet._socket=Mock()
        self.jet._probe_nonce='c'*32
        self.jet._health_time=time.monotonic()
        self.jet._socket.recvfrom.side_effect=[
            (json.dumps(dict(token='a'*64,probe='c'*32,available=True,message='Waypoint export connected')).encode(),('127.0.0.1',1)),
            BlockingIOError]
        self.jet.poll(True,'Hornet')
        self.assertFalse(self.jet.state()['available'])
        self.assertIn('outdated',self.jet.state()['message'])
        self.assertIn('restart DCS',self.jet.state()['message'])

    def test_authenticated_pilot_is_forwarded_and_pilot_change_cancels_gathering(self):
        self.assertTrue(self.jet.start(['Site','Second'],51,'Hornet',100,'Pilot Alpha'))
        self.jet.snapshot('Site',self.snapshot())
        self.assertEqual(self.jet.records[0]['playerName'],'Pilot Alpha')
        self.jet.poll(True,'Hornet','Pilot Alpha')
        self.assertTrue(self.jet.busy)
        self.jet.poll(True,'Hornet','Pilot Bravo')
        self.assertFalse(self.jet.busy)
        with patch.object(self.jet,'_launch') as launch:
            self.jet.snapshot('Second',self.snapshot('Second'))
            launch.assert_not_called()

    def test_invalid_pilot_metadata_cannot_start_transfer(self):
        for player in ('',False,123,'x'*257):
            with self.subTest(player=player):
                self.assertFalse(self.jet.start(['Site'],51,'Hornet',100,player))
        self.worker.submit.assert_not_called()

    def test_cancel_and_late_snapshot_never_launch(self):
        self.jet.start(['Site'],51,'Hornet',100)
        self.jet.cancel()
        with patch.object(self.jet,'_launch') as launch:
            self.jet.snapshot('Site',self.snapshot())
            launch.assert_not_called()

    def test_gathered_coordinates_cannot_expire_into_upload(self):
        self.jet.start(['Site','Second'],51,'Hornet',100)
        self.jet.snapshot('Site',self.snapshot())
        self.jet._gathered_at=time.monotonic()-5
        with patch.object(self.jet,'_launch') as launch:
            self.jet.snapshot('Second',self.snapshot('Second'))
            launch.assert_not_called()
        self.assertIn('expired',self.jet.message)

    def test_bundled_export_submission_is_local_json_data(self):
        self.jet.start(['Site'],51,'Hornet',100)
        udp=Mock()
        with patch('overlay.jet_transfer.socket.socket',return_value=udp), \
             patch('overlay.jet_transfer.threading.Thread') as thread:
            self.jet.snapshot('Site',self.snapshot())
            upload=thread.call_args.kwargs['target']
        connection=Mock()
        connection.__enter__=Mock(return_value=connection)
        connection.__exit__=Mock(return_value=False)
        with patch('overlay.jet_transfer.socket.create_connection',return_value=connection) as connect:
            upload()
        connect.assert_called_once_with(('127.0.0.1',44327),timeout=1)
        packet=connection.sendall.call_args.args[0]
        self.assertTrue(packet.endswith(b'\n'))
        payload=json.loads(packet)
        self.assertEqual(payload['points'][0]['label'],'SA10')
        self.assertEqual(payload['points'][0]['slot'],51)
        self.assertEqual(payload['token'],'a'*64)
        udp.bind.assert_called_once_with(('127.0.0.1',44325))

    def test_untrusted_progress_and_wrong_jobs_are_ignored(self):
        self.jet.start(['Site'],51,'Hornet',100)
        self.jet._socket=Mock()
        self.jet._socket.recvfrom.side_effect=[
            (json.dumps(dict(token='wrong',job=self.jet._job,done=True)).encode(),('127.0.0.1',1)),
            (json.dumps(dict(token='a'*64,job='old',done=True)).encode(),('127.0.0.1',1)),
            BlockingIOError]
        self.jet.poll(True,'Hornet')
        self.assertTrue(self.jet.busy)

    def test_lost_slot_sends_stop_and_never_reports_verified(self):
        self.jet.start(['Site'],51,'Hornet',100)
        self.jet._socket=Mock()
        self.jet._socket.recvfrom.side_effect=BlockingIOError
        self.jet._phase='upload'
        self.jet.poll(True,'Other')
        self.assertFalse(self.jet.busy)
        control=json.loads(self.jet._socket.sendto.call_args.args[0])
        self.assertFalse(control['active'])
        self.assertIn('partly',self.jet.message)
