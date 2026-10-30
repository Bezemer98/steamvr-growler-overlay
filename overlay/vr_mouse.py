"""Exclusive Windows mouse routing for a button- or gaze-activated kneeboard.

The hook queues short input records only. Qt dispatch happens in the regular
overlay timer. A virtual cursor keeps moving while the OS cursor is suppressed.
No input is logged. Middle-click releases capture.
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
    RIGHT_DOWN, RIGHT_UP, MIDDLE_DOWN, MIDDLE_UP = 0x0204, 0x0205, 0x0207, 0x0208
    X_DOWN, X_UP, H_WHEEL = 0x020B, 0x020C, 0x020E

    def __init__(self, gate=None, activation="toggle"):
        if os.name != "nt":
            raise RuntimeError("Physical VR mouse input currently requires Windows")
        self.events = deque(maxlen=256)
        self._gate = gate
        self._activation = activation
        self._manual_requested = False
        self._focus_hint = ""
        self.active = False
        self._pressed = False
        self._foreground = None
        self._foreground_allowed = False
        self._virtual_point = None
        self._capture_bounds = None
        self._restore_point = None
        self._release_latch = False
        self._swallowed_buttons = set()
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
        self._user.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
        self._user.GetAsyncKeyState.argtypes = [ctypes.c_int]
        self._user.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
        self._kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        self._kernel.OpenProcess.restype = wintypes.HANDLE
        self._kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
        self._kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        self._kernel.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
        self._kernel.GetModuleHandleW.restype = wintypes.HINSTANCE
        self._hook = self._user.SetWindowsHookExW(14, self._callback, self._kernel.GetModuleHandleW(None), 0)
        if not self._hook:
            raise ctypes.WinError(ctypes.get_last_error())

    def toggle_capture(self):
        if self.active or self._manual_requested:
            self.release_until_lookaway()
        else:
            self._release_latch = False
            self._manual_requested = True

    def focus(self, eligible):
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
        if not self._foreground_allowed:
            self._manual_requested = False
        if not eligible and self._activation == "gaze":
            self._release_latch = False
        requested = self._manual_requested if self._activation == "toggle" else True
        wanted = bool(eligible and requested and self._foreground_allowed and not self._release_latch)
        self._focus_hint = ""
        if eligible and not self._foreground_allowed:
            self._focus_hint = "FOCUS DCS WINDOW"
        if wanted and not self.active and any(
            self._user.GetAsyncKeyState(key) & 0x8000 for key in (1, 2, 4, 5, 6)
        ):
            wanted = False  # Let buttons already held in DCS finish before handoff.
            self._focus_hint = "RELEASE MOUSE BUTTONS"
        if self._gate is not None:
            wanted = self._gate.update(wanted)
        if wanted and not self.active:
            point = wintypes.POINT()
            rect, origin = wintypes.RECT(), wintypes.POINT()
            if (self._user.GetCursorPos(ctypes.byref(point))
                and self._user.GetClientRect(hwnd, ctypes.byref(rect))
                and self._user.ClientToScreen(hwnd, ctypes.byref(origin))):
                self._capture_bounds = (origin.x, origin.y,
                                        origin.x + max(1, rect.right - rect.left) - 1,
                                        origin.y + max(1, rect.bottom - rect.top) - 1)
                self._restore_point = (point.x, point.y)
                left, top, right, bottom = self._capture_bounds
                self._virtual_point = ((left + right) // 2, (top + bottom) // 2)
                # A fixed anchor at a screen edge would lose motion in that
                # direction. Center only after DCS acknowledged the handoff.
                if not self._user.SetCursorPos((left + right) // 2, (top + bottom) // 2):
                    wanted = False
            else:
                wanted = False
            if not wanted:
                self.release_until_lookaway()
        if self.active and not wanted:
            self._manual_requested = False  # Resume only after another button press.
            self._restore_cursor()
            self.events.clear()
            if self._pressed:
                self.events.append(("cancel", 0, self._virtual_point))
                self._pressed = False
        self.active = wanted

    def _restore_cursor(self):
        if self._restore_point is not None:
            self._user.SetCursorPos(*self._restore_point)
            self._restore_point = None

    def _clamp_virtual(self, x, y):
        left, top, right, bottom = self._capture_bounds
        return (max(left, min(right, x)), max(top, min(bottom, y)))

    def release_until_lookaway(self):
        self.active = False
        self._manual_requested = False
        self._restore_cursor()
        self._release_latch = True
        if self._gate is not None:
            self._gate.update(False)
        self.events.clear()
        if self._pressed:
            self.events.append(("cancel", 0, self._virtual_point))
            self._pressed = False

    @property
    def capture_status(self):
        if self.active:
            return "VR MOUSE · CAPTURED"
        if self._release_latch:
            return "VR MOUSE · RELEASED"
        if self._focus_hint:
            return "VR MOUSE · " + self._focus_hint
        if self._gate is not None and self._gate.status not in ("RELEASED", "CAPTURED"):
            return "VR MOUSE · " + self._gate.status.replace("_", " ")
        if self._activation == "toggle" and not self._manual_requested:
            return "VR MOUSE · CTRL+SHIFT+F10"
        return "VR MOUSE · DCS"

    def panel_point(self, width, height, screen_point=None):
        point = wintypes.POINT()
        if screen_point is None:
            if self.active and self._virtual_point is not None:
                point.x, point.y = self._virtual_point
            else:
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
                # Pair swallowed releases even if focus changes while held.
                if message in self._swallowed_buttons:
                    self._swallowed_buttons.remove(message)
                    if message == self.UP and self._pressed:
                        self._pressed = False
                        self.events.append(("up", 0, self._virtual_point))
                    return 1
                if message == self.MIDDLE_DOWN and self.active:
                    self.release_until_lookaway()
                    self._swallowed_buttons.add(self.MIDDLE_UP)
                    return 1
                if self.active:
                    if message == self.MOVE and mouse is not None:
                        # Proposed mouse coordinates are relative to the unchanged
                        # OS cursor. Integrate that delta into our private cursor.
                        if not mouse.flags & 1:  # Ignore injected game recenter/warp events.
                            anchor = wintypes.POINT()
                            if self._user.GetCursorPos(ctypes.byref(anchor)):
                                x, y = self._virtual_point
                                self._virtual_point = self._clamp_virtual(
                                    x + mouse.pt.x - anchor.x, y + mouse.pt.y - anchor.y)
                                self.events.append(("move", 0, self._virtual_point))
                            else:
                                self.release_until_lookaway()
                        return 1
                    point = self._virtual_point
                    if message in (self.RIGHT_DOWN, self.X_DOWN):
                        self._swallowed_buttons.add(self.RIGHT_UP if message == self.RIGHT_DOWN else self.X_UP)
                        return 1
                    if message in (self.RIGHT_UP, self.MIDDLE_UP, self.X_UP, self.H_WHEEL):
                        return 1
                if message == self.DOWN and self.active:
                    self._pressed = True
                    self._swallowed_buttons.add(self.UP)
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
            self.active = False  # Fail open rather than leave an unusable mouse capture.
            self._manual_requested = False
            self._release_latch = True  # Next regular poll also releases the DCS lease.
        return self._user.CallNextHookEx(self._hook, code, message, data)

    def drain(self):
        result = list(self.events)
        self.events.clear()
        return result

    def close(self):
        self.active = False
        self._restore_cursor()
        if self._gate is not None:
            self._gate.close()
        if self._hook:
            self._user.UnhookWindowsHookEx(self._hook)
            self._hook = None
