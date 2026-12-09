import math
import unittest

from core.catalog import Catalog
from core.scene import build_scene
from core.settings import Settings
from core.state import AppState
from sim import ephemeris as eph
from sim.nbody import System


class SceneTests(unittest.TestCase):
    def setUp(self):
        self.catalog = Catalog()

    def test_solar_scene_has_both_scale_representations(self):
        state = AppState()
        state.set_days(0)
        state.select("earth")
        doc = build_scene(state, self.catalog)
        self.assertEqual(doc["mode"], "solar")
        ids = {body["id"] for body in doc["bodies"]}
        self.assertTrue({"sun", "earth", "moon", "saturn", "pluto", "ceres"} <= ids)
        for body in doc["bodies"]:
            self.assertEqual(len(body["pos"]), 3)
            self.assertEqual(len(body["pos_true"]), 3)
            self.assertGreater(body["radius"], 0)
            self.assertGreater(body["radius_true"], 0)
        earth = next(body for body in doc["bodies"] if body["id"] == "earth")
        self.assertAlmostEqual(earth["pos_true"][0], -0.177171, places=5)
        self.assertTrue(earth["texture"])
        self.assertTrue(earth["night"])
        self.assertTrue(earth["clouds"])
        self.assertIn("night_texture", earth)
        saturn = next(body for body in doc["bodies"] if body["id"] == "saturn")
        self.assertIn("rings", saturn)
        self.assertFalse(saturn["texture"])  # procedural fallback
        self.assertTrue(any(line["id"] == "earth" for line in doc["lines"]))
        self.assertGreater(doc["focus_distance"], 0)

    def test_renderer_settings_are_carried_in_the_document(self):
        state = AppState(hud=False)
        settings = Settings(bloom=False, exposure=1.4, bloom_strength=0.2,
                            clouds=False, atmospheres=False, rings=False,
                            milky_way=False, starfield=False, fov_deg=70.0,
                            damping=2.0, mouse_sensitivity=1.5, invert_y=True,
                            freefly_speed=3.0, start_with_hud=False)
        doc = build_scene(state, self.catalog, settings=settings)
        self.assertEqual(doc["fov"], 70.0)
        carried = doc["settings"]
        self.assertFalse(carried["bloom"])
        self.assertEqual(carried["exposure"], 1.4)
        self.assertFalse(carried["clouds"])
        self.assertFalse(carried["atmospheres"])
        self.assertFalse(carried["rings"])
        self.assertFalse(carried["milky_way"])
        self.assertFalse(carried["starfield"])
        self.assertTrue(carried["invert_y"])
        self.assertEqual(carried["freefly_speed"], 3.0)
        self.assertFalse(doc["hud"])

    def test_scale_toggle_changes_the_reported_mode(self):
        state = AppState()
        state.set_scale("true")
        doc = build_scene(state, self.catalog)
        self.assertEqual(doc["scale"], "true")
        self.assertEqual(doc["scale_blend"], 1.0)
        moon = next(body for body in doc["bodies"] if body["id"] == "moon")
        self.assertLess(moon["radius_true"], moon["radius"])

    def test_sky_scene_uses_distance_ordering(self):
        state = AppState(group="Galaxies", selected="m31")
        doc = build_scene(state, self.catalog)
        self.assertEqual(doc["mode"], "sky")
        radius = {body["id"]: math.dist(body["pos"], (0, 0, 0)) for body in doc["bodies"]}
        self.assertLess(radius["m31"], radius["m87"])
        self.assertGreater(radius["m31"], 100.0)
        self.assertGreater(doc["focus_distance"], 0)
        for body in doc["bodies"]:
            self.assertEqual(body["pos"], body["pos_true"])
            self.assertIn("fade_start", body)

    def test_black_hole_mode(self):
        state = AppState(group="Black holes", selected="black-hole", impact=2.49)
        doc = build_scene(state, self.catalog)
        self.assertEqual(doc["mode"], "blackhole")
        self.assertEqual(doc["blackhole"]["impact"], 2.49)
        self.assertGreater(doc["focus_distance"], 1.0)

    def test_sandbox_scene_with_trails_and_overlays(self):
        state = AppState(selected="earth", sandbox=True, overlays=True)
        system = System.from_ephemeris(0)
        trails = {"earth": [eph.planet("earth", 0), eph.planet("earth", 10)]}
        doc = build_scene(state, self.catalog, system=system, trails=trails)
        self.assertEqual(doc["mode"], "sandbox")
        self.assertEqual(len(doc["bodies"]), 11)
        self.assertEqual(len(doc["trails"]), 1)
        self.assertTrue(any(item["kind"] == "hill" for item in doc["overlays"]))
        labels = {item.get("label") for item in doc["overlays"]}
        self.assertTrue({"L1", "L2", "L3", "L4", "L5"} <= labels)

    def test_exoplanet_without_coordinates_is_skipped(self):
        state = AppState(group="Exoplanets", selected="hr-8799-b")
        doc = build_scene(state, self.catalog)
        ids = {body["id"] for body in doc["bodies"]}
        self.assertIn("trappist-1-e", ids)
        self.assertNotIn("hip-65426-b", ids)


if __name__ == "__main__":
    unittest.main()
