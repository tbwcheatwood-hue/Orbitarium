"""Schwarzschild light-ray and clock probes used by the relativity lab."""
from __future__ import annotations

from math import cos, sin, sqrt

B_CRITICAL = 1.5 * sqrt(3)  # capture threshold for light from infinity
EHT = "https://www.eso.org/public/images/eso2208-eht-mwd/"
GR = "https://science.nasa.gov/svs/isolated-black-hole-visualization/"


def clock_ratio(r):
    """Stationary clock rate at r (r_s units) compared with one far away."""
    if r <= 1:
        raise ValueError("A stationary clock requires r > r_s.")
    return sqrt(1 - 1 / r)


def schwarzschild_radius_km(mass):
    """Schwarzschild radius for a mass in solar masses, in km."""
    if mass <= 0:
        raise ValueError("Mass must be positive.")
    return 2.95325 * mass


def ray(b, step=.006, start_r=50):
    """Incoming equatorial null geodesic. b and all coordinates use r_s units."""
    if not 0 < b < start_r or not 0 < step <= .02:
        raise ValueError("Invalid ray controls.")
    u = 1 / start_r
    phi = 0.
    v = sqrt(1 / (b * b) - u * u + u * u * u)
    points = []

    def f(x):
        return 1.5 * x * x - x

    for j in range(int(25 / step)):
        if j % 3 == 0:
            points.append((cos(phi) / u, sin(phi) / u))
        if u >= 1:
            points.append((cos(phi), sin(phi)))
            return 'Captured', points
        if v < 0 and u <= 1 / start_r:
            return 'Escapes', points
        k1, l1 = v, f(u)
        k2, l2 = v + step * l1 / 2, f(u + step * k1 / 2)
        k3, l3 = v + step * l2 / 2, f(u + step * k2 / 2)
        k4, l4 = v + step * l3, f(u + step * k3)
        uu = u + step * (k1 + 2 * k2 + 2 * k3 + k4) / 6
        vv = v + step * (l1 + 2 * l2 + 2 * l3 + l4) / 6
        if uu >= 1:
            theta = phi + step * (1 - u) / (uu - u)
            points.append((cos(theta), sin(theta)))
            return 'Captured', points
        if uu <= 1 / start_r and vv < 0:
            return 'Escapes', points
        u, v, phi = uu, vv, phi + step
    return 'Near critical / integration limit', points
