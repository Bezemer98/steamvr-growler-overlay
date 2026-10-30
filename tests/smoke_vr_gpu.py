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
host._send_mouse(40, 25, QEvent.Type.MouseButtonPress)
host._send_mouse(40, 25, QEvent.Type.MouseButtonRelease)
assert clicked == [True], clicked
host._send_wheel(200, 80, -120)
app.processEvents()
assert scroll.verticalScrollBar().value() > 0
panel.close()
print("PASS: Qt mouse press/release clicks the button and wheel scrolls the panel")
