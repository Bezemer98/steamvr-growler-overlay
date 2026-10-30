"""Windows global capture shortcut delivered through Qt's native event loop."""
import ctypes
from ctypes import wintypes

from PySide6.QtCore import QAbstractNativeEventFilter, QCoreApplication


class CaptureHotkey(QAbstractNativeEventFilter):
    ID = 0x4752
    WM_HOTKEY = 0x0312
    MODIFIERS = 0x0002 | 0x0004 | 0x4000  # Ctrl + Shift, no key-repeat toggles.
    KEY = 0x79  # F10

    def __init__(self, callback):
        super().__init__()
        self._callback = callback
        self._app = QCoreApplication.instance()
        self._registered = False
        self._user = ctypes.WinDLL("user32", use_last_error=True)
        self._user.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
        self._user.RegisterHotKey.restype = wintypes.BOOL
        self._user.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
        self._user.UnregisterHotKey.restype = wintypes.BOOL
        if not self._user.RegisterHotKey(None, self.ID, self.MODIFIERS, self.KEY):
            raise RuntimeError("Cannot register Ctrl+Shift+F10; close the app using that shortcut "
                               "or launch with --vr-mouse-mode gaze")
        self._registered = True
        try:
            self._app.installNativeEventFilter(self)
        except Exception:
            self.close()
            raise

    def nativeEventFilter(self, event_type, message):
        if self._registered and bytes(event_type) in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == self.WM_HOTKEY and msg.wParam == self.ID:
                self._callback()
                return True, 0
        return False, 0

    def close(self):
        if self._registered:
            self._registered = False
            self._app.removeNativeEventFilter(self)
            self._user.UnregisterHotKey(None, self.ID)
