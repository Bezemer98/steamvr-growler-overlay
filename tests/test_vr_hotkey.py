import ctypes
from ctypes import wintypes
import importlib.util
from pathlib import Path
import sys
from types import ModuleType
import unittest
from unittest.mock import Mock, patch


class CaptureHotkeyTests(unittest.TestCase):
    def setUp(self):
        core = ModuleType("PySide6.QtCore")
        core.QAbstractNativeEventFilter = type("NativeFilter", (), {})
        self.app = Mock()
        core.QCoreApplication = Mock()
        core.QCoreApplication.instance.return_value = self.app
        modules = patch.dict(sys.modules, {"PySide6": ModuleType("PySide6"), "PySide6.QtCore": core})
        modules.start()
        self.addCleanup(modules.stop)
        self.user = Mock()
        self.user.RegisterHotKey.return_value = True
        dll = patch("ctypes.WinDLL", return_value=self.user)
        dll.start()
        self.addCleanup(dll.stop)
        spec = importlib.util.spec_from_file_location("overlay._hotkey_test", Path("overlay/vr_hotkey.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.cls = module.CaptureHotkey

    def test_global_message_routes_only_our_shortcut_and_unregisters(self):
        callback = Mock()
        hotkey = self.cls(callback)
        self.user.RegisterHotKey.assert_called_once_with(None, hotkey.ID, 0x4006, 0x79)
        msg = wintypes.MSG()
        msg.message, msg.wParam = hotkey.WM_HOTKEY, hotkey.ID
        for event_type in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            self.assertEqual(hotkey.nativeEventFilter(event_type, ctypes.addressof(msg)), (True, 0))
        self.assertEqual(callback.call_count, 2)
        msg.wParam += 1
        self.assertEqual(hotkey.nativeEventFilter(b"windows_dispatcher_MSG", ctypes.addressof(msg)), (False, 0))
        hotkey.close()
        hotkey.close()
        self.user.UnregisterHotKey.assert_called_once_with(None, hotkey.ID)
        self.app.removeNativeEventFilter.assert_called_once_with(hotkey)

    def test_conflicting_shortcut_reports_error_without_installing_filter(self):
        self.user.RegisterHotKey.return_value = False
        with self.assertRaisesRegex(RuntimeError, "Ctrl\\+Shift\\+F10"):
            self.cls(Mock())
        self.app.installNativeEventFilter.assert_not_called()

    def test_filter_install_failure_unregisters_shortcut(self):
        self.app.installNativeEventFilter.side_effect = RuntimeError("Qt filter failed")
        with self.assertRaisesRegex(RuntimeError, "Qt filter failed"):
            self.cls(Mock())
        self.user.UnregisterHotKey.assert_called_once()
