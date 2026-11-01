"""Real Qt threads, local UDP and command/state round trip, without a GUI window.

The remote server is simulated; its actual TLS path has separate regression
tests. Native DCS widget rendering/VR hit-testing require the headset PC.
"""
import json
import socket
import sys
import time
from unittest.mock import patch

from PySide6.QtCore import QCoreApplication, QTimer
from overlay.native_panel import NativePanelRelay
from overlay.worker import NetworkWorker
from overlay.protocol import BridgeError

old_server='--old-server' in sys.argv
filtered='--filter' in sys.argv
coordinates='--coordinates' in sys.argv or filtered
jet='--jet' in sys.argv


class Remote:
    xmit = False
    commands = []
    map_attempts = 0

    def __init__(self, **kwargs): pass
    def connect(self): pass
    def close(self): pass
    def request(self, kind, action='', value=''):
        if kind == 'SET':
            self.commands.append((action, value))
            if action=='waypoint':
                return {'ok':True,'unit':'[EA-18G] Smoke','unitId':123,'name':value,'displayName':'SA-10',
                        'latitude':40.1,'longitude':44.2,'elevationFt':100,'rangeNm':30}
            Remote.xmit = value == 'ON'
            return {'ok': True, 'message': 'Applied'}
        if kind == 'STATUS':
            return {'ready': True, 'xmit': self.xmit,'unit':'[EA-18G] Smoke','transmitterLocations':coordinates,'transmitterFilters':filtered,'waypointExport':jet}
        if kind=='MAP':
            Remote.map_attempts+=1
            if old_server: raise BridgeError('Unsupported request')
            if Remote.map_attempts==1: raise BridgeError('Map temporarily unavailable')
            return {'available':True,'page':int(value) if action.startswith('PAGE') else 0,'filter':action[5:] if action.startswith('PAGE_') else 'ALL','unit':'[EA-18G] Smoke','ownship':{'northM':0,'eastM':0},'contacts':[]}
        return [{'name':'Site','selected':False}] if jet else []


app = QCoreApplication([])
worker = NetworkWorker({'host':'127.0.0.1', 'token':'b'*32})
relay = NativePanelRelay(worker, 'a'*64, port=0)
worker.link_changed.connect(relay.link_changed)
worker.status_received.connect(relay.status_received)
worker.targets_received.connect(relay.targets_received)
worker.command_finished.connect(relay.command_finished)
worker.map_received.connect(relay.map_received)
worker.waypoint_received.connect(relay.waypoint_received)
if jet:
    def staged_upload():
        relay.jet.fail('TEST: coordinate batch staged')
    relay.jet._launch=staged_upload
client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
client.setblocking(False)
endpoint = relay._socket.getsockname()
start = time.monotonic()
sequence = 0
sent = False
success = False


def tick():
    global sequence, sent, success
    relay.poll()
    sequence += 1
    kind = 'poll'
    if relay.status.get('ready') and (not jet or relay.targets) and not sent:
        kind, sent = ('jet_send' if jet else 'set'), True
    client.sendto(json.dumps({'v':1,'token':'a'*64,'session':'smoke','id':sequence,
                             'kind':kind,'action':'xmit','value':['Site'] if jet else 'ON','waypoint_start':51,'map_visible':not jet,'map_page':2 if coordinates else 0,'map_filter':'EWR' if filtered else 'ALL'}).encode(), endpoint)
    for _ in range(16):
        try:
            raw, address = client.recvfrom(60000)
        except BlockingIOError:
            break
        response = json.loads(raw)
        map_ok=(old_server and time.monotonic()-start>=1.5 and Remote.map_attempts==1 and response.get('map',{}).get('available') is False) or (
            not old_server and response.get('locations' if coordinates else 'map',{}).get('available') is True)
        if (jet and response.get('jet',{}).get('message')=='TEST: coordinate batch staged') or (not jet and response.get('status', {}).get('xmit') is True and map_ok):
            success = True
            app.quit()
    if time.monotonic()-start > 4:
        app.quit()


timer = QTimer()
timer.timeout.connect(tick)
timer.start(25)
try:
    with patch('overlay.worker.BridgeClient', Remote):
        worker.start()
        app.exec()
        worker.stop()
    assert success, 'Native relay did not return the applied server state'
    assert Remote.commands == ([('waypoint','Site')] if jet else [('xmit', 'ON')]), Remote.commands
    if jet:
        assert relay.jet.records[0]['label']=='SA10'
        assert relay.jet.records[0]['slot']==51
    assert 'PySide6.QtWidgets' not in sys.modules, 'Windowless relay loaded desktop widgets'
    assert 'overlay.vr_mouse' not in sys.modules, 'Windowless relay loaded Windows mouse capture'
    assert jet or (Remote.map_attempts==1 if old_server else Remote.map_attempts>=2)
    print('PASS: real Qt/UDP controls with ' + ('unsupported MAP disabled after one probe' if old_server else
          'paged coordinates round trip' if coordinates else 'tactical map round trip and temporary failure recovery') + '; no mouse capture')
finally:
    worker.stop()
    relay.close()
    client.close()
