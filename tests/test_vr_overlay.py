"""Regression checks for pyopenvr's Python API, without a headset or Qt GUI."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch


class VrOverlayTests(unittest.TestCase):
    def setUp(self):
        qt_core = ModuleType("PySide6.QtCore")
        qt_core.QEvent = SimpleNamespace(Type=SimpleNamespace(
            MouseButtonPress=1, MouseButtonRelease=2, MouseMove=3))
        qt_core.QPoint = qt_core.QPointF = Mock()
        qt_core.Qt = SimpleNamespace()
        qt_gui = ModuleType("PySide6.QtGui")
        qt_gui.QImage = SimpleNamespace(Format=SimpleNamespace(Format_RGBA8888=1))
        qt_gui.QMouseEvent = Mock()
        qt_gui.QColor = qt_gui.QPainter = qt_gui.QPen = qt_gui.QWheelEvent = Mock()
        qt_widgets = ModuleType("PySide6.QtWidgets")
        for name in ("QApplication", "QAbstractButton", "QAbstractScrollArea", "QTabBar", "QWidget"):
            setattr(qt_widgets, name, type(name, (), {}))

        self.api = Mock()
        self.api.createOverlay.return_value = 158913789974
        self.api.setOverlayFromFile.return_value = None
        self.api.pollNextOverlayEvent.side_effect = lambda handle, event: (False, event)
        self.api.computeOverlayIntersection.return_value = (False, None)
        self.openvr = ModuleType("openvr")
        self.head = SimpleNamespace(bPoseIsValid=True, bDeviceIsConnected=True,
                                   mDeviceToAbsoluteTracking=SimpleNamespace(m=[[1, 0, 0, 0], [0, 1, 0, 1.2], [0, 0, 1, 0]]))
        self.system = Mock()
        self.system.getDeviceToAbsoluteTrackingPose.return_value = [self.head]
        self.openvr.init = Mock(return_value=self.system)
        self.openvr.shutdown = Mock()
        self.openvr.VROverlay = Mock(return_value=self.api)
        self.openvr.VRApplication_Overlay = 2
        self.openvr.VROverlayInputMethod_Mouse = 1
        self.openvr.k_unTrackedDeviceIndex_Hmd = 0
        self.openvr.HmdVector2_t = lambda: SimpleNamespace(v=[0.0, 0.0])
        self.openvr.HmdMatrix34_t = lambda: SimpleNamespace(m=[[0.0] * 4 for _ in range(3)])
        self.openvr.VRTextureBounds_t = lambda: SimpleNamespace()
        self.openvr.VROverlayIntersectionParams_t = lambda: SimpleNamespace(
            vSource=SimpleNamespace(v=[0, 0, 0]), vDirection=SimpleNamespace(v=[0, 0, 0]))
        self.openvr.VRCompositor = lambda: SimpleNamespace(getTrackingSpace=lambda: 1)
        self.openvr.VREvent_t = lambda: SimpleNamespace(eventType=0)
        self.openvr.VREvent_MouseButtonDown = 1
        self.openvr.VREvent_MouseButtonUp = 2
        self.openvr.VREvent_MouseMove = 3
        self.texture = Mock()
        texture_module = ModuleType("overlay.gl_texture")
        texture_module.OverlayTexture = Mock(return_value=self.texture)
        mouse_module = ModuleType("overlay.vr_mouse")
        self.mouse = Mock(active=False)
        self.mouse.drain.return_value = []
        mouse_module.PhysicalMouse = Mock(return_value=self.mouse)
        hotkey_module = ModuleType("overlay.vr_hotkey")
        self.hotkey = Mock()
        hotkey_module.CaptureHotkey = Mock(return_value=self.hotkey)
        modules = {"PySide6": ModuleType("PySide6"), "PySide6.QtCore": qt_core,
                   "PySide6.QtGui": qt_gui, "PySide6.QtWidgets": qt_widgets,
                   "openvr": self.openvr, "overlay.gl_texture": texture_module,
                   "overlay.vr_mouse": mouse_module, "overlay.vr_hotkey": hotkey_module}
        self.modules = patch.dict(sys.modules, modules)
        self.modules.start()
        self.addCleanup(self.modules.stop)
        spec = importlib.util.spec_from_file_location("overlay._growler_vr_test", Path("overlay/vr_overlay.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.overlay_class = module.SteamVrOverlay
        self.image = Mock()
        self.image.width.return_value = 1280
        self.image.height.return_value = 900
        self.image.save.return_value = True
        self.image.convertToFormat.return_value = self.image
        self.panel = Mock()
        self.panel.width.return_value = 1280
        self.panel.height.return_value = 900
        self.panel.grab.return_value.toImage.return_value = self.image

    def test_create_returns_handle_and_none_texture_result_is_success(self):
        overlay = self.overlay_class(self.panel)
        self.assertEqual(overlay.handle, 158913789974)
        self.api.setOverlayWidthInMeters.assert_called_with(158913789974, 0.38)
        self.api.showOverlay.assert_called_once_with(158913789974)
        overlay.update_texture()
        self.assertEqual(self.texture.submit.call_count, 2)
        self.api.setOverlayFromFile.assert_not_called()
        self.openvr.shutdown.assert_not_called()
        overlay.close()
        overlay.close()
        self.api.destroyOverlay.assert_called_once_with(158913789974)
        self.openvr.shutdown.assert_called_once()
        self.hotkey.close.assert_called_once()

    def test_default_toggle_capture_ignores_head_angle_but_requires_tracking(self):
        overlay = self.overlay_class(self.panel)
        overlay._poll_physical_mouse()
        self.mouse.focus.assert_called_with(True)
        self.api.computeOverlayIntersection.assert_not_called()
        overlay.toggle_mouse_capture()
        self.mouse.toggle_capture.assert_called_once()
        self.head.bPoseIsValid = False
        overlay._poll_physical_mouse()
        self.mouse.focus.assert_called_with(False)
        overlay.set_visible(False)
        overlay.toggle_mouse_capture()
        self.assertEqual(self.mouse.toggle_capture.call_count, 1)
        self.mouse.release_until_lookaway.assert_called_once()
        overlay.close()

    def test_gaze_mode_retains_intersection_capture_without_hotkey(self):
        overlay = self.overlay_class(self.panel, mouse_mode="gaze")
        overlay._poll_physical_mouse()
        self.mouse.focus.assert_called_with(False)
        self.api.computeOverlayIntersection.assert_called_once()
        self.api.computeOverlayIntersection.return_value = (True, None)
        overlay._poll_physical_mouse()
        self.mouse.focus.assert_called_with(True)
        self.assertIsNone(overlay._hotkey)
        overlay.close()

    def test_drag_header_moves_board_without_sending_jammer_click(self):
        overlay = self.overlay_class(self.panel)
        overlay._placement_role = lambda x, y: "move" if y < 60 else None
        overlay._send_mouse = Mock()
        overlay._route_pointer(100, 30, 1)
        overlay._route_pointer(300, 150, 3)
        self.assertIsNotNone(overlay._manipulation)
        self.assertGreater(overlay.settings["right_m"], .25)
        self.assertGreater(overlay.settings["down_m"], .40)
        overlay._route_pointer(300, 150, 2)
        self.assertIsNone(overlay._manipulation)
        overlay._send_mouse.assert_not_called()
        overlay.close()

    def test_corner_resize_and_header_wheel_do_not_scroll_controls(self):
        overlay = self.overlay_class(self.panel)
        overlay._placement_role = lambda x, y: "resize"
        overlay._send_mouse = Mock()
        overlay._send_wheel = Mock()
        overlay._route_pointer(1100, 850, 1)
        overlay._route_pointer(1250, 940, 2)
        enlarged = overlay.settings["width_m"]
        self.assertGreater(enlarged, .38)
        overlay._route_wheel(1100, 850, -120)
        self.assertLess(overlay.settings["width_m"], enlarged)
        overlay._send_mouse.assert_not_called()
        overlay._send_wheel.assert_not_called()
        overlay.close()

    def test_drag_keeps_capture_outside_gaze_until_release(self):
        overlay = self.overlay_class(self.panel, mouse_mode="gaze")
        overlay._placement_role = lambda x, y: "move" if y < 60 else None
        overlay._send_mouse = Mock()
        self.mouse.focus.side_effect = lambda allowed: setattr(self.mouse, "active", allowed)
        self.mouse.panel_point.return_value = (300, 150)
        self.mouse.drain.return_value = [("up", 0, None)]
        overlay._route_pointer(100, 30, 1)
        overlay._poll_physical_mouse()
        self.mouse.focus.assert_called_with(True)
        self.assertIsNone(overlay._manipulation)
        self.assertGreater(overlay.settings["right_m"], .25)
        overlay._send_mouse.assert_not_called()
        overlay.close()

    def test_hiding_panel_cancels_layout_drag_and_releases_mouse(self):
        overlay = self.overlay_class(self.panel)
        overlay._placement_role = lambda x, y: "move"
        overlay._route_pointer(100, 30, 1)
        overlay.set_visible(False)
        self.assertIsNone(overlay._manipulation)
        self.mouse.focus.assert_called_with(False)
        self.assertIsNone(overlay._mouse_point)
        overlay.close()

    def test_layout_saved_reloaded_and_reset_without_touching_pilot_config(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as folder:
            layout = Path(folder) / "connection.lan.vr.local.json"
            overlay = self.overlay_class(self.panel, layout_file=layout)
            overlay._placement_role = lambda x, y: "resize"
            overlay._route_pointer(1100, 850, 1)
            overlay._route_pointer(1250, 940, 2)
            width = overlay.settings["width_m"]
            overlay.close()
            self.assertEqual(json.loads(layout.read_text())["placement"]["width_m"], width)
            again = self.overlay_class(self.panel, layout_file=layout)
            self.assertEqual(again.settings["width_m"], width)
            again.reset_layout()
            self.assertEqual(again.settings["width_m"], .38)
            self.assertEqual(json.loads(layout.read_text())["placement"]["width_m"], .38)
            again.close()

    def test_poll_uses_two_args_and_stops_on_false_tuple(self):
        overlay = self.overlay_class(self.panel)
        dispatched = []
        overlay._dispatch_mouse = lambda event, kind: dispatched.append((event.eventType, kind))
        self.api.pollNextOverlayEvent.side_effect = [
            (True, SimpleNamespace(eventType=1)),
            (True, SimpleNamespace(eventType=2)),
            (False, SimpleNamespace(eventType=0)),
        ]
        overlay.poll_input()
        self.assertEqual(dispatched, [(1, 1), (2, 2)])
        self.assertEqual(self.api.pollNextOverlayEvent.call_count, 3)
        for args, kwargs in self.api.pollNextOverlayEvent.call_args_list:
            self.assertEqual(len(args), 2)
        overlay.close()

    def test_real_creation_error_is_preserved_and_runtime_is_closed(self):
        self.api.createOverlay.side_effect = RuntimeError("KeyInUse")
        with self.assertRaisesRegex(RuntimeError, "KeyInUse"):
            self.overlay_class(self.panel)
        self.openvr.shutdown.assert_called_once()
        self.api.destroyOverlay.assert_not_called()

    def test_setup_failure_destroys_created_overlay(self):
        self.texture.submit.side_effect = RuntimeError("TextureUploadFailed")
        with self.assertRaisesRegex(RuntimeError, "TextureUploadFailed"):
            self.overlay_class(self.panel)
        self.api.destroyOverlay.assert_called_once_with(158913789974)
        self.openvr.shutdown.assert_called_once()
        self.hotkey.close.assert_called_once()

    def test_head_movement_does_not_move_world_anchor_until_recenter(self):
        overlay = self.overlay_class(self.panel)
        self.api.setOverlayTransformTrackedDeviceRelative.assert_not_called()
        self.assertEqual(self.api.setOverlayTransformAbsolute.call_count, 1)
        first = self.api.setOverlayTransformAbsolute.call_args.args[2]
        self.head.mDeviceToAbsoluteTracking.m[0][3] = 0.5
        overlay.poll_input()
        overlay.update_texture()
        self.assertEqual(self.api.setOverlayTransformAbsolute.call_count, 1)
        self.assertAlmostEqual(first.m[0][3], 0.25)
        self.assertTrue(overlay.recenter())
        self.assertEqual(self.api.setOverlayTransformAbsolute.call_count, 2)
        second = self.api.setOverlayTransformAbsolute.call_args.args[2]
        self.assertAlmostEqual(second.m[0][3], 0.75)
        overlay.close()

    def test_invalid_tracking_waits_instead_of_showing_panel_in_wrong_place(self):
        self.head.bPoseIsValid = False
        overlay = self.overlay_class(self.panel)
        self.api.showOverlay.assert_not_called()
        self.head.bPoseIsValid = True
        overlay.poll_input()
        self.api.showOverlay.assert_called_once()
        overlay.close()


if __name__ == "__main__":
    unittest.main()
