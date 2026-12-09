"""Small, dependency-free N-body sandbox in solar-system units.

Distances are AU, masses are solar masses and times are Julian years.  With
those units the gravitational constant is exactly 4*pi**2 (Kepler's third law
for a 1 Msun central mass), so the integrator needs no other constants.

The module is intentionally independent of the renderer and the UI.  The
ephemeris is imported lazily, which keeps this file usable on its own and
avoids an import cycle with :mod:`sim.ephemeris`.
"""
from __future__ import annotations

from dataclasses import dataclass
import math

G = 39.47841760435743  # AU^3 / (Msun * yr^2)

# Masses in solar masses.  Values are from the NASA planetary fact sheets.
MASSES = {
    "sun": 1.0,
    "mercury": 1.6601e-7,
    "venus": 2.4478e-6,
    "earth": 3.0035e-6,
    "moon": 3.694e-8,
    "mars": 3.227e-7,
    "jupiter": 9.5479e-4,
    "saturn": 2.8589e-4,
    "uranus": 4.3662e-5,
    "neptune": 5.1514e-5,
    "pluto": 6.55e-9,
    "ceres": 4.72e-10,
}

RADII_KM = {
    "sun": 696340.0,
    "mercury": 2439.7,
    "venus": 6051.8,
    "earth": 6371.0,
    "moon": 1737.4,
    "mars": 3389.5,
    "jupiter": 69911.0,
    "saturn": 58232.0,
    "uranus": 25362.0,
    "neptune": 24622.0,
    "pluto": 1188.3,
    "ceres": 469.7,
}

COLORS = {
    "sun": "#ffbe65",
    "mercury": "#a6a0a5",
    "venus": "#dab384",
    "earth": "#5d9aff",
    "moon": "#afbbd2",
    "mars": "#f68e68",
    "jupiter": "#eac293",
    "saturn": "#f1d09a",
    "uranus": "#85dedb",
    "neptune": "#6289ec",
    "pluto": "#c9b9a6",
    "ceres": "#9d968c",
}

# Default mass by spawn kind.  A caller may override the mass explicitly.
SPAWN_MASSES = {
    "rogue-star": 1.0,
    "black-hole": 10.0,
    "planet": 3e-6,
    "asteroid": 1e-12,
}
SPAWN_COLORS = {
    "rogue-star": "#9fd8ff",
    "black-hole": "#1a1222",
    "planet": "#8fe0a8",
    "asteroid": "#c3b8a6",
}


