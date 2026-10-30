"""SteamVR/OpenVR compositor overlay host for the Qt panel."""

from __future__ import annotations

import json
import math
from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QImage, QMouseEvent, QPainter, QPen, QWheelEvent
from PySide6.QtWidgets import QApplication, QAbstractButton, QAbstractScrollArea, QTabBar, QWidget

from .gl_texture import OverlayTexture
from .vr_pose import bounded, kneeboard_transform, moved_placement, placement_settings, resized_width
from .vr_mouse import PhysicalMouse
from .dcs_input_gate import DcsInputGate


class SteamVrOverlay:
    def __init__(self, panel: QWidget, settings: dict | None = None,
                 layout_file: Path | None = None, input_gate_file: Path | None = None,
                 mouse_mode: str = "toggle") -> None:
        import openvr

        if mouse_mode not in ("toggle", "gaze"):
            raise ValueError("VR mouse mode must be toggle or gaze")
        self._mouse_mode = mouse_mode
        self._hotkey = None
        self.openvr = openvr
        self.panel = panel
        self.settings = placement_settings(settings)
        self._default_settings = dict(self.settings)
        self._layout_file = Path(layout_file) if layout_file is not None else None
        if self._layout_file is not None and self._layout_file.exists():
            saved = json.loads(self._layout_file.read_text(encoding="utf-8"))
            self.settings = placement_settings(saved["placement"])
        self.system = openvr.init(openvr.VRApplication_Overlay)
        self.handle = None
        self.overlay_api = None
        self._closed = False
        self._texture = None
        self._anchored = False
        self._visible = True
        self._mouse = None
        self._input_gate = None
        self._mouse_point = None
        self._mouse_pressed = False
        self._pressed_target = None
        self._manipulation = None
        try:
            self.overlay_api = openvr.VROverlay()
            # pyopenvr returns the handle and raises on native OpenVR errors.
            self.handle = self.overlay_api.createOverlay("growler.ew.control", "Growler EW Control")
            self.overlay_api.setOverlayWidthInMeters(self.handle, self.settings["width_m"])
            self.overlay_api.setOverlayInputMethod(self.handle, openvr.VROverlayInputMethod_Mouse)
            mouse_scale = openvr.HmdVector2_t()
            mouse_scale.v[0] = float(panel.width())
            mouse_scale.v[1] = float(panel.height())
            self.overlay_api.setOverlayMouseScale(self.handle, mouse_scale)
            bounds = openvr.VRTextureBounds_t()
            bounds.uMin, bounds.vMin, bounds.uMax, bounds.vMax = 0.0, 1.0, 1.0, 0.0
            self.overlay_api.setOverlayTextureBounds(self.handle, bounds)
            self._texture = OverlayTexture()
            self._input_gate = DcsInputGate(input_gate_file)
            self._mouse = PhysicalMouse(self._input_gate, activation=mouse_mode)
            if mouse_mode == "toggle":
                from .vr_hotkey import CaptureHotkey
                self._hotkey = CaptureHotkey(self.toggle_mouse_capture)
            self.recenter()
            self.update_texture()
            if self._anchored:
                self.overlay_api.showOverlay(self.handle)
        except Exception:
            try:
                self.close()
            except Exception:
                pass
            raise

    def recenter(self) -> bool:
        origin = self.openvr.VRCompositor().getTrackingSpace()
        # pyopenvr allocates a pose array when passed a list sentinel.
        poses = self.system.getDeviceToAbsoluteTrackingPose(origin, 0.0, [])
        pose = poses[self.openvr.k_unTrackedDeviceIndex_Hmd]
        if not pose.bPoseIsValid or not pose.bDeviceIsConnected:
            return False
        self._anchor_head = [list(row) for row in pose.mDeviceToAbsoluteTracking.m]
        self._origin = origin
        self._manipulation = None
        self._apply_placement(self.settings)
        self._anchored = True
        return True

    def _apply_placement(self, settings):
        self.settings = dict(settings)
        transform = kneeboard_transform(self._anchor_head, self.settings)
        matrix = self.openvr.HmdMatrix34_t()
        for row in range(3):
            for column in range(4):
                matrix.m[row][column] = transform[row][column]
        self.overlay_api.setOverlayWidthInMeters(self.handle, self.settings["width_m"])
        self.overlay_api.setOverlayTransformAbsolute(self.handle, self._origin, matrix)
        self._pose = transform

    def _save_layout(self):
        if self._layout_file is not None:
            self._layout_file.parent.mkdir(parents=True, exist_ok=True)
            temporary = self._layout_file.with_name(self._layout_file.stem + ".saving.local.json")
            temporary.write_text(json.dumps({"version": 1, "placement": self.settings}, indent=2) + "\n", encoding="utf-8")
            temporary.replace(self._layout_file)

    def reset_layout(self):
        self.settings = dict(self._default_settings)
        self._manipulation = None
        if self._anchored:
            self._apply_placement(self.settings)
        self._save_layout()

    def update_texture(self) -> None:
        image = self.panel.grab().toImage().convertToFormat(QImage.Format.Format_RGBA8888)
        image.setDevicePixelRatio(1.0)
        if self._mouse_point is not None:
            painter = QPainter(image)
            sx, sy = image.width() / self.panel.width(), image.height() / self.panel.height()
            p = QPointF(self._mouse_point[0] * sx, self._mouse_point[1] * sy)
            painter.setPen(QPen(QColor("#38e890"), 3))
            painter.drawEllipse(p, 9, 9)
            painter.end()
        if image.width() > 1920 or image.height() > 1080:
            image = image.scaled(1920, 1080, Qt.AspectRatioMode.KeepAspectRatio,
                                 Qt.TransformationMode.SmoothTransformation)
        self._texture.submit(image, self.overlay_api, self.handle, self.openvr)

    def poll_input(self) -> None:
        if not self._anchored and self.recenter() and self._visible:
            self.overlay_api.showOverlay(self.handle)
        self._poll_physical_mouse()
        event = self.openvr.VREvent_t()
        while True:
            available, event = self.overlay_api.pollNextOverlayEvent(self.handle, event)
            if not available:
                break
            event_type = event.eventType
            if event_type == self.openvr.VREvent_MouseButtonDown:
                self._dispatch_mouse(event, QEvent.Type.MouseButtonPress)
            elif event_type == self.openvr.VREvent_MouseButtonUp:
                self._dispatch_mouse(event, QEvent.Type.MouseButtonRelease)
            elif event_type == self.openvr.VREvent_MouseMove:
                self._dispatch_mouse(event, QEvent.Type.MouseMove)

    def _dispatch_mouse(self, event, event_type: QEvent.Type) -> None:
        mouse = event.data.mouse
        x, y = float(mouse.x), float(mouse.y)
        self._route_pointer(x, self.panel.height() - y, event_type)

    def _poll_physical_mouse(self):
        inside = False
        tracking = False
        if self._anchored and self._visible:
            poses = self.system.getDeviceToAbsoluteTrackingPose(self._origin, 0.0, [])
            pose = poses[self.openvr.k_unTrackedDeviceIndex_Hmd]
            tracking = bool(pose.bPoseIsValid and pose.bDeviceIsConnected)
            if tracking and self._mouse_mode == "gaze":
                m = pose.mDeviceToAbsoluteTracking.m
                params = self.openvr.VROverlayIntersectionParams_t()
                params.eOrigin = self._origin
                for i in range(3):
                    params.vSource.v[i] = m[i][3]
                    params.vDirection.v[i] = -m[i][2]
                inside, _ = self.overlay_api.computeOverlayIntersection(self.handle, params)
        eligible = tracking if self._mouse_mode == "toggle" else inside or self._manipulation is not None
        self._mouse.focus(eligible)
        if self._manipulation is not None and not self._mouse.active:
            self._manipulation = None
            self._save_layout()
        if self._mouse.active:
            point = self._mouse.panel_point(self.panel.width(), self.panel.height())
            self._route_pointer(*point, QEvent.Type.MouseMove)
        elif not self._mouse_pressed:
            self._mouse_point = None
        for kind, delta, screen_point in self._mouse.drain():
            if kind == "cancel":
                self._cancel_pointer()
                continue
            point = self._mouse.panel_point(self.panel.width(), self.panel.height(), screen_point)
            if kind == "wheel":
                self._route_wheel(*point, delta)
            else:
                event_type = {"move": QEvent.Type.MouseMove, "down": QEvent.Type.MouseButtonPress,
                              "up": QEvent.Type.MouseButtonRelease}[kind]
                self._route_pointer(*point, event_type)

    @property
    def mouse_capture_status(self):
        return self._mouse.capture_status if self._mouse is not None else "VR MOUSE · OFF"

    def _cancel_pointer(self):
        if isinstance(self._pressed_target, QAbstractButton):
            self._pressed_target.setDown(False)
        self._pressed_target = None
        self._mouse_pressed = False
        if self._manipulation is not None:
            self._manipulation = None
            self._save_layout()

    def release_mouse(self):
        self._mouse.release_until_lookaway()
        self._cancel_pointer()

    def toggle_mouse_capture(self):
        if self._visible and self._anchored and self._mouse_mode == "toggle":
            self._mouse.toggle_capture()

    def _placement_role(self, x, y):
        target = self.panel.childAt(QPoint(int(x), int(y)))
        while target is not None and target is not self.panel:
            role = target.property("vrPlacementRole")
            if role in ("move", "resize"):
                return role
            target = target.parentWidget()
        return None

    def _route_pointer(self, x, y, event_type):
        self._mouse_point = (x, y)
        role = self._placement_role(x, y)
        if event_type == QEvent.Type.MouseButtonPress and role:
            self._manipulation = {"role": role, "point": (x, y),
                                  "settings": dict(self.settings),
                                  "pose": [row[:] for row in self._pose]}
            return
        drag = self._manipulation
        if drag is not None:
            dx, dy = x - drag["point"][0], y - drag["point"][1]
            if event_type in (QEvent.Type.MouseMove, QEvent.Type.MouseButtonRelease):
                if drag["role"] == "move":
                    settings = moved_placement(drag["settings"], self._anchor_head,
                                               drag["pose"], dx, dy, self.panel.width())
                else:
                    settings = {**drag["settings"], "width_m": resized_width(
                        drag["settings"]["width_m"], dx, dy, self.panel.width(), self.panel.height())}
                self._apply_placement(settings)
                self._mouse_point = drag["point"]
            if event_type == QEvent.Type.MouseButtonRelease:
                self._manipulation = None
                self._save_layout()
            return
        self._send_mouse(x, y, event_type)

    def _route_wheel(self, x, y, delta):
        if self._manipulation is not None or self._placement_role(x, y) in ("move", "resize"):
            settings = dict(self.settings)
            settings["width_m"] = bounded("width_m", settings["width_m"] * math.exp(delta / 1200))
            self._apply_placement(settings)
            if self._manipulation is not None:
                self._manipulation["settings"]["width_m"] = settings["width_m"]
            self._save_layout()
            return
        self._send_wheel(x, y, delta)

    def _send_mouse(self, x, y, event_type):
        x = max(0, min(self.panel.width() - 1, int(x)))
        y = max(0, min(self.panel.height() - 1, int(y)))
        panel_point = QPoint(x, y)
        target = self.panel.childAt(panel_point) or self.panel
        candidate = target
        while candidate is not None and candidate is not self.panel:
            if isinstance(candidate, (QAbstractButton, QTabBar)):
                target = candidate
                break
            candidate = candidate.parentWidget()
        if event_type == QEvent.Type.MouseButtonPress:
            self._pressed_target = target
            self._mouse_pressed = True
        elif self._pressed_target is not None:
            target = self._pressed_target
        local = target.mapFrom(self.panel, panel_point)
        button = Qt.MouseButton.NoButton if event_type == QEvent.Type.MouseMove else Qt.MouseButton.LeftButton
        if event_type == QEvent.Type.MouseButtonRelease:
            self._mouse_pressed = False
            self._pressed_target = None
        buttons = Qt.MouseButton.LeftButton if self._mouse_pressed else Qt.MouseButton.NoButton
        qt_event = QMouseEvent(event_type, QPointF(local), button, buttons,
                               Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(target, qt_event)

    def _send_wheel(self, x, y, delta):
        point = QPoint(int(x), int(y))
        target = self.panel.childAt(point) or self.panel
        candidate = target
        while candidate is not None and candidate is not self.panel:
            if isinstance(candidate, QAbstractScrollArea):
                target = candidate.viewport()
                break
            candidate = candidate.parentWidget()
        local = target.mapFrom(self.panel, point)
        wheel = QWheelEvent(QPointF(local), QPointF(target.mapToGlobal(local)), QPoint(),
                            QPoint(0, delta), Qt.MouseButton.NoButton,
                            Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
        QApplication.sendEvent(target, wheel)

    def set_visible(self, visible: bool) -> None:
        self._visible = visible
        if not visible:
            if self._manipulation is not None:
                self._manipulation = None
                self._save_layout()
            if isinstance(self._pressed_target, QAbstractButton):
                self._pressed_target.setDown(False)
            self._pressed_target = None
            self._mouse_pressed = False
            self._mouse_point = None
            self._mouse.release_until_lookaway()
            self._mouse.focus(False)
        if visible and self._anchored:
            self.overlay_api.showOverlay(self.handle)
        else:
            self.overlay_api.hideOverlay(self.handle)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._hotkey is not None:
            self._hotkey.close()
        if self._manipulation is not None:
            self._manipulation = None
            try:
                self._save_layout()
            except OSError:
                pass  # Always remove the input hook, even if layout storage fails.
        if self._mouse is not None:
            self._mouse.close()
        if self._input_gate is not None:
            self._input_gate.close()
        try:
            if self.overlay_api is not None and self.handle is not None:
                try:
                    self.overlay_api.hideOverlay(self.handle)
                finally:
                    self.overlay_api.destroyOverlay(self.handle)
        finally:
            try:
                if self._texture is not None:
                    self._texture.close()
            finally:
                self.openvr.shutdown()
