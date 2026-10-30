"""SteamVR/OpenVR compositor overlay host for the Qt panel."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QImage, QMouseEvent, QPainter, QPen, QWheelEvent
from PySide6.QtWidgets import QApplication, QAbstractButton, QAbstractScrollArea, QTabBar, QWidget

from .gl_texture import OverlayTexture
from .vr_pose import kneeboard_transform, placement_settings
from .vr_mouse import PhysicalMouse


class SteamVrOverlay:
    def __init__(self, panel: QWidget, settings: dict | None = None) -> None:
        import openvr

        self.openvr = openvr
        self.panel = panel
        self.settings = placement_settings(settings)
        self.system = openvr.init(openvr.VRApplication_Overlay)
        self.handle = None
        self.overlay_api = None
        self._closed = False
        self._texture = None
        self._anchored = False
        self._visible = True
        self._mouse = None
        self._mouse_point = None
        self._mouse_pressed = False
        self._pressed_target = None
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
            self._mouse = PhysicalMouse()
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
        transform = kneeboard_transform(pose.mDeviceToAbsoluteTracking.m, self.settings)
        matrix = self.openvr.HmdMatrix34_t()
        for row in range(3):
            for column in range(4):
                matrix.m[row][column] = transform[row][column]
        self.overlay_api.setOverlayTransformAbsolute(self.handle, origin, matrix)
        self._origin = origin
        self._anchored = True
        return True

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
        self._send_mouse(x, self.panel.height() - y, event_type)

    def _poll_physical_mouse(self):
        inside = False
        if self._anchored and self._visible:
            poses = self.system.getDeviceToAbsoluteTrackingPose(self._origin, 0.0, [])
            pose = poses[self.openvr.k_unTrackedDeviceIndex_Hmd]
            if pose.bPoseIsValid:
                m = pose.mDeviceToAbsoluteTracking.m
                params = self.openvr.VROverlayIntersectionParams_t()
                params.eOrigin = self._origin
                for i in range(3):
                    params.vSource.v[i] = m[i][3]
                    params.vDirection.v[i] = -m[i][2]
                inside, _ = self.overlay_api.computeOverlayIntersection(self.handle, params)
        self._mouse.focus(inside)
        if self._mouse.active:
            self._mouse_point = self._mouse.panel_point(self.panel.width(), self.panel.height())
            self._send_mouse(*self._mouse_point, QEvent.Type.MouseMove)
        elif not self._mouse_pressed:
            self._mouse_point = None
        for kind, delta in self._mouse.drain():
            point = self._mouse_point or (self.panel.width() / 2, self.panel.height() / 2)
            if kind == "wheel":
                self._send_wheel(*point, delta)
            else:
                event_type = QEvent.Type.MouseButtonPress if kind == "down" else QEvent.Type.MouseButtonRelease
                self._send_mouse(*point, event_type)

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
        if visible and self._anchored:
            self.overlay_api.showOverlay(self.handle)
        else:
            self.overlay_api.hideOverlay(self.handle)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._mouse is not None:
            self._mouse.close()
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
