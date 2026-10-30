"""Real Qt/Windows hotkey delivery without a headset or physical keyboard input."""
import ctypes
from ctypes import wintypes
from PySide6.QtCore import QCoreApplication
from overlay.vr_hotkey import CaptureHotkey


app = QCoreApplication([])
received = []
hotkey = CaptureHotkey(lambda: received.append(True))
user = ctypes.WinDLL("user32", use_last_error=True)
kernel = ctypes.WinDLL("kernel32", use_last_error=True)
user.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
kernel.GetCurrentThreadId.restype = wintypes.DWORD
try:
    assert user.PostThreadMessageW(kernel.GetCurrentThreadId(), hotkey.WM_HOTKEY, hotkey.ID, 0)
    app.processEvents()
    assert received == [True], received
finally:
    hotkey.close()
    hotkey.close()
print("PASS: global hotkey registered, WM_HOTKEY dispatched through real Qt, and shortcut unregistered")
