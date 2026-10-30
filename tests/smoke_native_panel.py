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


class Remote:
    xmit = False
    commands = []

    def __init__(self, **kwargs): pass
    def connect(self): pass
    def close(self): pass
    def request(self, kind, action='', value=''):
        if kind == 'SET':
            self.commands.append((action, value))
            Remote.xmit = value == 'ON'
            return {'ok': True, 'message': 'Applied'}
        if kind == 'STATUS':
            return {'ready': True, 'xmit': self.xmit}
        return []


app = QCoreApplication([])
worker = NetworkWorker({'host':'127.0.0.1', 'token':'b'*32})
relay = NativePanelRelay(worker, 'a'*64, port=0)
worker.link_changed.connect(relay.link_changed)
worker.status_received.connect(relay.status_received)
worker.targets_received.connect(relay.targets_received)
worker.command_finished.connect(relay.command_finished)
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
    if relay.status.get('ready') and not sent:
        kind, sent = 'set', True
    client.sendto(json.dumps({'v':1,'token':'a'*64,'session':'smoke','id':sequence,
                             'kind':kind,'action':'xmit','value':'ON'}).encode(), endpoint)
    for _ in range(16):
        try:
            raw, address = client.recvfrom(60000)
        except BlockingIOError:
            break
        response = json.loads(raw)
        if response.get('status', {}).get('xmit') is True:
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
    assert Remote.commands == [('xmit', 'ON')], Remote.commands
    assert 'PySide6.QtWidgets' not in sys.modules, 'Windowless relay loaded desktop widgets'
    assert 'overlay.vr_mouse' not in sys.modules, 'Windowless relay loaded Windows mouse capture'
    print('PASS: real Qt worker/signals + UDP command/state round trip; no desktop widgets or mouse capture')
finally:
    worker.stop()
    relay.close()
    client.close()
