import tempfile
import unittest
from pathlib import Path

from overlay.hotas import Button, Controllers, load_binding, save_binding


class BindingTests(unittest.TestCase):
    def test_round_trip_and_duplicate_device_isolation(self):
        first = Button("HOTAS", "guid", "usb-1", "button", 0)
        second = Button("HOTAS", "guid", "usb-2", "button", 0)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "hotas.local.json"
            self.assertIsNone(load_binding(path))
            save_binding(path, first)
            self.assertEqual(load_binding(path), first)
        controllers = Controllers.__new__(Controllers)
        controllers.devices = {1: (None, first.name, first.guid, first.path),
                               2: (None, second.name, second.guid, second.path)}
        self.assertTrue(controllers.matches(first, first))
        self.assertFalse(controllers.matches(first, second))
        controllers.devices.pop(1)
        self.assertTrue(controllers.matches(first, second))

    def test_sdl_virtual_button_and_hat_edges(self):
        try:
            import sdl2 as sdl
        except ImportError:
            self.skipTest("SDL2 test dependencies unavailable")
        controllers = Controllers()
        self.addCleanup(controllers.close)
        index = sdl.SDL_JoystickAttachVirtual(sdl.SDL_JOYSTICK_TYPE_UNKNOWN, 0, 2, 1)
        self.assertGreaterEqual(index, 0)
        self.addCleanup(sdl.SDL_JoystickDetachVirtual, index)
        self.assertEqual(list(controllers.presses()), [])
        handle = sdl.SDL_JoystickOpen(index)
        self.assertTrue(handle)
        self.addCleanup(sdl.SDL_JoystickClose, handle)
        self.assertEqual(sdl.SDL_JoystickSetVirtualButton(handle, 1, 1), 0)
        self.assertEqual(sdl.SDL_JoystickSetVirtualHat(handle, 0, sdl.SDL_HAT_UP), 0)
        presses = list(controllers.presses())
        self.assertCountEqual([(button.control, button.index, button.direction) for button in presses],
                              [("button", 1, 0), ("hat", 0, 1)])
        self.assertEqual(list(controllers.presses()), [])
