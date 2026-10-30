"""Optional real Qt/OpenGL and Windows-hook smoke test; no headset required."""
import ctypes
from types import SimpleNamespace
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage, QColor
from overlay.gl_texture import OverlayTexture
from overlay.vr_mouse import PhysicalMouse
from overlay.vr_overlay import SteamVrOverlay
from PySide6.QtCore import QEvent, Qt
from PySide6.QtWidgets import QWidget, QPushButton, QScrollArea
from PySide6.QtWidgets import QLabel
from overlay.vr_pose import placement_settings, kneeboard_transform
from pathlib import Path
import tempfile
import json


app = QApplication([])
renderer = OverlayTexture()
submissions = []
api = SimpleNamespace(setOverlayTexture=lambda handle, texture: submissions.append(texture.handle))
vr = SimpleNamespace(Texture_t=SimpleNamespace, TextureType_OpenGL=1, ColorSpace_Gamma=1)
try:
    image = QImage(32, 16, QImage.Format.Format_RGBA8888)
    image.fill(QColor("#123456"))
    renderer.submit(image, api, 7, vr)
    original_id = renderer.texture
    image.fill(QColor("#654321"))
    renderer.submit(image, api, 7, vr)
    assert renderer.texture == original_id
    assert renderer.size == (32, 16)
    assert len(submissions) == 2
    assert renderer.context.makeCurrent(renderer.surface)
    try:
        gl = renderer.gl
        gl.glBindTexture(gl.GL_TEXTURE_2D, renderer.texture)
        pixels = bytes(gl.glGetTexImage(gl.GL_TEXTURE_2D, 0, gl.GL_RGBA, gl.GL_UNSIGNED_BYTE))
        assert pixels[:4] == bytes([0x65, 0x43, 0x21, 255]), pixels[:4]
        assert gl.glGetError() == gl.GL_NO_ERROR
        version = gl.glGetString(gl.GL_VERSION).decode()
    finally:
        renderer.context.doneCurrent()
    print("PASS: real Qt/OpenGL texture reused and updated; pixel readback correct; OpenGL " + version)
finally:
    renderer.close()

mouse = PhysicalMouse()
try:
    mouse.focus(False)
    assert not mouse.active
    print("PASS: Windows physical mouse hook installed in inactive mode")
finally:
    mouse.close()
    assert mouse._hook is None
    print("PASS: physical mouse hook removed cleanly")

panel = QWidget()
panel.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
panel.resize(400, 240)
button = QPushButton("Test", panel)
button.setGeometry(10, 10, 100, 40)
clicked = []
button.clicked.connect(lambda: clicked.append(True))
scroll = QScrollArea(panel)
scroll.setGeometry(150, 10, 200, 200)
content = QWidget()
content.resize(160, 1000)
scroll.setWidget(content)
panel.show()
app.processEvents()
host = object.__new__(SteamVrOverlay)
host.panel = panel
host._pressed_target = None
host._mouse_pressed = False
host._manipulation = None
host._route_pointer(40, 25, QEvent.Type.MouseButtonPress)
host._route_pointer(40, 25, QEvent.Type.MouseButtonRelease)
assert clicked == [True], clicked
host._route_wheel(200, 80, -120)
app.processEvents()
assert scroll.verticalScrollBar().value() > 0
print("PASS: Qt mouse press/release clicks the button and wheel scrolls the panel")

header = QLabel("Drag to move", panel)
header.setProperty("vrPlacementRole", "move")
header.setGeometry(0, 0, 400, 35)
header.show()
grip = QLabel("Resize", panel)
grip.setProperty("vrPlacementRole", "resize")
grip.setGeometry(280, 210, 120, 30)
grip.show()
host.settings = placement_settings()
host._default_settings = dict(host.settings)
host._anchor_head = [[1,0,0,0],[0,1,0,1.2],[0,0,1,0]]
host._pose = kneeboard_transform(host._anchor_head, host.settings)
host._manipulation = None
host._origin = 1
host._anchored = True
host.openvr = SimpleNamespace(HmdMatrix34_t=lambda: SimpleNamespace(m=[[0.0]*4 for _ in range(3)]))
transforms = []
host.handle = 7
host.overlay_api = SimpleNamespace(setOverlayTransformAbsolute=lambda h,o,m: transforms.append(m),
                                  setOverlayWidthInMeters=lambda h,w: None)
with tempfile.TemporaryDirectory(dir=Path.cwd()) as folder:
    host._layout_file = Path(folder)/"test.vr.local.json"
    host._route_pointer(40,20,QEvent.Type.MouseButtonPress)
    host._route_pointer(130,90,QEvent.Type.MouseMove)
    host._route_pointer(130,90,QEvent.Type.MouseButtonRelease)
    assert host.settings['right_m'] > .25
    host._route_pointer(330,225,QEvent.Type.MouseButtonPress)
    host._route_pointer(390,239,QEvent.Type.MouseButtonRelease)
    assert host.settings['width_m'] > .38
    saved=json.loads(host._layout_file.read_text())
    assert saved['placement']==host.settings
    assert clicked==[True], 'Moving/resizing must not click a jammer button'
    assert transforms
panel.close()
print("PASS: real Qt header/corner hit-testing moves and scales the VR board, saves layout, and sends no control clicks")
