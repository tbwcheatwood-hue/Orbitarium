import math
import unittest
from datetime import datetime

import physics as p
from sim import ephemeris as eph


class EphemerisTests(unittest.TestCase):
    def test_j2000_epoch_and_julian_date(self):
        self.assertAlmostEqual(eph.julian_date(0), 2451545.0)
        self.assertAlmostEqual(eph.days_from_julian(2451545.0), 0.0)
        self.assertEqual(eph.J2000, datetime(2000, 1, 1, 12))
        self.assertEqual(eph.date_for(0), "2000-01-01")
        self.assertIn("2000-01-01 12:00 UTC", eph.utc_text(0))

    def test_earth_position_is_unchanged(self):
        x, y, z = eph.planet("earth", 0)
        self.assertAlmostEqual(x, -0.177171, places=5)
        self.assertAlmostEqual(y, 0.967214, places=5)
        self.assertAlmostEqual(z, 0, places=5)
        self.assertTrue(0.98 < eph.distance("sun", "earth", 0) < 1.02)

    def test_all_orbits_stay_between_perihelion_and_aphelion(self):
        for ident in eph.ELEMENTS:
            a, e, *_ = eph.elements(ident, 0)
            for point in eph.orbit(ident, 0):
                r = math.sqrt(sum(c * c for c in point))
                self.assertGreaterEqual(r, a * (1 - e) - 1e-6)
                self.assertLessEqual(r, a * (1 + e) + 1e-6)

    def test_dwarfs_and_moon(self):
        self.assertIn("pluto", eph.ELEMENTS)
        self.assertIn("ceres", eph.ELEMENTS)
        self.assertGreater(math.dist(eph.planet("pluto", 0), (0, 0, 0)), 29.0)
        moon = eph.body_position("moon", 120)
        earth = eph.planet("earth", 120)
        separation = math.dist(moon, earth)
        self.assertAlmostEqual(separation, eph.MOON_SEMI_MAJOR_AU, places=6)
        self.assertAlmostEqual(eph.distance("earth", "moon", 120), separation)

    def test_velocities_are_physical(self):
        v = eph.velocity("earth", 0)
        speed = math.sqrt(sum(c * c for c in v))
        self.assertTrue(0.015 < speed < 0.020)  # AU/day
        self.assertTrue(28.0 < eph.speed_kms("earth", 0) < 32.0)
        self.assertEqual(eph.speed_kms("sun", 0), 0.0)

    def test_velocity_survives_the_coverage_edges(self):
        """A central difference at 1800-01-01 or 2050-12-31 steps outside the
        supported dates; the speed readout must still work there."""
        for days in (eph.FIRST, eph.FIRST + 0.001, eph.LAST - 0.001, eph.LAST):
            v = eph.velocity("earth", days)
            speed = math.sqrt(sum(c * c for c in v))
            self.assertTrue(math.isfinite(speed))
            self.assertTrue(0.015 < speed < 0.020)
            self.assertTrue(28.0 < eph.speed_kms("earth", days) < 32.0)

    def test_time_parsing_and_bounds(self):
        self.assertAlmostEqual(eph.days_for("2000-01-01 12:00"), 0.0)
        self.assertAlmostEqual(eph.days_for("2000-01-02"), 0.5)
        with self.assertRaises(ValueError):
            eph.days_for("1799-12-31")
        with self.assertRaises(ValueError):
            eph.days_for("2051-01-01")

    def test_sky_directions_and_compression(self):
        unit = eph.sky_unit(0, 0)
        self.assertEqual(unit, (1.0, 0.0, 0.0))
        self.assertAlmostEqual(math.dist(eph.sky_unit(120, 30), (0, 0, 0)), 1.0)
        near = eph.sky_units(0, 0, 4.24)
        far = eph.sky_units(0, 0, 2.5e6)
        self.assertLess(math.dist(near, (0, 0, 0)), math.dist(far, (0, 0, 0)))
        self.assertGreater(math.dist(far, (0, 0, 0)), 100.0)
        self.assertEqual(eph.compress((0, 0, 0)), (0, 0, 0))
        self.assertGreater(eph.compress((2, 0, 0))[0], eph.compress((1, 0, 0))[0])

    def test_physics_facade_exports_the_old_names(self):
        for name in ("planet", "orbit", "ray", "clock_ratio", "B_CRITICAL",
                     "schwarzschild_radius_km", "sky_coords", "FIRST", "LAST"):
            self.assertTrue(hasattr(p, name), name)


if __name__ == "__main__":
    unittest.main()
