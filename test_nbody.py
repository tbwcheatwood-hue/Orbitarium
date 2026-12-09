"""Unit tests for the standalone N-body sandbox (stdlib unittest only)."""
import math
import unittest

from sim import nbody


def radius(body):
    return math.sqrt(sum(value * value for value in body.pos))


def distance(a, b):
    return math.sqrt(sum((b.pos[i] - a.pos[i]) ** 2 for i in range(3)))


class OrbitTests(unittest.TestCase):
    def system(self, integrator="verlet", max_step=0.004):
        system = nbody.System(integrator=integrator, max_step=max_step)
        system.add(id="sun", name="Sun", mass=1.0, pos=(0, 0, 0), vel=(0, 0, 0), fixed=True)
        speed = math.sqrt(nbody.G / 1.0)
        system.add(id="probe", name="Probe", mass=3e-6, pos=(1, 0, 0), vel=(0, speed, 0))
        return system

    def test_circular_orbit_radius_and_energy(self):
        system = self.system()
        probe = system.get("probe")
        energy0 = system.energy()
        for _ in range(5):  # five model years in small steps
            system.step(1.0)
            self.assertAlmostEqual(radius(probe), 1.0, delta=0.02)
        self.assertAlmostEqual(system.energy() / energy0 - 1.0, 0.0, delta=1e-5)
        # A full year puts the probe back near its start (prograde in +y).
        system = self.system()
        system.step(1.0)
        probe = system.get("probe")
        self.assertAlmostEqual(probe.pos[0], 1.0, delta=5e-3)
        self.assertAlmostEqual(probe.pos[1], 0.0, delta=5e-3)

    def test_rk4_and_verlet_agree(self):
        verlet = self.system("verlet", max_step=0.001)
        rk4 = self.system("rk4", max_step=0.001)
        energy = rk4.energy()
        verlet.step(2.0)
        rk4.step(2.0)
        self.assertAlmostEqual(rk4.energy() / energy - 1.0, 0.0, delta=1e-6)
        gap = distance(verlet.get("probe"), rk4.get("probe"))
        self.assertLess(gap, 1e-3)

    def test_negative_time_steps_back(self):
        system = self.system()
        start = system.get("probe").pos
        system.step(-0.5)
        self.assertLess(system.get("probe").pos[1], 0.0)
        system.step(0.5)
        end = system.get("probe").pos
        self.assertLess(math.dist(start, end), 1e-6)


class GeometryTests(unittest.TestCase):
    def test_earth_sun_hill_radius(self):
        system = nbody.System()
        system.add(id="sun", name="Sun", mass=1.0, pos=(0, 0, 0), fixed=True)
        system.add(id="earth", name="Earth", mass=nbody.MASSES["earth"], pos=(1, 0, 0), vel=(0, 6.28, 0))
        hill = system.hill_radius("earth", "sun")
        self.assertGreater(hill, 0.005)
        self.assertLess(hill, 0.02)

    def test_lagrange_ordering(self):
        system = nbody.System()
        system.add(id="sun", name="Sun", mass=1.0, pos=(0, 0, 0), fixed=True)
        system.add(id="earth", name="Earth", mass=3e-6, pos=(1, 0, 0), vel=(0, 6.28, 0))
        points = system.lagrange("sun", "earth")
        self.assertEqual(set(points), {"L1", "L2", "L3", "L4", "L5"})
        self.assertGreater(points["L1"][0], 0.0)
        self.assertLess(points["L1"][0], 1.0)
        self.assertGreater(points["L2"][0], 1.0)
        self.assertLess(points["L3"][0], 0.0)
        for key in ("L4", "L5"):
            x, y, z = points[key]
            self.assertAlmostEqual(z, 0.0)
            self.assertAlmostEqual(math.hypot(x, y), 1.0, places=9)
            self.assertAlmostEqual(math.degrees(math.atan2(abs(y), x)), 60.0, places=6)


class CollectionTests(unittest.TestCase):
    def test_add_remove_get_and_spawn_kinds(self):
        system = nbody.System()
        body = system.add(id="rock", name="Rock", mass=1e-9, pos=(1, 2, 3), vel=(0, 0, 0))
        self.assertIs(system.get("rock"), body)
        self.assertTrue(system.remove("rock"))
        self.assertFalse(system.remove("rock"))
        self.assertIsNone(system.get("rock"))

        for kind, mass in nbody.SPAWN_MASSES.items():
            spawned = system.add_custom(kind, pos=(2, 0, 0), vel=(0, 0.1, 0))
            self.assertEqual(spawned.kind, kind)
            self.assertAlmostEqual(spawned.mass, mass)
            self.assertTrue(spawned.id.startswith("custom-"))
        self.assertEqual(len({body.id for body in system.bodies}), len(system.bodies))
        with self.assertRaises(ValueError):
            system.add_custom("comet")

    def test_invalid_arguments_raise(self):
        with self.assertRaises(ValueError):
            nbody.System(softening=0)
        with self.assertRaises(ValueError):
            nbody.System(integrator="euler")
        with self.assertRaises(ValueError):
            nbody.System(max_step=-1)
        system = nbody.System()
        with self.assertRaises(ValueError):
            system.add(name="Bad", mass=-1, pos=(0, 0, 0))
        with self.assertRaises(ValueError):
            system.add(name="Bad", mass=1, pos=(float("nan"), 0, 0))
        with self.assertRaises(ValueError):
            system.add_custom("planet", mass=0)
        system.add(id="a", name="A", mass=1, pos=(0, 0, 0))
        with self.assertRaises(ValueError):
            system.add(id="a", name="Again", mass=1, pos=(1, 0, 0))


try:
    import sim.ephemeris  # noqa: F401  (built by the ephemeris module)
    HAVE_EPHEMERIS = True
except ImportError:  # pragma: no cover - only before the ephemeris lands
    HAVE_EPHEMERIS = False


@unittest.skipUnless(HAVE_EPHEMERIS, "sim.ephemeris is not present yet")
class EphemerisTests(unittest.TestCase):
    def test_builds_solar_system(self):
        system = nbody.System.from_ephemeris(0.0)
        self.assertEqual(len(system.bodies), 11)
        self.assertTrue(system.get("sun").fixed)
        earth = system.get("earth")
        self.assertAlmostEqual(radius(earth), 1.0, delta=0.02)
        self.assertGreater(math.hypot(*earth.vel), 0.0)

    def test_reset_returns_to_epoch(self):
        system = nbody.System.from_ephemeris(0.0)
        start = system.get("earth").pos
        system.step(0.25)
        self.assertGreater(math.dist(start, system.get("earth").pos), 0.1)
        system.reset(0.0)
        end = system.get("earth").pos
        for i in range(3):
            self.assertAlmostEqual(start[i], end[i], places=9)


if __name__ == "__main__":
    unittest.main()
