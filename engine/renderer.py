"""Orbitarium's OpenGL 3.3 renderer.

The atlas window writes a small JSON scene document; this process draws it in
real time.  It degrades to direct rendering if HDR post-processing is not
available, and it never requires a texture, normal map or audio device.
"""
from __future__ import annotations

import json
import math
import random
import sys
import time
import traceback
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pyglet
import pyglet.shapes
from pyglet import gl
from pyglet.graphics.shader import Shader, ShaderProgram

from engine import mathutil as m
from engine import shaders
from engine.camera import Camera
from engine.postprocess import Bloom

ASSETS = Path(__file__).resolve().parent.parent / "assets"
FAR = 1.0e7
NEAR = 1.0e-6
TAU = math.tau


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------
def parse_color(code, alpha=1.0):
    if isinstance(code, (tuple, list)):
        return tuple(code[:4]) if len(code) >= 4 else tuple(code[:3]) + (alpha,)
    try:
        text = str(code).lstrip("#")
        if len(text) == 3:
            text = "".join(c * 2 for c in text)
        return (int(text[0:2], 16) / 255.0, int(text[2:4], 16) / 255.0,
                int(text[4:6], 16) / 255.0, alpha)
    except (ValueError, IndexError):
        return (0.7, 0.8, 1.0, alpha)


def star_color(bv):
    """Colour for a B-V index, from hot blue-white to cool orange."""
    stops = ((-0.35, (0.62, 0.72, 1.00)), (0.00, (0.80, 0.86, 1.00)),
             (0.40, (1.00, 0.98, 0.94)), (0.85, (1.00, 0.90, 0.72)),
             (1.40, (1.00, 0.72, 0.52)), (2.00, (1.00, 0.58, 0.42)))
    bv = max(stops[0][0], min(stops[-1][0], bv))
    for (a, ca), (b, cb) in zip(stops, stops[1:]):
        if bv <= b:
            t = (bv - a) / (b - a) if b != a else 0.0
            return tuple(ca[i] + (cb[i] - ca[i]) * t for i in range(3))
    return stops[-1][1]


def sphere_mesh(rings=44, sectors=88):
    positions = []
    uvs = []
    indices = []
    for i in range(rings + 1):
        lat = -math.pi / 2 + math.pi * i / rings
        for j in range(sectors + 1):
            lon = TAU * j / sectors
            positions.extend((math.cos(lat) * math.sin(lon), math.sin(lat),
                              math.cos(lat) * math.cos(lon)))
            uvs.extend((j / sectors, i / rings))
    for i in range(rings):
        for j in range(sectors):
            a = i * (sectors + 1) + j
            b = a + 1
            c = a + sectors + 1
            d = c + 1
            indices.extend((a, c, b, b, c, d))
    return positions, uvs, indices


def ring_mesh(sectors=160):
    texcoords = []
    for k in range(sectors + 1):
        angle = TAU * k / sectors
        texcoords.extend((0.0, angle, 1.0, angle))
    return texcoords


def wire_mesh(rings=7, sectors=12, segments=40):
    points = []
    for i in range(1, rings):
        lat = -math.pi / 2 + math.pi * i / rings
        y = math.sin(lat)
        r = math.cos(lat)
        for k in range(segments):
            a = TAU * k / segments
            b = TAU * (k + 1) / segments
            points.extend((r * math.sin(a), y, r * math.cos(a),
                           r * math.sin(b), y, r * math.cos(b)))
    for k in range(sectors):
        lon = TAU * k / sectors
        for i in range(segments):
            a = -math.pi / 2 + math.pi * i / segments
            b = -math.pi / 2 + math.pi * (i + 1) / segments
            points.extend((math.cos(a) * math.sin(lon), math.sin(a), math.cos(a) * math.cos(lon),
                           math.cos(b) * math.sin(lon), math.sin(b), math.cos(b) * math.cos(lon)))
    return points