def _vec(value, name):
    """Validate a three-component numeric vector."""
    try:
        x, y, z = (float(v) for v in value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must have three numeric components") from None
    if not all(math.isfinite(v) for v in (x, y, z)):
        raise ValueError(f"{name} must be finite")
    return (x, y, z)


@dataclass
class Body:
    id: str
    name: str
    mass: float  # Msun
    pos: tuple  # AU
    vel: tuple  # AU/yr
    radius_km: float = 1.0
    color: str = "#ffffff"
    kind: str = "planet"
    fixed: bool = False


class System:
    """A collection of point masses integrated with Velocity Verlet or RK4."""

    def __init__(self, softening: float = 1e-6, integrator: str = "verlet", max_step: float = 0.004):
        softening = float(softening)
        if not math.isfinite(softening) or softening <= 0:
            raise ValueError("softening must be a finite, positive length")
        if integrator not in ("verlet", "rk4"):
            raise ValueError("integrator must be 'verlet' or 'rk4'")
        max_step = float(max_step)
        if not math.isfinite(max_step) or max_step <= 0:
            raise ValueError("max_step must be a finite, positive number of years")
        self.softening = softening
        self.integrator = integrator
        self.max_step = max_step
        self.bodies: list[Body] = []
        self._counter = 0

    # -- collection management -------------------------------------------------

    def add(self, body: Body = None, *, id: str = "", name: str = "", mass: float = 0.0,
            pos=(0, 0, 0), vel=(0, 0, 0), radius_km: float = 1.0,
            color: str = "#ffffff", kind: str = "planet", fixed: bool = False) -> Body:
        if body is None:
            mass = float(mass)
            if not math.isfinite(mass) or mass < 0:
                raise ValueError("mass must be finite and not negative")
            radius_km = float(radius_km)
            if not math.isfinite(radius_km) or radius_km < 0:
                raise ValueError("radius must be finite and not negative")
            body = Body(
                id=str(id) or self._new_id(),
                name=str(name) or str(id) or "body",
                mass=mass,
                pos=_vec(pos, "pos"),
                vel=_vec(vel, "vel"),
                radius_km=radius_km,
                color=str(color),
                kind=str(kind),
                fixed=bool(fixed),
            )
        else:
            if not isinstance(body, Body):
                raise ValueError("body must be a Body instance")
            if not math.isfinite(body.mass) or body.mass < 0:
                raise ValueError("mass must be finite and not negative")
            if not math.isfinite(body.radius_km) or body.radius_km < 0:
                raise ValueError("radius must be finite and not negative")
            body.pos = _vec(body.pos, "pos")
            body.vel = _vec(body.vel, "vel")
        if any(existing.id == body.id for existing in self.bodies):
            raise ValueError(f"duplicate body id {body.id!r}")
        self.bodies.append(body)
        return body

    def _new_id(self) -> str:
        while True:
            self._counter += 1
            candidate = f"custom-{self._counter}"
            if self.get(candidate) is None:
                return candidate

    def remove(self, body_id: str) -> bool:
        for index, body in enumerate(self.bodies):
            if body.id == body_id:
                del self.bodies[index]
                return True
        return False

    def get(self, body_id: str):
        for body in self.bodies:
            if body.id == body_id:
                return body
        return None

    # -- dynamics --------------------------------------------------------------

    def accelerations(self) -> dict:
        """Return the gravitational acceleration of every body in AU/yr^2."""
        result = {body.id: [0.0, 0.0, 0.0] for body in self.bodies}
        eps2 = self.softening * self.softening
        for i, a in enumerate(self.bodies):
            for b in self.bodies[i + 1:]:
                dx = b.pos[0] - a.pos[0]
                dy = b.pos[1] - a.pos[1]
                dz = b.pos[2] - a.pos[2]
                r2 = dx * dx + dy * dy + dz * dz + eps2
                inv = G / (r2 * math.sqrt(r2))
                if not a.fixed:
                    result[a.id][0] += inv * b.mass * dx
                    result[a.id][1] += inv * b.mass * dy
                    result[a.id][2] += inv * b.mass * dz
                if not b.fixed:
                    result[b.id][0] -= inv * a.mass * dx
                    result[b.id][1] -= inv * a.mass * dy
                    result[b.id][2] -= inv * a.mass * dz
        return {key: tuple(value) for key, value in result.items()}

    def energy(self) -> float:
        """Total kinetic energy plus gravitational potential energy."""
        kinetic = 0.0
        for body in self.bodies:
            if body.fixed:
                continue
            vx, vy, vz = body.vel
            kinetic += 0.5 * body.mass * (vx * vx + vy * vy + vz * vz)
        potential = 0.0
        eps2 = self.softening * self.softening
        for i, a in enumerate(self.bodies):
            for b in self.bodies[i + 1:]:
                dx = b.pos[0] - a.pos[0]
                dy = b.pos[1] - a.pos[1]
                dz = b.pos[2] - a.pos[2]
                distance = math.sqrt(dx * dx + dy * dy + dz * dz + eps2)
                potential -= G * a.mass * b.mass / distance
        return kinetic + potential

    def step(self, years: float) -> int:
        """Advance the system, in substeps no longer than ``max_step``."""
        years = float(years)
        if not math.isfinite(years):
            raise ValueError("step length must be finite")
        if years == 0 or not self.bodies:
            return 0
        substeps = max(1, int(math.ceil(abs(years) / self.max_step)))
        dt = years / substeps
        for _ in range(substeps):
            if self.integrator == "verlet":
                self._verlet(dt)
            else:
                self._rk4(dt)
        return substeps

    def _verlet(self, dt: float) -> None:
        accel = self.accelerations()
        # Half kick, then drift with the new velocity.
        for body in self.bodies:
            if body.fixed:
                continue
            ax, ay, az = accel[body.id]
            vx, vy, vz = body.vel
            body.vel = (vx + 0.5 * dt * ax, vy + 0.5 * dt * ay, vz + 0.5 * dt * az)
            px, py, pz = body.pos
            body.pos = (px + dt * body.vel[0], py + dt * body.vel[1], pz + dt * body.vel[2])
        accel = self.accelerations()
        for body in self.bodies:
            if body.fixed:
                continue
            ax, ay, az = accel[body.id]
            vx, vy, vz = body.vel
            body.vel = (vx + 0.5 * dt * ax, vy + 0.5 * dt * ay, vz + 0.5 * dt * az)

    def _rk4(self, dt: float) -> None:
        """Classic fourth-order Runge-Kutta on positions and velocities."""
        movable = [body for body in self.bodies if not body.fixed]
        if not movable:
            return
        start = {body.id: (body.pos, body.vel) for body in self.bodies}

        def evaluate(position, velocity, h):
            # Temporarily move the bodies, compute accelerations, then restore.
            for body in self.bodies:
                body.pos = position[body.id]
            accel = self.accelerations()
            for body in self.bodies:
                body.pos = start[body.id][0]
            return {body.id: (velocity[body.id], accel[body.id]) for body in self.bodies}

        p1 = {body.id: start[body.id][0] for body in self.bodies}
        v1 = {body.id: start[body.id][1] for body in self.bodies}
        k1 = evaluate(p1, v1, dt)

        p2 = {body.id: _offset(p1[body.id], k1[body.id][0], dt / 2) for body in self.bodies}
        v2 = {body.id: _offset(v1[body.id], k1[body.id][1], dt / 2) for body in self.bodies}
        k2 = evaluate(p2, v2, dt)

        p3 = {body.id: _offset(p1[body.id], k2[body.id][0], dt / 2) for body in self.bodies}
        v3 = {body.id: _offset(v1[body.id], k2[body.id][1], dt / 2) for body in self.bodies}
        k3 = evaluate(p3, v3, dt)

        p4 = {body.id: _offset(p1[body.id], k3[body.id][0], dt) for body in self.bodies}
        v4 = {body.id: _offset(v1[body.id], k3[body.id][1], dt) for body in self.bodies}
        k4 = evaluate(p4, v4, dt)

        for body in self.bodies:
            if body.fixed:
                continue
            dx = _combine(k1[body.id][0], k2[body.id][0], k3[body.id][0], k4[body.id][0], dt)
            dv = _combine(k1[body.id][1], k2[body.id][1], k3[body.id][1], k4[body.id][1], dt)
            body.pos = _offset(start[body.id][0], dx, 1.0)
            body.vel = _offset(start[body.id][1], dv, 1.0)

    # -- derived quantities ----------------------------------------------------

    def positions(self) -> dict:
        return {body.id: body.pos for body in self.bodies}

    def _pair(self, body_id: str, primary_id: str):
        body = self.get(body_id)
        primary = self.get(primary_id)
        if body is None or primary is None or body is primary:
            raise ValueError("select two different bodies")
        return body, primary

    def hill_radius(self, body_id: str, primary_id: str = "sun") -> float:
        """Approximate Hill-sphere radius of ``body_id`` around its primary."""
        body, primary = self._pair(body_id, primary_id)
        distance = _distance(body.pos, primary.pos)
        if distance <= 0 or primary.mass <= 0:
            raise ValueError("bodies must be separated and the primary must have mass")
        return distance * (body.mass / (3.0 * primary.mass)) ** (1.0 / 3.0)

    def lagrange(self, primary_id: str, secondary_id: str) -> dict:
        """Circular restricted Lagrange points of the pair, in the orbital plane.

        The pair's current separation vector sets the x axis.  This is a
        two-dimensional estimate: the points are coplanar with the pair and
        ignore eccentricity and inclination.
        """
        secondary, primary = self._pair(secondary_id, primary_id)
        r = _distance(secondary.pos, primary.pos)
        if r <= 0 or primary.mass <= 0 or secondary.mass <= 0:
            raise ValueError("Lagrange points need separated bodies with mass")
        ratio = secondary.mass / (primary.mass + secondary.mass)
        # Distance from the secondary to L1/L2, dimensionless in units of r.
        gamma = (ratio / 3.0) ** (1.0 / 3.0)
        axis = _normalize(_sub(secondary.pos, primary.pos))
        # Choose any unit vector perpendicular to the axis for L4/L5.
        helper = (0.0, 0.0, 1.0) if abs(axis[2]) < 0.9 else (0.0, 1.0, 0.0)
        side = _normalize(_cross(axis, helper))
        base = primary.pos

        def at(x, y=0.0):
            return _add(base, _add(_mul(axis, x), _mul(side, y)))

        sqrt3_2 = math.sqrt(3.0) / 2.0
        return {
            "L1": at(r * (1.0 - gamma)),
            "L2": at(r * (1.0 + gamma)),
            "L3": at(-r * (1.0 + gamma * (1.0 - ratio) / 3.0)),
            "L4": at(r * 0.5, r * sqrt3_2),
            "L5": at(r * 0.5, -r * sqrt3_2),
        }

    # -- construction ----------------------------------------------------------

    def add_custom(self, kind: str, pos=(0, 0, 0), vel=(0, 0, 0), mass=None, name=None) -> Body:
        if kind not in SPAWN_MASSES:
            raise ValueError(f"unknown spawn kind {kind!r}")
        base_mass = SPAWN_MASSES[kind]
        mass = base_mass if mass is None else float(mass)
        if not math.isfinite(mass) or mass <= 0:
            raise ValueError("custom body mass must be finite and positive")
        counts = sum(1 for body in self.bodies if body.kind == kind)
        label = name or f"{kind.replace('-', ' ').title()} {counts + 1}"
        radius = {"rogue-star": 696340.0, "black-hole": 30.0, "planet": 6371.0, "asteroid": 100.0}[kind]
        return self.add(
            id=self._new_id(),
            name=label,
            mass=mass,
            pos=pos,
            vel=vel,
            radius_km=radius,
            color=SPAWN_COLORS[kind],
            kind=kind,
        )

    def reset(self, days: float) -> None:
        fresh = type(self).from_ephemeris(days)
        self.bodies = fresh.bodies
        self.softening = fresh.softening
        self.integrator = fresh.integrator
        self.max_step = fresh.max_step
        self._counter = 0

    @classmethod
    def from_ephemeris(cls, days: float = 0.0) -> "System":
        """Build the Sun and the ten catalog planets at the given epoch."""
        from sim import ephemeris as eph

        system = cls()
        system.add(
            id="sun", name="Sun", mass=MASSES["sun"], pos=(0.0, 0.0, 0.0), vel=(0.0, 0.0, 0.0),
            radius_km=RADII_KM["sun"], color=COLORS["sun"], kind="star", fixed=True,
        )
        for ident in eph.ELEMENTS:
            position = eph.planet(ident, days)
            velocity = eph.velocity(ident, days)
            system.add(
                id=ident,
                name=ident.replace("-", " ").title(),
                mass=MASSES.get(ident, 1e-12),
                pos=position,
                vel=velocity,
                radius_km=RADII_KM.get(ident, 1000.0),
                color=COLORS.get(ident, "#b8c6dd"),
                kind="planet",
            )
        return system


# -- small vector helpers ------------------------------------------------------


def _add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _mul(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def _offset(a, b, s):
    return (a[0] + b[0] * s, a[1] + b[1] * s, a[2] + b[2] * s)


def _combine(a, b, c, d, h):
    return tuple(h / 6.0 * (a[i] + 2.0 * b[i] + 2.0 * c[i] + d[i]) for i in range(3))


def _distance(a, b):
    dx, dy, dz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    return math.sqrt(dx * dx + dy * dy + dz * dz)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _normalize(a):
    length = math.sqrt(a[0] ** 2 + a[1] ** 2 + a[2] ** 2)
    if length == 0:
        return (1.0, 0.0, 0.0)
    return (a[0] / length, a[1] / length, a[2] / length)
