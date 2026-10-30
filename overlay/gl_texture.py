"""Keep one GPU texture alive instead of reloading PNG files every frame."""
import ctypes

from PySide6.QtGui import QOffscreenSurface, QOpenGLContext, QSurfaceFormat


class OverlayTexture:
    def __init__(self):
        from OpenGL import GL

        self.gl = GL
        self.texture = None
        self.size = None
        self.surface = QOffscreenSurface()
        self.context = QOpenGLContext()
        fmt = QSurfaceFormat()
        fmt.setRenderableType(QSurfaceFormat.RenderableType.OpenGL)
        fmt.setVersion(2, 1)
        self.context.setFormat(fmt)
        if not self.context.create():
            raise RuntimeError("Could not create the OpenGL texture context")
        self.surface.setFormat(self.context.format())
        self.surface.create()
        if not self.surface.isValid():
            raise RuntimeError("Could not create the overlay's offscreen surface")

    def submit(self, image, api, handle, openvr):
        if not self.context.makeCurrent(self.surface):
            raise RuntimeError("Could not activate the overlay texture context")
        gl = self.gl
        try:
            if self.texture is None:
                self.texture = int(gl.glGenTextures(1))
            gl.glBindTexture(gl.GL_TEXTURE_2D, self.texture)
            gl.glPixelStorei(gl.GL_UNPACK_ALIGNMENT, 1)
            gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_MIN_FILTER, gl.GL_LINEAR)
            gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_MAG_FILTER, gl.GL_LINEAR)
            gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_WRAP_S, gl.GL_CLAMP_TO_EDGE)
            gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_WRAP_T, gl.GL_CLAMP_TO_EDGE)
            # QImage rows start at the top. Convert to OpenGL bottom-up storage.
            flipped = image.mirrored(False, True)
            pixels = bytes(flipped.constBits())
            width, height = image.width(), image.height()
            if self.size != (width, height):
                gl.glTexImage2D(gl.GL_TEXTURE_2D, 0, gl.GL_RGBA8, width, height,
                                0, gl.GL_RGBA, gl.GL_UNSIGNED_BYTE, pixels)
                self.size = (width, height)
            else:
                gl.glTexSubImage2D(gl.GL_TEXTURE_2D, 0, 0, 0, width, height,
                                   gl.GL_RGBA, gl.GL_UNSIGNED_BYTE, pixels)
            gl.glFlush()
            descriptor = openvr.Texture_t()
            descriptor.handle = ctypes.c_void_p(self.texture)
            descriptor.eType = openvr.TextureType_OpenGL
            descriptor.eColorSpace = openvr.ColorSpace_Gamma
            api.setOverlayTexture(handle, descriptor)
        finally:
            self.context.doneCurrent()

    def close(self):
        try:
            if self.texture is not None and self.context.makeCurrent(self.surface):
                try:
                    self.gl.glDeleteTextures([self.texture])
                    self.texture = None
                finally:
                    self.context.doneCurrent()
        finally:
            self.surface.destroy()
