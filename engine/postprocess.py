"""Floating-point HDR render target and separable Gaussian bloom.

If the driver cannot provide a complete float framebuffer, ``ok`` is False and
the renderer draws straight to the window instead of failing.
"""
from __future__ import annotations

import ctypes

from pyglet import gl
from pyglet.graphics.shader import Shader, ShaderProgram

from engine import shaders


def _uint(value=0):
    return gl.GLuint(value)


def _check(status):
    return status == gl.GL_FRAMEBUFFER_COMPLETE


class Bloom:
    def __init__(self, width, height):
        self.ok = False
        self.scene_tex = self.scene_fbo = None
        self.depth_rb = None
        self.ping_tex = self.ping_fbo = None
        self.pong_tex = self.pong_fbo = None
        self.width = 0
        self.height = 0
        self.threshold = 0.95
        self.strength = 0.72
        self.exposure = 1.05
        self.enabled = True
        self.quads = {}
        try:
            self.bright = ShaderProgram(Shader(shaders.POST_VERT, "vertex"),
                                        Shader(shaders.BRIGHT_FRAG, "fragment"))
            self.blur = ShaderProgram(Shader(shaders.POST_VERT, "vertex"),
                                      Shader(shaders.BLUR_FRAG, "fragment"))
            self.composite = ShaderProgram(Shader(shaders.POST_VERT, "vertex"),
                                           Shader(shaders.COMPOSITE_FRAG, "fragment"))
            self.ok = True
            self.resize(width, height)
        except (KeyboardInterrupt, SystemExit):
            raise
        except BaseException as exc:  # pyglet ShaderException is a BaseException
            print(f"Orbitarium: bloom disabled ({exc})")
            self.ok = False

    # -- resources -------------------------------------------------------
    def _make_texture(self, width, height):
        tex = _uint()
        gl.glGenTextures(1, ctypes.byref(tex))
        gl.glBindTexture(gl.GL_TEXTURE_2D, tex)
        gl.glTexImage2D(gl.GL_TEXTURE_2D, 0, gl.GL_RGBA16F, width, height, 0,
                        gl.GL_RGBA, gl.GL_FLOAT, None)
        gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_MIN_FILTER, gl.GL_LINEAR)
        gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_MAG_FILTER, gl.GL_LINEAR)
        gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_WRAP_S, gl.GL_CLAMP_TO_EDGE)
        gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_WRAP_T, gl.GL_CLAMP_TO_EDGE)
        return tex

    def _make_fbo(self, tex):
        fbo = _uint()
        gl.glGenFramebuffers(1, ctypes.byref(fbo))
        gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, fbo)
        gl.glFramebufferTexture2D(gl.GL_FRAMEBUFFER, gl.GL_COLOR_ATTACHMENT0,
                                  gl.GL_TEXTURE_2D, tex, 0)
        return fbo

    def _release(self):
        for tex in (self.scene_tex, self.ping_tex, self.pong_tex):
            if tex is not None:
                gl.glDeleteTextures(1, ctypes.byref(tex))
        for fbo in (self.scene_fbo, self.ping_fbo, self.pong_fbo):
            if fbo is not None:
                gl.glDeleteFramebuffers(1, ctypes.byref(fbo))
        if self.depth_rb is not None:
            gl.glDeleteRenderbuffers(1, ctypes.byref(self.depth_rb))
        for quad in self.quads.values():
            try:
                quad.delete()
            except Exception:
                pass
        self.quads = {}
        self.scene_tex = self.scene_fbo = self.ping_tex = self.ping_fbo = None
        self.pong_tex = self.pong_fbo = None
        self.depth_rb = None

    def resize(self, width, height):
        if not self.ok:
            return
        width = max(2, int(width))
        height = max(2, int(height))
        if (width, height) == (self.width, self.height):
            return
        self._release()
        self.width, self.height = width, height
        half_w, half_h = max(1, width // 2), max(1, height // 2)
        self.scene_tex = self._make_texture(width, height)
        self.scene_fbo = self._make_fbo(self.scene_tex)
        self.depth_rb = _uint()
        gl.glGenRenderbuffers(1, ctypes.byref(self.depth_rb))
        gl.glBindRenderbuffer(gl.GL_RENDERBUFFER, self.depth_rb)
        gl.glRenderbufferStorage(gl.GL_RENDERBUFFER, gl.GL_DEPTH_COMPONENT24, width, height)
        gl.glFramebufferRenderbuffer(gl.GL_FRAMEBUFFER, gl.GL_DEPTH_ATTACHMENT,
                                     gl.GL_RENDERBUFFER, self.depth_rb)
        status = gl.glCheckFramebufferStatus(gl.GL_FRAMEBUFFER)
        self.ping_tex = self._make_texture(half_w, half_h)
        self.ping_fbo = self._make_fbo(self.ping_tex)
        status2 = gl.glCheckFramebufferStatus(gl.GL_FRAMEBUFFER)
        self.pong_tex = self._make_texture(half_w, half_h)
        self.pong_fbo = self._make_fbo(self.pong_tex)
        status3 = gl.glCheckFramebufferStatus(gl.GL_FRAMEBUFFER)
        gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, 0)
        self.ok = _check(status) and _check(status2) and _check(status3)
        if not self.ok:
            print("Orbitarium: float framebuffer incomplete; using direct rendering")
            self._release()
        else:
            self.half = (half_w, half_h)
            self.quads = {}
            for program in (self.bright, self.blur, self.composite):
                self.quads[id(program)] = program.vertex_list(
                    4, gl.GL_TRIANGLE_STRIP,
                    position=("f", (-1, -1, 1, -1, -1, 1, 1, 1)))

    # -- passes ----------------------------------------------------------
    def begin(self):
        if not self.ok:
            return False
        gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, self.scene_fbo)
        gl.glViewport(0, 0, self.width, self.height)
        gl.glClearColor(0.004, 0.007, 0.016, 1.0)
        gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
        return True

    def _draw_quad(self, program):
        quad = self.quads.get(id(program))
        if quad is not None:
            quad.draw(gl.GL_TRIANGLE_STRIP)

    def end(self):
        if not self.ok:
            return False
        gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, 0)
        gl.glViewport(0, 0, self.width, self.height)
        gl.glDisable(gl.GL_DEPTH_TEST)
        gl.glDisable(gl.GL_BLEND)

        if self.enabled:
            # Bright pass into the half-resolution ping buffer.
            gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, self.ping_fbo)
            gl.glViewport(0, 0, *self.half)
            self.bright.use()
            gl.glActiveTexture(gl.GL_TEXTURE0)
            gl.glBindTexture(gl.GL_TEXTURE_2D, self.scene_tex)
            self.bright["u_scene"] = 0
            self.bright["u_threshold"] = self.threshold
            self._draw_quad(self.bright)

            # Separable Gaussian: ping -> pong -> ping.
            self.blur.use()
            for direction, src_fbo, src_tex, dst_fbo, offset in (
                    ((1.0, 0.0), self.ping_fbo, self.ping_tex, self.pong_fbo, 1.0),
                    ((0.0, 1.0), self.pong_fbo, self.pong_tex, self.ping_fbo, 1.0)):
                gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, dst_fbo)
                gl.glViewport(0, 0, *self.half)
                gl.glActiveTexture(gl.GL_TEXTURE0)
                gl.glBindTexture(gl.GL_TEXTURE_2D, src_tex)
                self.blur["u_tex"] = 0
                self.blur["u_dir"] = (direction[0] / self.half[0] * offset,
                                      direction[1] / self.half[1] * offset)
                self._draw_quad(self.blur)

        if not self.enabled:
            # Keep the bloom texture black so the composite stays valid even
            # when the user turns glow off.
            gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, self.ping_fbo)
            gl.glViewport(0, 0, *self.half)
            gl.glClearColor(0.0, 0.0, 0.0, 1.0)
            gl.glClear(gl.GL_COLOR_BUFFER_BIT)

        # Composite to the window.
        gl.glBindFramebuffer(gl.GL_FRAMEBUFFER, 0)
        gl.glViewport(0, 0, self.width, self.height)
        self.composite.use()
        gl.glActiveTexture(gl.GL_TEXTURE1)
        gl.glBindTexture(gl.GL_TEXTURE_2D, self.ping_tex)
        self.composite["u_bloom"] = 1
        gl.glActiveTexture(gl.GL_TEXTURE0)
        gl.glBindTexture(gl.GL_TEXTURE_2D, self.scene_tex)
        self.composite["u_scene"] = 0
        self.composite["u_bloom_strength"] = self.strength if self.enabled else 0.0
        self.composite["u_exposure"] = self.exposure
        self._draw_quad(self.composite)
        gl.glActiveTexture(gl.GL_TEXTURE0)
        return True

    def close(self):
        try:
            self._release()
        finally:
            self.ok = False
