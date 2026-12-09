import math
import unittest

from engine import mathutil as m
from engine.camera import Camera


class MathTests(unittest.TestCase):
    def test_look_at_maps_target_to_negative_z(self):
        view = m.look_at((0, 0, 5), (0, 0, 0), (0, 1, 0))
        target = m.transform_point(view, (0, 0, 0))
        self.assertAlmostEqual(target[0], 0.0)
        self.assertAlmostEqual(target[1], 0.0)
        self.assertAlmostEqual(target[2], -5.0)

    def test_projection_places_near_and_far_on_the_depth_range(self):
        proj = m.perspective(60, 16 / 9, 0.1, 100.0)
        near = m.transform_vec4(proj, (0, 0, -0.1))
        far = m.transform_vec4(proj, (0, 0, -100.0))
        self.assertAlmostEqual(near[2] / near[3], -1.0)
        self.assertAlmostEqual(far[2] / far[3], 1.0)

    def test_inverse_affine_round_trips(self):
        model = m.multiply(m.translation((1, 2, 3)),
                           m.multiply(m.rotation_z(0.4), m.scaling((2, 3, 4))))
        inverse = m.inverse_affine(model)
        point = (0.2, -0.4, 0.9)
        back = m.transform_point(inverse, m.transform_point(model, point))
        for a, b in zip(point, back):
            self.assertAlmostEqual(a, b, places=9)


class CameraTests(unittest.TestCase):
    def test_focus_is_critically_damped_without_overshoot(self):
        camera = Camera()
        camera.target = (0.0, 0.0, 0.0)
        camera.focus((10.0, 0.0, 0.0), 4.0)
        previous = 0.0
        for _ in range(180):
            camera.update(1 / 60)
            self.assertLessEqual(camera.target[0], 10.0 + 1e-9)
            self.assertGreaterEqual(camera.target[0], previous - 1e-9)
            previous = camera.target[0]
        self.assertAlmostEqual(camera.target[0], 10.0, places=3)
        self.assertAlmostEqual(camera.distance, 4.0, places=3)

    def test_zoom_and_orbit_change_goals(self):
        camera = Camera()
        start = camera.distance_goal
        camera.zoom(2.0)
        self.assertGreater(camera.distance_goal, start)
        yaw = camera.yaw_goal
        camera.orbit(10, 0)
        self.assertNotAlmostEqual(camera.yaw_goal, yaw)
        camera.pitch_goal = 5.0
        camera.orbit(0, 1000)
        self.assertLessEqual(abs(camera.pitch_goal), 1.45)

    def test_free_fly_speed_grows_logarithmically(self):
        camera = Camera()
        camera.set_free_fly(True)
        self.assertTrue(camera.free_fly)
        near = camera.fly_speed(0.001)
        far = camera.fly_speed(100.0)
        self.assertGreater(far, near)
        camera.fly_step(1.0, {"w"}, nearest=10.0)
        self.assertNotEqual(camera.fly_pos, (0.0, 0.0, 0.0))

    def test_free_fly_exit_returns_to_orbit(self):
        camera = Camera()
        camera.focus((1, 2, 3), 5)
        camera.target = (1, 2, 3)
        camera.distance = 5
        camera.set_free_fly(True)
        camera.fly_step(0.5, {"d"}, nearest=3)
        camera.set_free_fly(False)
        self.assertFalse(camera.free_fly)
        self.assertTrue(all(math.isfinite(c) for c in camera.target_goal))

    def test_position_matches_distance(self):
        camera = Camera()
        camera.target = (1.0, 2.0, 3.0)
        camera.distance = 6.0
        self.assertAlmostEqual(m.length(m.sub(camera.position, camera.target)), 6.0)


if __name__ == "__main__":
    unittest.main()
