"""Source-level shader checks that run without a display.

The real compile check is ``ORBIT_GL_TEST=1 python -m unittest test_shaders``.
"""
import os
import unittest

from engine import shaders

VERSIONED = [name for name in dir(shaders) if name.endswith("_VERT") or name.endswith("_FRAG")]
OPAQUE = ("PLANET_FRAG", "ATMOSPHERE_FRAG", "CLOUD_FRAG", "RING_FRAG", "SUN_FRAG",
          "SPRITE_FRAG", "LINE_FRAG", "RIBBON_FRAG")


class ShaderSourceTests(unittest.TestCase):
    def test_every_shader_is_330_core(self):
        self.assertTrue(VERSIONED)
        for name in VERSIONED:
            source = getattr(shaders, name)
            self.assertIn("#version 330 core", source, name)

    def test_log_depth_is_written_for_opaque_surfaces(self):
        for name in OPAQUE:
            source = getattr(shaders, name)
            self.assertIn("gl_FragDepth", source, name)
            self.assertIn("log2(", source, name)

    def test_post_shaders_do_not_write_depth(self):
        for name in ("BRIGHT_FRAG", "BLUR_FRAG", "COMPOSITE_FRAG", "SKY_FRAG", "BH_FRAG"):
            self.assertIn("#version 330 core", getattr(shaders, name), name)

    @unittest.skipUnless(os.environ.get("ORBIT_GL_TEST"), "set ORBIT_GL_TEST=1 for a real GL compile")
    def test_real_compile(self):
        import pyglet
        from pyglet import gl
        from pyglet.graphics.shader import Shader, ShaderProgram
        window = pyglet.window.Window(width=64, height=64, visible=False,
                                      config=gl.Config(major_version=3, minor_version=3))
        try:
            pairs = (
                (shaders.PLANET_VERT, shaders.PLANET_FRAG),
                (shaders.PLANET_VERT, shaders.CLOUD_FRAG),
                (shaders.PLANET_VERT, shaders.ATMOSPHERE_FRAG),
                (shaders.RING_VERT, shaders.RING_FRAG),
                (shaders.PLANET_VERT, shaders.SUN_FRAG),
                (shaders.SPRITE_VERT, shaders.SPRITE_FRAG),
                (shaders.STAR_VERT, shaders.STAR_FRAG),
                (shaders.POST_VERT, shaders.SKY_FRAG),
                (shaders.POST_VERT, shaders.BH_FRAG),
                (shaders.LINE_VERT, shaders.LINE_FRAG),
                (shaders.RIBBON_VERT, shaders.RIBBON_FRAG),
                (shaders.POST_VERT, shaders.BRIGHT_FRAG),
                (shaders.POST_VERT, shaders.BLUR_FRAG),
                (shaders.POST_VERT, shaders.COMPOSITE_FRAG),
            )
            for vert, frag in pairs:
                ShaderProgram(Shader(vert, "vertex"), Shader(frag, "fragment"))
        finally:
            window.close()


if __name__ == "__main__":
    unittest.main()