def lerp(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


class SafeProgram(ShaderProgram):
    """Shader program that tolerates uniforms the driver optimised away."""

    def __init__(self, vert, frag):
        super().__init__(vert, frag)
        self._missing = set()

    def __setitem__(self, name, value):
        try:
            super().__setitem__(name, value)
        except (KeyboardInterrupt, SystemExit):
            raise
        except BaseException:
            # pyglet's ShaderException derives from BaseException, not Exception.
            if name not in self._missing:
                self._missing.add(name)
                print(f"Orbitarium: uniform {name} not active", file=sys.stderr)


# ---------------------------------------------------------------------------
# renderer window
# ---------------------------------------------------------------------------
class Renderer(pyglet.window.Window):
    def __init__(self, scene_path=None, width=1180, height=800):
        config = gl.Config(double_buffer=True, depth_size=24,
                           major_version=3, minor_version=3)
        super().__init__(width=width, height=height, resizable=True,
                         caption="Orbitarium · 3D view", config=config)
        self.scene_path = Path(scene_path) if scene_path else None
        self.assets = ASSETS
        self.camera = Camera(fov=55.0)
        self.camera.set_limits(2e-6, 4500.0)
        self.camera.focus((0, 0, 0), 3.0)
        self.camera.target = (0, 0, 0)
        self.camera.distance = 3.0
        self.time = 0.0
        self.blend = 0.0
        self.scale_target = 0.0
        self.doc = {}
        self.doc_stamp = None
        self.revision = None
        self.focus_key = None
        self.first_focus = True
        self.keys = set()
        self.hud_visible = True
        self.show_bloom = True
        self.show_clouds = True
        self.show_atmospheres = True
        self.show_rings = True
        self.show_milky_way = True
        self.show_starfield = True
        self.mouse_sensitivity = 1.0
        self.invert_y = False
        self.compare_override = None
        self.free_fly_override = None
        self._doc_free_fly = False
        self.orbit_speed = 1.0
        self.dynamic = []
        self.line_lists = []
        self.trail_lists = []
        self.overlay_lists = []
        self._trail_lists = []
        self._doc_hud = True
        self.textures = {}
        self.texture_failures = set()
        self.gl_error_reported = False
        self.fps = 0.0
        self._fps_time = time.monotonic()
        self._fps_frames = 0
        self._shader_ok = True

        # meshes
        self.positions, self.uvs, self.indices = sphere_mesh()
        self.ring_uvs = ring_mesh()
        self.wire_points = wire_mesh()
        self._programs()
        self._meshes()
        self._stars()
        self._labels()
        self._load_scene(force=True)
        self.bloom = Bloom(width, height)
        self._apply_settings(self.doc.get("settings") or {})
        print(f"Orbitarium renderer: OpenGL {gl.gl_info.get_version()} | "
              f"bloom={'on' if self.bloom.ok and self.show_bloom else 'off'} | shaders=ok", flush=True)
        gl.glEnable(gl.GL_DEPTH_TEST)
        gl.glDepthFunc(gl.GL_LEQUAL)
        gl.glEnable(gl.GL_PROGRAM_POINT_SIZE)
        pyglet.clock.schedule_interval(self.update, 1 / 60)

    # -- construction ----------------------------------------------------
    def _program(self, vert, frag):
        program = SafeProgram(Shader(vert, "vertex"), Shader(frag, "fragment"))
        return program

    def _programs(self):
        try:
            self.planet = self._program(shaders.PLANET_VERT, shaders.PLANET_FRAG)
            self.clouds = self._program(shaders.PLANET_VERT, shaders.CLOUD_FRAG)
            self.atmosphere = self._program(shaders.PLANET_VERT, shaders.ATMOSPHERE_FRAG)
            self.ring = self._program(shaders.RING_VERT, shaders.RING_FRAG)
            self.sun = self._program(shaders.PLANET_VERT, shaders.SUN_FRAG)
            self.sprite = self._program(shaders.SPRITE_VERT, shaders.SPRITE_FRAG)
            self.stars = self._program(shaders.STAR_VERT, shaders.STAR_FRAG)
            self.sky = self._program(shaders.POST_VERT, shaders.SKY_FRAG)
            self.bh = self._program(shaders.POST_VERT, shaders.BH_FRAG)
            self.line = self._program(shaders.LINE_VERT, shaders.LINE_FRAG)
            self.ribbon = self._program(shaders.RIBBON_VERT, shaders.RIBBON_FRAG)
        except (KeyboardInterrupt, SystemExit):
            raise
        except BaseException as exc:
            self._shader_ok = False
            print("Orbitarium: shader compilation failed:", exc, file=sys.stderr)
            raise

    def _meshes(self):
        pos = self.positions
        uv = self.uvs
        idx = self.indices
        self.sphere_planet = self.planet.vertex_list_indexed(
            len(pos) // 3, gl.GL_TRIANGLES, indices=idx,
            position=("f", pos), normal=("f", pos), texcoord=("f", uv))
        self.sphere_atmo = self.atmosphere.vertex_list_indexed(
            len(pos) // 3, gl.GL_TRIANGLES, indices=idx,
            position=("f", pos), normal=("f", pos), texcoord=("f", uv))
        self.sphere_clouds = self.clouds.vertex_list_indexed(
            len(pos) // 3, gl.GL_TRIANGLES, indices=idx,
            position=("f", pos), normal=("f", pos), texcoord=("f", uv))
        self.sphere_sun = self.sun.vertex_list_indexed(
            len(pos) // 3, gl.GL_TRIANGLES, indices=idx,
            position=("f", pos), normal=("f", pos), texcoord=("f", uv))
        self.ring_list = self.ring.vertex_list(len(self.ring_uvs) // 2, gl.GL_TRIANGLE_STRIP,
                                               texcoord=("f", self.ring_uvs))
        quad = (-1, -1, 1, -1, -1, 1, 1, 1)
        self.sprite_quad = self.sprite.vertex_list(4, gl.GL_TRIANGLE_STRIP,
                                                   position=("f", quad))
        self.sky_quad = self.sky.vertex_list(4, gl.GL_TRIANGLE_STRIP,
                                             position=("f", quad))
        self.bh_quad = self.bh.vertex_list(4, gl.GL_TRIANGLE_STRIP,
                                           position=("f", quad))
        wire = self.wire_points
        colors = []
        for _ in range(len(wire) // 3):
            colors.extend((0.55, 0.82, 1.0, 0.9))
        self.wire_list = self.line.vertex_list(len(wire) // 3, gl.GL_LINES,
                                               position=("f", wire),
                                               position_true=("f", wire),
                                               color=("f", colors))

    def _stars(self):
        rng = random.Random(1701)
        positions = []
        colors = []
        sizes = []
        for _ in range(2600):
            z = rng.uniform(-1.0, 1.0)
            phi = rng.uniform(0, TAU)
            r = math.sqrt(max(0.0, 1 - z * z))
            radius = 5200.0
            positions.extend((radius * r * math.cos(phi), radius * z,
                              radius * r * math.sin(phi)))
            bv = rng.gauss(0.55, 0.55)
            bv = max(-0.35, min(1.9, bv))
            col = star_color(bv)
            brightness = 0.35 + 0.65 * (rng.random() ** 2.4)
            colors.extend((*col, brightness))
            sizes.append(0.8 + 2.8 * (brightness ** 2.1))
        self.star_list = self.stars.vertex_list(
            len(positions) // 3, gl.GL_POINTS,
            position=("f", positions), color=("f", colors), size=("f", sizes))

    def _labels(self):
        def label(size, color, anchor_y="top"):
            return pyglet.text.Label("", font_size=size, color=color,
                                     anchor_x="left", anchor_y=anchor_y)
        self.lbl_title = label(15, (137, 243, 212, 235))
        self.lbl_heading = label(12, (236, 242, 255, 235))
        self.lbl_date = label(11, (180, 196, 224, 225))
        self.lbl_note = label(10, (160, 178, 208, 210), "bottom")
        self.lbl_help = label(10, (150, 168, 198, 200), "bottom")
        self.lbl_stats = label(10, (150, 168, 198, 200), "bottom")
        self.lbl_caption = pyglet.text.Label("", font_size=11, color=(240, 225, 190, 230),
                                             anchor_x="center", anchor_y="bottom", width=760,
                                             multiline=True)
        self.hud_scrim = pyglet.shapes.Rectangle(0, 0, 520, 112, color=(2, 5, 12))
        self.hud_scrim.opacity = 185

    # -- scene ------------------------------------------------------------
    def _load_scene(self, force=False):
        if self.scene_path is None:
            return
        try:
            stamp = self.scene_path.stat().st_mtime_ns
        except OSError:
            return
        if not force and stamp == self.doc_stamp:
            return
        try:
            doc = json.loads(self.scene_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        self.doc_stamp = stamp
        if not isinstance(doc, dict):
            return
        previous_focus = self.focus_key
        self.doc = doc
        self.focus_key = (doc.get("focus"), doc.get("focus_revision"), doc.get("scale"))
        target = 1.0 if doc.get("scale") == "true" else 0.0
        if self.first_focus or force:
            self.blend = target
        self.scale_target = target
        hud = bool(doc.get("hud", True))
        if hud != self._doc_hud:
            self.hud_visible = hud
            self._doc_hud = hud
        if self.compare_override is None:
            pass
        if doc.get("free_fly") != self._doc_free_fly:
            self._doc_free_fly = bool(doc.get("free_fly"))
            self.camera.set_free_fly(self._doc_free_fly)
        if self.first_focus or self.focus_key != previous_focus:
            self._apply_focus(instant=self.first_focus)
            self.first_focus = False
        self._apply_settings(doc.get("settings") or {})
        self._rebuild_dynamic()

    def _apply_settings(self, cfg):
        """Apply live options carried by the scene document."""
        if not isinstance(cfg, dict):
            return
        self.show_bloom = bool(cfg.get("bloom", self.show_bloom))
        self.show_clouds = bool(cfg.get("clouds", self.show_clouds))
        self.show_atmospheres = bool(cfg.get("atmospheres", self.show_atmospheres))
        self.show_rings = bool(cfg.get("rings", self.show_rings))
        self.show_milky_way = bool(cfg.get("milky_way", self.show_milky_way))
        self.show_starfield = bool(cfg.get("starfield", self.show_starfield))
        self.mouse_sensitivity = m.clamp(float(cfg.get("mouse_sensitivity", 1.0)), 0.2, 3.0)
        self.invert_y = bool(cfg.get("invert_y", self.invert_y))
        self.camera.fov = m.clamp(float(cfg.get("fov", self.camera.fov)), 35.0, 90.0)
        self.camera.omega = m.clamp(float(cfg.get("damping", 1.0)) * 5.5, 2.2, 16.5)
        self.camera.speed_base = m.clamp(float(cfg.get("freefly_speed", 1.0)), 0.1, 20.0)
        if getattr(self, "bloom", None) is not None:
            self.bloom.enabled = self.show_bloom
            self.bloom.exposure = m.clamp(float(cfg.get("exposure", 1.05)), 0.5, 2.0)
            self.bloom.strength = m.clamp(float(cfg.get("bloom_strength", 0.72)), 0.0, 2.0)

    def _body(self, ident):
        for body in self.doc.get("bodies", []):
            if body.get("id") == ident:
                return body
        return None

    def _body_pos(self, body):
        return lerp(body.get("pos", (0, 0, 0)), body.get("pos_true", body.get("pos", (0, 0, 0))),
                    self.blend)

    def _body_radius(self, body):
        return (body.get("radius", 0.05) * (1 - self.blend)
                + body.get("radius_true", body.get("radius", 0.05)) * self.blend)

    def _apply_focus(self, instant=False):
        doc = self.doc
        distance = float(doc.get("focus_distance", 3.0) or 3.0)
        if doc.get("mode") == "blackhole":
            target = (0.0, 0.0, 0.0)
        else:
            body = self._body(doc.get("focus"))
            target = self._body_pos(body) if body else (0.0, 0.0, 0.0)
        self.camera.focus(target, distance)
        if instant:
            self.camera.target = target
            self.camera.distance = distance
            self.camera.distance_goal = distance

    def _rebuild_dynamic(self):
        for item in self.dynamic:
            try:
                item.delete()
            except Exception:
                pass
        self.dynamic = []
        self.line_lists = []
        self.trail_lists = []
        self.overlay_lists = []
        self._trail_lists = []
        self._build_lines()
        self._build_trails()
        self._build_overlays()

    def _line_group(self, points, points_true, colors, target, mode=gl.GL_LINES):
        if len(points) < 2:
            return
        position = []
        true = []
        color = []
        for p, pt, c in zip(points, points_true, colors):
            position.extend(p)
            true.extend(pt)
            color.extend(c)
        try:
            item = self.line.vertex_list(len(points), mode,
                                         position=("f", position),
                                         position_true=("f", true),
                                         color=("f", color))
            target.append(item)
            self.dynamic.append(item)
        except Exception:
            pass

    def _build_lines(self):
        for entry in self.doc.get("lines", []):
            points = entry.get("points") or []
            true = entry.get("points_true") or points
            if len(points) < 2 or len(true) != len(points):
                continue
            col = parse_color(entry.get("color", "#466f93"), 1.0)
            pairs = []
            true_pairs = []
            colors = []
            for i in range(len(points) - 1):
                pairs.extend((points[i], points[i + 1]))
                true_pairs.extend((true[i], true[i + 1]))
                colors.extend((col, col))
            self._line_group(pairs, true_pairs, colors, self.line_lists)

    def _build_trails(self):
        for entry in self.doc.get("trails", []):
            points = entry.get("points") or []
            true = entry.get("points_true") or points
            if len(points) < 2 or len(true) != len(points):
                continue
            col = parse_color(entry.get("color", "#7fc7e8"), 1.0)
            verts = []
            colors = []
            sides = []
            widths = []
            true_verts = []
            n = len(points) - 1
            for i in range(n):
                a, b = points[i], points[i + 1]
                ta, tb = true[i], true[i + 1]
                alpha0 = 0.05 + 0.95 * (i / max(1, n))
                alpha1 = 0.05 + 0.95 * ((i + 1) / max(1, n))
                for p, tp, alpha, side in ((a, ta, alpha0, -1.0), (a, ta, alpha0, 1.0),
                                           (b, tb, alpha1, -1.0), (b, tb, alpha1, -1.0),
                                           (a, ta, alpha0, 1.0), (b, tb, alpha1, 1.0)):
                    verts.extend(p)
                    true_verts.extend(tp)
                    colors.extend((col[0], col[1], col[2], alpha))
                    sides.append(side)
                    widths.append(2.2)
            try:
                item = self.ribbon.vertex_list(len(verts) // 3, gl.GL_TRIANGLES,
                                               position=("f", verts),
                                               position_true=("f", true_verts),
                                               color=("f", colors),
                                               side=("f", sides),
                                               width=("f", widths))
                self.trail_lists.append(item)
                self.dynamic.append(item)
            except Exception:
                pass

    def _build_overlays(self):
        for entry in self.doc.get("overlays", []):
            points = entry.get("points") or []
            true = entry.get("points_true") or points
            if len(points) < 2 or len(true) != len(points):
                continue
            col = parse_color(entry.get("color", "#4fd1c5"), 0.85)
            colors = [col] * len(points)
            self._line_group(points, true, colors, self.overlay_lists, gl.GL_LINE_STRIP)

    # -- per-frame --------------------------------------------------------
    def update(self, dt):
        try:
            self.time += dt
            self._load_scene()
            if not self.doc:
                return
            self.blend += (self.scale_target - self.blend) * min(1.0, dt * 3.2)
            if abs(self.scale_target - self.blend) < 1e-4:
                self.blend = self.scale_target
            body = self._body(self.doc.get("focus"))
            if body is not None and not self.camera.free_fly:
                self.camera.track(self._body_pos(body))
            nearest = self._nearest()
            if self.camera.free_fly:
                self.camera.fly_step(dt, self.keys, wheel=0.0, nearest=nearest)
            self.camera.update(dt)
            now = time.monotonic()
            self._fps_frames += 1
            if now - self._fps_time > 0.5:
                self.fps = self._fps_frames / (now - self._fps_time)
                self._fps_time = now
                self._fps_frames = 0
        except (KeyboardInterrupt, SystemExit):
            raise
        except BaseException:
            traceback.print_exc()

    def _nearest(self):
        eye = self.camera.position
        best = 1e9
        for body in self.doc.get("bodies", []):
            pos = self._body_pos(body)
            d = m.length(m.sub(eye, pos)) - self._body_radius(body)
            if d < best:
                best = d
        return max(best, 1e-6)

    # -- drawing ----------------------------------------------------------
    def on_draw(self):
        if not self.doc:
            self.clear()
            return
        try:
            hdr = False
            if getattr(self, "bloom", None) is not None and self.bloom.ok:
                hdr = self.bloom.begin()
            else:
                self.clear()
            if hdr:
                gl.glClearColor(0.004, 0.007, 0.016, 1.0)
                gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
            gl.glEnable(gl.GL_DEPTH_TEST)
            gl.glDepthFunc(gl.GL_LEQUAL)
            gl.glDepthMask(gl.GL_TRUE)

            forward, right, up = self.camera.basis()
            view = self.camera.view()
            aspect = max(0.2, self.width / max(1, self.height))
            proj = self.camera.projection(aspect, NEAR, FAR)
            eye = self.camera.position
            mode = self.doc.get("mode")

            if self.show_milky_way:
                self._draw_sky(forward, right, up, aspect)
            if mode == "blackhole":
                self._draw_black_hole(forward, right, up, aspect)
            else:
                if self.show_starfield:
                    self._draw_stars()
                self._draw_scene(eye, view, proj, aspect)
            if hdr:
                self.bloom.end()
            gl.glDisable(gl.GL_DEPTH_TEST)
            self._draw_hud()
        except (KeyboardInterrupt, SystemExit):
            raise
        except BaseException:
            traceback.print_exc()
            gl.glDisable(gl.GL_DEPTH_TEST)

    def _set_view(self, program, view, proj):
        program.use()
        program["u_view"] = view
        program["u_proj"] = proj
        program["u_far"] = FAR

    def _draw_sky(self, forward, right, up, aspect):
        prog = self.sky
        prog.use()
        gl.glDisable(gl.GL_DEPTH_TEST)
        gl.glDepthMask(gl.GL_FALSE)
        prog["u_forward"] = forward
        prog["u_right"] = right
        prog["u_up"] = up
        pole = tuple(self.doc.get("galactic_pole", (0.0, 0.6, 0.8)))
        center = tuple(self.doc.get("galactic_center", (0.0, -0.2, -1.0)))
        prog["u_gal_pole"] = pole
        prog["u_gal_center"] = center
        prog["u_tan_half"] = math.tan(math.radians(self.camera.fov) / 2.0)
        prog["u_aspect"] = aspect
        self.sky_quad.draw(gl.GL_TRIANGLE_STRIP)
        gl.glDepthMask(gl.GL_TRUE)

    def _draw_stars(self):
        prog = self.stars
        prog.use()
        gl.glDisable(gl.GL_DEPTH_TEST)
        gl.glDepthMask(gl.GL_FALSE)
        gl.glEnable(gl.GL_BLEND)
        gl.glBlendFunc(gl.GL_SRC_ALPHA, gl.GL_ONE)
        prog["u_view"] = self.camera.view()
        prog["u_proj"] = self.camera.projection(max(0.2, self.width / max(1, self.height)),
                                                NEAR, FAR)
        prog["u_scale"] = max(0.7, self.height / 800.0)
        self.star_list.draw(gl.GL_POINTS)
        gl.glDepthMask(gl.GL_TRUE)

    def _draw_scene(self, eye, view, proj, aspect):
        sun = self._body("sun")
        sun_pos = self._body_pos(sun) if sun else (0.0, 0.0, 0.0)
        bodies = self.doc.get("bodies", [])
        deep = [b for b in bodies if b.get("type") in ("galaxy", "nebula", "exoplanet", "object")]
        solid = [b for b in bodies if b.get("type") not in ("galaxy", "nebula", "exoplanet", "object")]

        self._draw_trails(view, proj)
        self._draw_overlays(view, proj)
        self._draw_lines(view, proj)
        for body in solid:
            pos = self._body_pos(body)
            radius = self._body_radius(body)
            if body.get("id") == "sun" or body.get("type") == "star":
                self._draw_sun(body, pos, radius, eye, view, proj)
                continue
            sun_dir = m.normalize(m.sub(sun_pos, pos), (0.0, 0.0, 1.0))
            self._draw_planet(body, pos, radius, sun_dir, eye, view, proj)
            if body.get("clouds") and self.show_clouds:
                self._draw_clouds(body, pos, radius, sun_dir, eye, view, proj)
            rings = body.get("rings")
            if rings and self.show_rings:
                self._draw_rings(body, pos, radius, sun_dir, view, proj)
            atmosphere = body.get("atmosphere")
            if atmosphere and self.show_atmospheres:
                self._draw_atmosphere(body, pos, radius, sun_dir, eye, view, proj)
            if self._compare_enabled() and body.get("id") == self.doc.get("focus") \
                    and body.get("id") != "earth" and body.get("radius_km", 0) > 0:
                self._draw_compare(body, pos, radius, view, proj)
        self._draw_deep(deep, eye, view, proj, aspect)
        gl.glDisable(gl.GL_BLEND)
        gl.glDepthMask(gl.GL_TRUE)

    # -- object passes ----------------------------------------------------
    def _draw_planet(self, body, pos, radius, sun_dir, eye, view, proj):
        if radius <= 0:
            return
        self._set_view(self.planet, view, proj)
        prog = self.planet
        model = m.multiply(m.translation(pos), m.multiply(
            m.rotation_z(math.radians(body.get("axial_tilt", 0.0) or 0.0)),
            m.multiply(m.rotation_y(self._spin(body)), m.scaling(radius))))
        prog["u_model"] = model
        prog["u_model_inv"] = m.inverse_affine(model)
        prog["u_base"] = parse_color(body.get("color", "#b9c8df"))[:3]
        prog["u_atmo"] = (parse_color(body.get("atmosphere") or "#000000")[:3]
                           if self.show_atmospheres else (0.0, 0.0, 0.0))
        prog["u_sun_dir"] = sun_dir
        prog["u_camera"] = eye
        prog["u_time"] = self.time
        ident = body.get("id")
        prog["u_spec_strength"] = (0.45 if ident == "earth" else 0.9) if body.get("night") else 0.0
        prog["u_night_lights"] = 1 if body.get("night") else 0
        prog["u_albedo"] = 0.85 if ident == "moon" else 1.0
        if body.get("texture"):
            prog["u_bump"] = 0.35 if ident == "moon" else 0.55 if ident == "earth" else 0.9
        else:
            prog["u_bump"] = 0.0
        kind = 1 if body.get("bands") else 2 if body.get("icy") else 0
        prog["u_kind"] = kind
        rings = body.get("rings") or {}
        prog["u_has_rings"] = 1 if rings and self.show_rings else 0
        prog["u_ring_inner"] = float(rings.get("inner", 1.3) or 1.3)
        prog["u_ring_outer"] = float(rings.get("outer", 2.2) or 2.2)
        prog["u_alpha"] = 1.0
        self._bind_maps(prog, body)
        gl.glEnable(gl.GL_DEPTH_TEST)
        gl.glDepthMask(gl.GL_TRUE)
        gl.glDisable(gl.GL_BLEND)
        self.sphere_planet.draw(gl.GL_TRIANGLES)

    def _draw_clouds(self, body, pos, radius, sun_dir, eye, view, proj):
        self._set_view(self.clouds, view, proj)
        prog = self.clouds
        model = m.multiply(m.translation(pos), m.multiply(
            m.rotation_z(math.radians(body.get("axial_tilt", 0.0) or 0.0)),
            m.multiply(m.rotation_y(self._spin(body) * 1.08),
                       m.scaling(radius * 1.012))))
        prog["u_model"] = model
        prog["u_sun_dir"] = sun_dir
        prog["u_camera"] = eye
        prog["u_time"] = self.time
        prog["u_alpha"] = 0.72 if body.get("id") == "earth" else 0.95
        prog["u_base"] = (0.95, 0.97, 1.0)
        gl.glEnable(gl.GL_BLEND)
        gl.glBlendFunc(gl.GL_SRC_ALPHA, gl.GL_ONE_MINUS_SRC_ALPHA)
        gl.glDepthMask(gl.GL_FALSE)
        gl.glEnable(gl.GL_DEPTH_TEST)
        self.sphere_clouds.draw(gl.GL_TRIANGLES)
        gl.glDepthMask(gl.GL_TRUE)

    def _spin(self, body):
        hours = float(body.get("spin_hours", 0.0) or 0.0)
        if not hours:
            return 0.0
        return (self.time / (hours * 1800.0)) * math.pi

    def _draw_rings(self, body, pos, radius, sun_dir, view, proj):
        rings = body.get("rings") or {}
        inner = float(rings.get("inner", 1.3) or 1.3)
        outer = float(rings.get("outer", 2.2) or 2.2)
        if outer <= inner or radius <= 0:
            return
        self._set_view(self.ring, view, proj)
        prog = self.ring
        model = m.multiply(m.translation(pos), m.multiply(
            m.rotation_z(math.radians(body.get("axial_tilt", 0.0) or 0.0)),
            m.scaling(radius)))
        prog["u_model"] = model
        prog["u_model_inv"] = m.inverse_affine(model)
        prog["u_inner"] = inner
        prog["u_outer"] = outer
        prog["u_base"] = parse_color(rings.get("color", "#e6d3a6"))[:3]
        prog["u_sun_dir"] = sun_dir
        prog["u_camera"] = self.camera.position
        prog["u_far"] = FAR
        prog["u_alpha"] = 0.92
        gl.glEnable(gl.GL_BLEND)
        gl.glBlendFunc(gl.GL_SRC_ALPHA, gl.GL_ONE_MINUS_SRC_ALPHA)
        gl.glDepthMask(gl.GL_FALSE)
        gl.glEnable(gl.GL_POLYGON_OFFSET_FILL)
        gl.glPolygonOffset(-1.0, -1.0)
        self.ring_list.draw(gl.GL_TRIANGLE_STRIP)
        gl.glDisable(gl.GL_POLYGON_OFFSET_FILL)
        gl.glDepthMask(gl.GL_TRUE)

    def _draw_atmosphere(self, body, pos, radius, sun_dir, eye, view, proj):
        self._set_view(self.atmosphere, view, proj)
        prog = self.atmosphere
        height = 1.040 if body.get("bands") else 1.022
        model = m.multiply(m.translation(pos),
                           m.multiply(m.rotation_z(math.radians(body.get("axial_tilt", 0.0) or 0.0)),
                                      m.scaling(radius * height)))
        prog["u_model"] = model
        prog["u_atmo"] = parse_color(body.get("atmosphere") or "#5b9dff")[:3]
        prog["u_sun_dir"] = sun_dir
        prog["u_camera"] = eye
        prog["u_strength"] = 0.50 if body.get("id") == "earth" else 0.65
        prog["u_alpha"] = 0.30 if body.get("id") == "earth" else 0.38
        gl.glEnable(gl.GL_BLEND)
        gl.glBlendFunc(gl.GL_SRC_ALPHA, gl.GL_ONE)
        gl.glDepthMask(gl.GL_FALSE)
        self.sphere_atmo.draw(gl.GL_TRIANGLES)
        gl.glDepthMask(gl.GL_TRUE)

    def _draw_sun(self, body, pos, radius, eye, view, proj):
        if radius <= 0:
            return
        self._set_view(self.sun, view, proj)
        prog = self.sun
        model = m.multiply(m.translation(pos),
                           m.multiply(m.rotation_y(self.time * 0.02), m.scaling(radius)))
        prog["u_model"] = model
        prog["u_camera"] = eye
        prog["u_time"] = self.time
        gl.glDisable(gl.GL_BLEND)
        gl.glDepthMask(gl.GL_TRUE)
        self.sphere_sun.draw(gl.GL_TRIANGLES)
        self._draw_sprite(pos, radius * 4.2, parse_color(body.get("color", "#ffbe65"))[:3],
                          0, 0.85, view, proj)

    def _draw_deep(self, bodies, eye, view, proj, aspect):
        if not bodies:
            return
        for body in bodies:
            pos = self._body_pos(body)
            radius = self._body_radius(body)
            ident = body.get("id")
            distance = m.length(m.sub(eye, pos))
            fade_start = float(body.get("fade_start", 0.0) or 0.0)
            fade_end = float(body.get("fade_end", fade_start + 1.0) or fade_start + 1.0)
            alpha = 1.0
            if ident != self.doc.get("focus"):
                if distance < fade_start:
                    alpha = 0.0
                elif distance < fade_end:
                    alpha = (distance - fade_start) / max(fade_end - fade_start, 1e-4)
            if alpha <= 0.01:
                continue
            kind = {"galaxy": 1, "nebula": 2, "exoplanet": 3}.get(body.get("type"), 0)
            color = parse_color(body.get("color", "#dbb4f4"))[:3]
            size = max(radius, 0.035 if kind == 3 else 0.35)
            self._draw_sprite(pos, size, color, kind, alpha, view, proj)

    def _draw_sprite(self, pos, size, color, kind, alpha, view, proj):
        prog = self.sprite
        prog.use()
        prog["u_view"] = view
        prog["u_proj"] = proj
        forward, right, up = self.camera.basis()
        prog["u_center"] = pos
        prog["u_right"] = right
        prog["u_up"] = up
        prog["u_size"] = size
        prog["u_base"] = color
        prog["u_kind"] = kind
        prog["u_alpha"] = alpha
        prog["u_time"] = self.time
        prog["u_far"] = FAR
        gl.glEnable(gl.GL_BLEND)
        gl.glBlendFunc(gl.GL_SRC_ALPHA, gl.GL_ONE)
        gl.glDepthMask(gl.GL_FALSE)
        gl.glDisable(gl.GL_DEPTH_TEST)
        self.sprite_quad.draw(gl.GL_TRIANGLE_STRIP)
        gl.glEnable(gl.GL_DEPTH_TEST)
        gl.glDepthMask(gl.GL_TRUE)

    def _draw_trails(self, view, proj):
        if not self.trail_lists:
            return
        prog = self.ribbon
        prog.use()
        prog["u_view"] = view
        prog["u_proj"] = proj
        prog["u_blend"] = self.blend
        prog["u_far"] = FAR
        gl.glEnable(gl.GL_BLEND)
        gl.glBlendFunc(gl.GL_SRC_ALPHA, gl.GL_ONE_MINUS_SRC_ALPHA)
        gl.glDepthMask(gl.GL_FALSE)
        gl.glEnable(gl.GL_DEPTH_TEST)
        for item in self.trail_lists:
            item.draw(gl.GL_TRIANGLES)
        gl.glDepthMask(gl.GL_TRUE)

    def _draw_overlays(self, view, proj):
        if not self.overlay_lists:
            return
        prog = self.line
        prog.use()
        prog["u_view"] = view
        prog["u_proj"] = proj
        prog["u_model"] = m.identity()
        prog["u_blend"] = self.blend
        prog["u_far"] = FAR
        prog["u_alpha"] = 0.9
        gl.glEnable(gl.GL_BLEND)
        gl.glBlendFunc(gl.GL_SRC_ALPHA, gl.GL_ONE_MINUS_SRC_ALPHA)
        gl.glDepthMask(gl.GL_FALSE)
        gl.glDisable(gl.GL_DEPTH_TEST)
        for item in self.overlay_lists:
            item.draw(gl.GL_LINE_STRIP)
        gl.glEnable(gl.GL_DEPTH_TEST)
        gl.glDepthMask(gl.GL_TRUE)

    def _draw_lines(self, view, proj):
        if not self.line_lists:
            return
        prog = self.line
        prog.use()
        prog["u_view"] = view
        prog["u_proj"] = proj
        prog["u_model"] = m.identity()
        prog["u_blend"] = self.blend
        prog["u_far"] = FAR
        prog["u_alpha"] = 1.0
        gl.glEnable(gl.GL_BLEND)
        gl.glBlendFunc(gl.GL_SRC_ALPHA, gl.GL_ONE_MINUS_SRC_ALPHA)
        gl.glDepthMask(gl.GL_FALSE)
        gl.glEnable(gl.GL_DEPTH_TEST)
        for item in self.line_lists:
            item.draw(gl.GL_LINES)
        gl.glDepthMask(gl.GL_TRUE)

    def _draw_compare(self, body, pos, radius, view, proj):
        earth_km = 6371.0
        body_km = float(body.get("radius_km", 0.0) or 0.0)
        if body_km <= 0:
            return
        ratio = earth_km / body_km
        earth_radius = m.clamp(radius * ratio, radius * 0.04, radius * 1.4)
        _, right, _ = self.camera.basis()
        centre = m.add(pos, m.mul(right, radius * 2.2 + earth_radius))
        model = m.multiply(m.translation(centre), m.scaling(earth_radius))
        prog = self.line
        prog.use()
        prog["u_view"] = view
        prog["u_proj"] = proj
        prog["u_model"] = model
        prog["u_blend"] = 0.0
        prog["u_far"] = FAR
        prog["u_alpha"] = 0.9
        gl.glEnable(gl.GL_BLEND)
        gl.glBlendFunc(gl.GL_SRC_ALPHA, gl.GL_ONE_MINUS_SRC_ALPHA)
        gl.glDepthMask(gl.GL_FALSE)
        gl.glDisable(gl.GL_DEPTH_TEST)
        self.wire_list.draw(gl.GL_LINES)
        gl.glEnable(gl.GL_DEPTH_TEST)
        gl.glDepthMask(gl.GL_TRUE)

    def _compare_enabled(self):
        if self.compare_override is not None:
            return self.compare_override
        return bool(self.doc.get("compare"))

    def _bind_maps(self, prog, body):
        texture = None
        rel = body.get("texture")
        if rel and rel not in self.texture_failures:
            if rel not in self.textures:
                self.textures[rel] = self._load_texture(self.assets / rel)
            texture = self.textures.get(rel)
        if texture is not None:
            gl.glActiveTexture(gl.GL_TEXTURE0)
            gl.glBindTexture(gl.GL_TEXTURE_2D, texture.id)
            prog["u_diffuse"] = 0
            prog["u_has_diffuse"] = 1
        else:
            prog["u_has_diffuse"] = 0
        # Optional normal, specular and night maps.  If a manifest gains one
        # of these files it is used; otherwise the shader derives the effect.
        for rel, unit, sampler, flag in (
                (body.get("normal_texture"), 1, "u_normal", "u_has_normal"),
                (body.get("specular_texture"), 2, "u_specular", "u_has_specular"),
                (body.get("night_texture"), 3, "u_night", "u_has_night")):
            texture = self._texture_for(rel)
            if texture is not None:
                gl.glActiveTexture(gl.GL_TEXTURE0 + unit)
                gl.glBindTexture(gl.GL_TEXTURE_2D, texture.id)
                prog[sampler] = unit
                prog[flag] = 1
            else:
                prog[flag] = 0
        gl.glActiveTexture(gl.GL_TEXTURE0)
        prog["u_texel"] = (1.0 / 2048.0, 1.0 / 1024.0)

    def _texture_for(self, rel):
        if not rel or rel in self.texture_failures:
            return None
        if rel not in self.textures:
            self.textures[rel] = self._load_texture(self.assets / rel)
        return self.textures.get(rel)

    def _load_texture(self, path):
        try:
            image = pyglet.image.load(str(path))
            texture = image.get_texture()
            gl.glBindTexture(gl.GL_TEXTURE_2D, texture.id)
            gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_MIN_FILTER,
                               gl.GL_LINEAR_MIPMAP_LINEAR)
            gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_MAG_FILTER, gl.GL_LINEAR)
            gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_WRAP_S, gl.GL_REPEAT)
            gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_WRAP_T, gl.GL_CLAMP_TO_EDGE)
            gl.glGenerateMipmap(gl.GL_TEXTURE_2D)
            return texture
        except Exception:
            self.texture_failures.add(path)
            return None

    # -- black hole -------------------------------------------------------
    def _draw_black_hole(self, forward, right, up, aspect):
        gl.glDisable(gl.GL_DEPTH_TEST)
        gl.glDepthMask(gl.GL_FALSE)
        gl.glDisable(gl.GL_BLEND)
        prog = self.bh
        prog.use()
        prog["u_eye"] = self.camera.position
        prog["u_forward"] = forward
        prog["u_right"] = right
        prog["u_up"] = up
        prog["u_tan_half"] = math.tan(math.radians(self.camera.fov) / 2.0)
        prog["u_aspect"] = aspect
        prog["u_time"] = self.time
        params = self.doc.get("blackhole") or {}
        prog["u_mass"] = float(params.get("mass", 10.0) or 10.0)
        self.bh_quad.draw(gl.GL_TRIANGLE_STRIP)
        gl.glDepthMask(gl.GL_TRUE)

    # -- HUD --------------------------------------------------------------
    def _draw_hud(self):
        if not self.hud_visible:
            return
        doc = self.doc
        w, h = self.width, self.height
        if doc.get("mode") == "blackhole":
            self.hud_scrim.width = min(560, w * 0.6)
            self.hud_scrim.height = 112
            gl.glDisable(gl.GL_DEPTH_TEST)
            gl.glEnable(gl.GL_BLEND)
            gl.glBlendFunc(gl.GL_SRC_ALPHA, gl.GL_ONE_MINUS_SRC_ALPHA)
            self.hud_scrim.draw()
        self.lbl_title.text = "ORBITARIUM"
        self.lbl_title.x, self.lbl_title.y = 20, h - 16
        self.lbl_heading.text = str(doc.get("label", ""))
        self.lbl_heading.x, self.lbl_heading.y = 20, h - 38
        self.lbl_date.text = str(doc.get("utc", ""))
        self.lbl_date.x, self.lbl_date.y = w - 20, h - 16
        self.lbl_date.anchor_x = "right"
        note = str(doc.get("note", ""))
        self.lbl_note.text = note
        self.lbl_note.x, self.lbl_note.y = 20, 55
        body = self._body(doc.get("focus"))
        name = body.get("name") if body else ""
        if doc.get("mode") == "blackhole":
            name = "Sagittarius A*-like shadow · non-rotating"
        stats = name
        if self.camera.free_fly:
            stats += f"   ·   free-fly {self.camera.speed_multiplier:.2f}×"
        stats += f"   ·   {self.fps:.0f} fps"
        self.lbl_stats.text = stats
        self.lbl_stats.x, self.lbl_stats.y = 20, 32
        self.lbl_help.text = ("Drag: orbit   Wheel: zoom   F: free-fly   H: HUD   R: reset"
                              if not self.camera.free_fly else
                              "WASD: move   Q/E: roll   Drag: look   Wheel: speed   F: orbit")
        self.lbl_help.x, self.lbl_help.y = 20, 10
        for label in (self.lbl_title, self.lbl_heading, self.lbl_date,
                      self.lbl_note, self.lbl_stats, self.lbl_help):
            label.draw()
        caption = str(doc.get("caption", "") or "")
        if caption:
            self.lbl_caption.text = caption
            self.lbl_caption.x, self.lbl_caption.y = w / 2, 78
            self.lbl_caption.draw()

    # -- events -----------------------------------------------------------
    def on_resize(self, width, height):
        super().on_resize(width, height)
        if getattr(self, "bloom", None) is not None:
            self.bloom.resize(width, height)

    def on_mouse_drag(self, x, y, dx, dy, buttons, mods):
        dx *= self.mouse_sensitivity
        dy *= self.mouse_sensitivity
        if self.invert_y:
            dy = -dy
        if self.camera.free_fly:
            self.camera.fly_step(0.0, self.keys, look=(dx, dy))
        else:
            self.camera.orbit(-dx, dy)

    def on_mouse_scroll(self, x, y, dx, dy):
        if self.camera.free_fly:
            self.camera.speed_multiplier = m.clamp(
                self.camera.speed_multiplier * (1.18 ** dy), 0.02, 400.0)
        else:
            self.camera.zoom(1.14 ** dy)

    def on_key_press(self, symbol, mods):
        key = pyglet.window.key
        shift = bool(mods & key.MOD_SHIFT)
        if 32 <= symbol < 127:
            name = chr(symbol).lower()
            self.keys.add(name)
            if shift:
                self.keys.add("shift")
        if symbol == key.F:
            self.camera.set_free_fly(not self.camera.free_fly)
        elif symbol == key.H:
            self.hud_visible = not self.hud_visible
        elif symbol == key.R:
            if self.camera.free_fly:
                self.camera.set_free_fly(False)
            self._apply_focus(instant=True)
            self.camera.reset_view()
            self.camera.distance = self.camera.distance_goal
        elif symbol == key.C:
            self.compare_override = not self._compare_enabled()
        elif symbol == key.ESCAPE:
            self.close()

    def on_key_release(self, symbol, mods):
        if 32 <= symbol < 127:
            self.keys.discard(chr(symbol).lower())
        self.keys.discard("shift")

    def on_close(self):
        if getattr(self, "bloom", None) is not None:
            self.bloom.close()


