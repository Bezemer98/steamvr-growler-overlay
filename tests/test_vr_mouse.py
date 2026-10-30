import ctypes
from collections import deque
from unittest.mock import Mock
import unittest
from overlay.vr_mouse import PhysicalMouse, _MouseData


class PhysicalMouseTests(unittest.TestCase):
    def setUp(self):
        self.mouse = object.__new__(PhysicalMouse)
        self.mouse.active = False
        self.mouse._gate = None
        self.mouse._activation = "gaze"
        self.mouse._manual_requested = False
        self.mouse._focus_hint = ""
        self.mouse._pressed = False
        self.mouse.events = deque()
        self.mouse._hook = 1
        self.mouse._virtual_point = (500, 250)
        self.mouse._capture_bounds = (0, 0, 1919, 1079)
        self.mouse._restore_point = None
        self.mouse._release_latch = False
        self.mouse._swallowed_buttons = set()
        self.mouse._user = Mock()
        self.mouse._user.CallNextHookEx.return_value = 99
        def cursor(point):
            point._obj.x, point._obj.y = 500, 250
            return True
        self.mouse._user.GetCursorPos.side_effect = cursor

    def prepare_toggle(self):
        self.mouse._activation = "toggle"
        self.mouse._foreground = 10
        self.mouse._foreground_allowed = True
        self.mouse._user.GetForegroundWindow.return_value = 10
        self.mouse._user.GetAsyncKeyState.return_value = 0
        def rect(hwnd, pointer):
            pointer._obj.right, pointer._obj.bottom = 1920, 1080
            return True
        self.mouse._user.GetClientRect.side_effect = rect
        self.mouse._gate = Mock(status="RELEASED")
        self.mouse._gate.update.side_effect = lambda wanted: wanted

    def test_toggle_mode_stays_idle_until_button_then_centers_pointer(self):
        self.prepare_toggle()
        self.mouse.focus(True)
        self.assertFalse(self.mouse.active)
        self.mouse._gate.update.assert_called_with(False)
        self.assertIn("CTRL+SHIFT+F10", self.mouse.capture_status)
        self.mouse.toggle_capture()
        self.mouse.focus(True)
        self.assertTrue(self.mouse.active)
        self.assertEqual(self.mouse._virtual_point, (959, 539))
        self.assertEqual(self.mouse._restore_point, (500, 250))
        self.mouse.toggle_capture()
        self.assertFalse(self.mouse.active)
        self.mouse._gate.update.assert_called_with(False)
        self.mouse._user.SetCursorPos.assert_called_with(500, 250)

    def test_toggle_does_not_skip_native_ack_and_can_cancel_pending_capture(self):
        self.prepare_toggle()
        self.mouse._gate.update.side_effect = None
        self.mouse._gate.update.return_value = False
        self.mouse.toggle_capture()
        self.mouse.focus(True)
        self.assertFalse(self.mouse.active)
        self.mouse._gate.update.assert_called_with(True)
        self.mouse._user.SetCursorPos.assert_not_called()
        self.mouse.toggle_capture()
        self.mouse.focus(True)
        self.mouse._gate.update.assert_called_with(False)

    def test_middle_click_clears_manual_request_without_looking_away(self):
        self.prepare_toggle()
        self.mouse.toggle_capture()
        self.mouse.focus(True)
        self.mouse._on_mouse(0, PhysicalMouse.MIDDLE_DOWN, 0)
        self.mouse.focus(True)
        self.assertFalse(self.mouse.active)
        self.assertFalse(self.mouse._manual_requested)
        self.mouse._on_mouse(0, PhysicalMouse.MIDDLE_UP, 0)
        self.mouse.toggle_capture()
        self.mouse.focus(True)
        self.assertTrue(self.mouse.active)

    def test_foreground_loss_requires_another_toggle(self):
        self.prepare_toggle()
        self.mouse.toggle_capture()
        self.mouse.focus(True)
        self.mouse._foreground_allowed = False
        self.mouse.focus(True)
        self.assertFalse(self.mouse.active)
        self.mouse._foreground_allowed = True
        self.mouse.focus(True)
        self.assertFalse(self.mouse.active)

    def test_gate_loss_releases_capture_without_automatic_recapture(self):
        self.prepare_toggle()
        self.mouse.toggle_capture()
        self.mouse.focus(True)
        self.mouse._gate.update.side_effect = lambda wanted: False
        self.mouse.focus(True)
        self.assertFalse(self.mouse.active)
        self.mouse._gate.update.side_effect = lambda wanted: wanted
        self.mouse.focus(True)
        self.assertFalse(self.mouse.active)

    def test_native_ack_is_required_before_windows_capture(self):
        self.mouse._foreground = 10
        self.mouse._foreground_allowed = True
        self.mouse._user.GetForegroundWindow.return_value = 10
        self.mouse._user.GetAsyncKeyState.return_value = 0
        self.mouse._gate = Mock()
        self.mouse._gate.update.return_value = False
        self.mouse.focus(True)
        self.assertFalse(self.mouse.active)
        self.mouse._user.SetCursorPos.assert_not_called()
        self.mouse._gate.update.assert_called_with(True)

    def test_capture_waits_for_buttons_already_held_in_dcs(self):
        self.mouse._foreground = 10
        self.mouse._foreground_allowed = True
        self.mouse._user.GetForegroundWindow.return_value = 10
        self.mouse._user.GetAsyncKeyState.return_value = 0x8000
        self.mouse._gate = Mock()
        self.mouse._gate.update.return_value = False
        self.mouse.focus(True)
        self.mouse._gate.update.assert_called_with(False)

    def test_emergency_release_also_releases_native_gate(self):
        self.mouse._gate = Mock()
        self.mouse.active = True
        self.mouse.release_until_lookaway()
        self.mouse._gate.update.assert_called_once_with(False)
        self.assertFalse(self.mouse.active)

    def test_mouse_passthrough_when_not_focused(self):
        for message in (PhysicalMouse.MOVE, PhysicalMouse.DOWN, PhysicalMouse.UP, PhysicalMouse.WHEEL):
            self.assertEqual(self.mouse._on_mouse(0, message, 0), 99)
        self.assertFalse(self.mouse.events)

    def test_captured_press_releases_even_after_looking_away(self):
        self.mouse.active = True
        self.assertEqual(self.mouse._on_mouse(0, PhysicalMouse.DOWN, 0), 1)
        self.mouse.active = False
        self.assertEqual(self.mouse._on_mouse(0, PhysicalMouse.UP, 0), 1)
        self.assertEqual(self.mouse.drain(), [("down", 0, (500, 250)), ("up", 0, (500, 250))])
        self.assertFalse(self.mouse.events)

    def test_wheel_is_consumed_only_for_active_panel(self):
        self.mouse.active = True
        data = _MouseData()
        data.mouseData = 120 << 16
        self.assertEqual(self.mouse._on_mouse(0, PhysicalMouse.WHEEL, ctypes.addressof(data)), 1)
        self.assertEqual(self.mouse.drain(), [("wheel", 120, (500, 250))])

    def test_click_records_position_at_event_time(self):
        self.mouse.active = True
        data = _MouseData()
        data.pt.x, data.pt.y = 500, 250
        self.mouse._on_mouse(0, PhysicalMouse.DOWN, ctypes.addressof(data))
        data.pt.x, data.pt.y = 700, 300
        self.mouse._on_mouse(0, PhysicalMouse.MOVE, ctypes.addressof(data))
        self.mouse._on_mouse(0, PhysicalMouse.UP, ctypes.addressof(data))
        self.assertEqual(self.mouse.drain(), [("down", 0, (500, 250)),
                                            ("move", 0, (700, 300)), ("up", 0, (700, 300))])

    def test_negative_hook_code_passes_through(self):
        self.mouse.active = True
        self.assertEqual(self.mouse._on_mouse(-1, PhysicalMouse.DOWN, 0), 99)
        self.assertFalse(self.mouse.events)

    def test_capture_consumes_movement_and_accumulates_private_cursor(self):
        self.mouse.active = True
        data = _MouseData()
        data.pt.x, data.pt.y = 510, 255
        for _ in range(3):
            self.assertEqual(self.mouse._on_mouse(0, PhysicalMouse.MOVE, ctypes.addressof(data)), 1)
        self.assertEqual(self.mouse._virtual_point, (530, 265))
        self.mouse._user.CallNextHookEx.assert_not_called()
        self.assertEqual(self.mouse.events[-1], ("move", 0, (530, 265)))

    def test_injected_warp_is_blocked_without_moving_virtual_cursor(self):
        self.mouse.active = True
        data = _MouseData()
        data.pt.x, data.pt.y, data.flags = 1000, 1000, 1
        self.assertEqual(self.mouse._on_mouse(0, PhysicalMouse.MOVE, ctypes.addressof(data)), 1)
        self.assertEqual(self.mouse._virtual_point, (500, 250))
        self.assertFalse(self.mouse.events)

    def test_right_and_extra_buttons_are_not_forwarded_during_capture(self):
        self.mouse.active = True
        for message in (PhysicalMouse.RIGHT_DOWN, PhysicalMouse.RIGHT_UP,
                        PhysicalMouse.X_DOWN, PhysicalMouse.X_UP, PhysicalMouse.H_WHEEL):
            self.assertEqual(self.mouse._on_mouse(0, message, 0), 1)
        self.mouse._user.CallNextHookEx.assert_not_called()

    def test_middle_click_releases_capture_and_consumes_its_release(self):
        self.mouse.active = True
        self.mouse._on_mouse(0, PhysicalMouse.DOWN, 0)
        self.assertEqual(self.mouse._on_mouse(0, PhysicalMouse.MIDDLE_DOWN, 0), 1)
        self.assertFalse(self.mouse.active)
        self.assertTrue(self.mouse._release_latch)
        self.assertEqual(self.mouse.capture_status, "VR MOUSE · RELEASED")
        self.assertEqual(self.mouse.drain(), [("cancel", 0, (500, 250))])
        self.assertEqual(self.mouse._on_mouse(0, PhysicalMouse.MIDDLE_UP, 0), 1)
        self.assertEqual(self.mouse._on_mouse(0, PhysicalMouse.UP, 0), 1)
        self.assertEqual(self.mouse._on_mouse(0, PhysicalMouse.MOVE, 0), 99)

    def test_virtual_cursor_is_bounded_and_can_move_back_from_edge(self):
        self.mouse.active = True
        data = _MouseData()
        data.pt.x, data.pt.y = 3000, 3000
        self.mouse._on_mouse(0, PhysicalMouse.MOVE, ctypes.addressof(data))
        self.assertEqual(self.mouse._virtual_point, (1919, 1079))
        data.pt.x, data.pt.y = 490, 240
        self.mouse._on_mouse(0, PhysicalMouse.MOVE, ctypes.addressof(data))
        self.assertEqual(self.mouse._virtual_point, (1909, 1069))
