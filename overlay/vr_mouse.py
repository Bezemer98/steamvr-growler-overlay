"""Physical mouse clicks for a gaze-focused kneeboard on Windows.

The hook queues short input records only. Qt dispatch happens in the regular
overlay timer. Clicks/scroll are consumed only while the kneeboard has gaze
focus and DCS or this app owns the foreground window. No input is logged.
"""
import ctypes
from ctypes import wintypes
from collections import deque
import os


class _MouseData(ctypes.Structure):
    _fields_ = [("pt", wintypes.POINT), ("mouseData", wintypes.DWORD),
                ("flags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("extra", ctypes.c_size_t)]


class PhysicalMouse:
    MOVE, DOWN, UP, WHEEL = 0x0200, 0x0201, 0x0202, 0x020A

    def __init__(self):
        if os.name != "nt":
            raise RuntimeError("Physical VR mouse input currently requires Windows")
        self.events = deque(maxlen=256)
        self.active = False
        self._pressed = False
        self._foreground = None
        self._foreground_allowed = False
        self._user = ctypes.WinDLL("user32", use_last_error=True)
        self._kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        callback_type = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
        self._callback = callback_type(self._on_mouse)
        self._user.SetWindowsHookExW.argtypes = [ctypes.c_int, callback_type, wintypes.HINSTANCE, wintypes.DWORD]
        self._user.SetWindowsHookExW.restype = wintypes.HHOOK
        self._user.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
        self._user.CallNextHookEx.restype = ctypes.c_ssize_t
        self._user.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
        self._user.GetForegroundWindow.restype = wintypes.HWND
        self._user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        self._user.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        self._user.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
        self._kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        self._kernel.OpenProcess.restype = wintypes.HANDLE
        self._kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
        self._kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        self._kernel.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        self._kernel.GetModuleHandleW.restype = wintypes.HINSTANCE
        self._hook = self._user.SetWindowsHookExW(14, self._callback, self._kernel.GetModuleHandleW(None), 0)
        if not self._hook:
            raise ctypes.WinError(ctypes.get_last_error())

    def focus(self, gaze_inside):
        hwnd = self._user.GetForegroundWindow()
        if hwnd != self._foreground:
            self._foreground = hwnd
            pid = wintypes.DWORD()
            self._user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            allowed = pid.value == os.getpid()
            if not allowed:
                process = self._kernel.OpenProcess(0x1000, False, pid.value)
                if process:
                    try:
                        path = ctypes.create_unicode_buffer(32768)
                        length = wintypes.DWORD(len(path))
                        if self._kernel.QueryFullProcessImageNameW(process, 0, path, ctypes.byref(length)):
                            allowed = os.path.basename(path.value).lower() == "dcs.exe"
                    finally:
                        self._kernel.CloseHandle(process)
            self._foreground_allowed = allowed
        self.active = bool(gaze_inside and self._foreground_allowed)

    def panel_point(self, width, height, screen_point=None):
        point = wintypes.POINT()
        if screen_point is None:
            self._user.GetCursorPos(ctypes.byref(point))
        else:
            point.x, point.y = screen_point
        rect = wintypes.RECT()
        origin = wintypes.POINT()
        if not self._user.GetClientRect(self._foreground, ctypes.byref(rect)):
            return width / 2, height / 2
        self._user.ClientToScreen(self._foreground, ctypes.byref(origin))
        w, h = max(1, rect.right - rect.left), max(1, rect.bottom - rect.top)
        return (max(0, min(width - 1, (point.x - origin.x) * width / w)),
                max(0, min(height - 1, (point.y - origin.y) * height / h)))

    def _on_mouse(self, code, message, data):
        try:
            if code >= 0:
                mouse = ctypes.cast(data, ctypes.POINTER(_MouseData)).contents if data else None
                point = (mouse.pt.x, mouse.pt.y) if mouse is not None else None
                if message == self.MOVE and (self.active or self._pressed):
                    self.events.append(("move", 0, point))
                if message == self.DOWN and self.active:
                    self._pressed = True
                    self.events.append(("down", 0, point))
                    return 1
                if message == self.UP and self._pressed:
                    self._pressed = False
                    self.events.append(("up", 0, point))
                    return 1
                if message == self.WHEEL and self.active:
                    self.events.append(("wheel", ctypes.c_short(mouse.mouseData >> 16).value, point))
                    return 1
        except Exception:
            pass  # Never disrupt the desktop's input path on a hook failure.
        return self._user.CallNextHookEx(self._hook, code, message, data)

    def drain(self):
        result = list(self.events)
        self.events.clear()
        return result

    def close(self):
        self.active = False
        if self._hook:
            self._user.UnhookWindowsHookEx(self._hook)
            self._hook = None