# ---------------------------------------------------------------------------
# entrypoint
# ---------------------------------------------------------------------------
def _arg_value(argv, flag, default=None):
    if flag in argv:
        index = argv.index(flag)
        if index + 1 < len(argv):
            return argv[index + 1]
    return default


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    scene = None
    for arg in argv:
        if not arg.startswith("-"):
            scene = arg
            break
    screenshot = _arg_value(argv, "--screenshot")
    smoke = "--smoke" in argv or screenshot is not None
    delay = float(_arg_value(argv, "--delay", "1.4"))
    try:
        renderer = Renderer(scene)
    except (KeyboardInterrupt, SystemExit):
        raise
    except BaseException as exc:
        print(f"OpenGL view unavailable: {exc}", file=sys.stderr)
        return 2
    if smoke:
        print("OpenGL", gl.gl_info.get_version(), gl.gl_info.get_renderer(), flush=True)
        print("shaders", "ok" if renderer._shader_ok else "failed", flush=True)

        def finish():
            if screenshot:
                try:
                    renderer.switch_to()
                    window_image = pyglet.image.get_buffer_manager().get_color_buffer()
                    window_image.save(screenshot)
                    print("screenshot", screenshot, flush=True)
                except Exception as exc:
                    print("screenshot failed:", exc, file=sys.stderr)
            renderer.close()

        pyglet.clock.schedule_once(lambda _dt: finish(), delay)
    pyglet.app.run(1 / 60)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
