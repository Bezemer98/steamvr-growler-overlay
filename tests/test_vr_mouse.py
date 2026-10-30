import ctypes
from collections import deque
from unittest.mock import Mock
import unittest
from overlay.vr_mouse import PhysicalMouse, _MouseData


class PhysicalMouseTests(unittest.TestCase):
    def setUp(self):
        self.mouse = object.__new__(PhysicalMouse)
        self.mouse.active = False
        self.mouse._pressed = False
        self.mouse.events = deque()
        self.mouse._hook = 1
        self.mouse._user = Mock()
        self.mouse._user.CallNextHookEx.return_value = 99

    def test_mouse_passthrough_when_not_focused(self):
        for message in (PhysicalMouse.MOVE, PhysicalMouse.DOWN, PhysicalMouse.UP, PhysicalMouse.WHEEL):
            self.assertEqual(self.mouse._on_mouse(0, message, 0), 99)
        self.assertFalse(self.mouse.events)

    def test_captured_press_releases_even_after_looking_away(self):
        self.mouse.active = True
        self.assertEqual(self.mouse._on_mouse(0, PhysicalMouse.DOWN, 0), 1)
        self.mouse.active = False
        self.assertEqual(self.mouse._on_mouse(0, PhysicalMouse.UP, 0), 1)
        self.assertEqual(self.mouse.drain(), [("down", 0, None), ("up", 0, None)])
        self.assertFalse(self.mouse.events)

    def test_wheel_is_consumed_only_for_active_panel(self):
        self.mouse.active = True
        data = _MouseData()
        data.mouseData = 120 << 16
        self.assertEqual(self.mouse._on_mouse(0, PhysicalMouse.WHEEL, ctypes.addressof(data)), 1)
        self.assertEqual(self.mouse.drain(), [("wheel", 120, (0, 0))])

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
