"""J2000 Keplerian ephemeris, time handling and sky-coordinate helpers.

The orbital elements come from NASA/JPL's "Approximate Positions of the
Planets" Table 1.  Pluto and Ceres use J2000 osculating elements with linear
rates; they are approximate and are labelled that way in the UI.  Positions
are heliocentric, in astronomical units, in the J2000 ecliptic frame.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from math import cos, sin, sqrt, radians, log1p, pi, atan2, asin

J2000 = datetime(2000, 1, 1, 12)
FIRST = (datetime(1800, 1, 1) - J2000).days + 0.5
LAST = (datetime(2050, 12, 31) - J2000).days + 0.5
JULIAN_J2000 = 2451545.0
AU_KM = 149_597_870.7
AU_PER_DAY_KMS = AU_KM / 86400.0
JPL = "https://ssd.jpl.nasa.gov/planets/approx_pos.html"

# a, e, I, L, longitude of perihelion, node: value, rate per Julian century.
ELEMENTS = {
    "mercury": ((.38709927, .20563593, 7.00497902, 252.25032350, 77.45779628, 48.33076593),
                (.00000037, .00001906, -.00594749, 149472.67411175, .16047689, -.12534081)),
    "venus": ((.72333566, .00677672, 3.39467605, 181.97909950, 131.60246718, 76.67984255),
              (.00000390, -.00004107, -.00078890, 58517.81538729, .00268329, -.27769418)),
    "earth": ((1.00000261, .01671123, -.00001531, 100.46457166, 102.93768193, 0),
              (.00000562, -.00004392, -.01294668, 35999.37244981, .32327364, 0)),
    "mars": ((1.52371034, .09339410, 1.84969142, -4.55343205, -23.94362959, 49.55953891),
             (.00001847, .00007882, -.00813131, 19140.30268499, .44441088, -.29257343)),
    "jupiter": ((5.20288700, .04838624, 1.30439695, 34.39644051, 14.72847983, 100.47390909),
                (-.00011607, -.00013253, -.00183714, 3034.74612775, .21252668, .20469106)),
    "saturn": ((9.53667594, .05386179, 2.48599187, 49.95424423, 92.59887831, 113.66242448),
               (-.00125060, -.00050991, .00193609, 1222.49362201, -.41897216, -.28867794)),
    "uranus": ((19.18916464, .04725744, .77263783, 313.23810451, 170.95427630, 74.01692503),
               (-.00196176, -.00004397, -.00242939, 428.48202785, .40805281, .04240589)),
    "neptune": ((30.06992276, .00859048, 1.77004347, -55.12002969, 44.96476227, 131.78422574),
                (.00026291, .00005105, .00035372, 218.45945325, -.32241464, -.00508664)),
    # J2000 osculating elements, linear mean-longitude rate only (approx.).
    "pluto": ((39.48211675, .24882730, 17.14001206, 128.2932, 224.0670, 110.3037),
              (0, 0, 0, 145.13, 0, 0)),
    "ceres": ((2.76580, .07850, 10.5930, 231.3620, 153.9900, 80.3930),
              (0, 0, 0, 7819.0, 0, 0)),
}

# Lunar offset, exaggerated only at draw time, never in physics.
MOON_PERIOD_DAYS = 27.321661
MOON_SEMI_MAJOR_AU = 0.00257
MOON_INCLINATION = radians(5.145)


def elements(name, days):
    """Return (a, e, i, mean anomaly, perihelion, node) for a body."""
    if not FIRST <= days <= LAST:
        raise ValueError("Use dates from 1800 to 2050.")
    base, rate = ELEMENTS[name]
    a, e, i, l, p, n = [a + b * days / 36525 for a, b in zip(base, rate)]
    return a, e, radians(i), radians((l - p + 180) % 360 - 180), radians(p - n), radians(n)


def anomaly(m, e):
    """Solve Kepler's equation E - e sin E = m by Newton iteration."""
    E = m
    for _ in range(24):
        update = (E - e * sin(E) - m) / (1 - e * cos(E))
        E -= update
        if abs(update) < 1e-13:
            break
    return E


def position_with_angle(el, E):
    a, e, i, m, w, n = el
    x = a * (cos(E) - e)
    y = a * sqrt(1 - e * e) * sin(E)
    xx = x * cos(w) - y * sin(w)
    yy = x * sin(w) + y * cos(w)
    return (xx * cos(n) - yy * cos(i) * sin(n),
            xx * sin(n) + yy * cos(i) * cos(n),
            yy * sin(i))


def orbit(name, days, n=96):
    """Sample the full osculating orbit as a closed polyline (n + 1 points)."""
    el = elements(name, days)
    return [position_with_angle(el, i * 2 * pi / n) for i in range(n + 1)]


def planet(name, days):
    el = elements(name, days)
    return position_with_angle(el, anomaly(el[3], el[1]))


def lunar_offset(days):
    """Approximate geocentric Moon offset in AU (circular, inclined)."""
    phase = 2 * pi * days / MOON_PERIOD_DAYS
    x = MOON_SEMI_MAJOR_AU * cos(phase)
    y = MOON_SEMI_MAJOR_AU * sin(phase)
    return (x, y * cos(MOON_INCLINATION), y * sin(MOON_INCLINATION))


def body_position(name, days):
    """Heliocentric position in AU for any modelled Solar System body."""
    if name == "sun":
        return (0.0, 0.0, 0.0)
    if name == "moon":
        e = planet("earth", days)
        dx, dy, dz = lunar_offset(days)
        return (e[0] + dx, e[1] + dy, e[2] + dz)
    return planet(name, days)


def velocity(name, days, dt=0.05):
    """Heliocentric velocity in AU/day by central difference.

    At the coverage edges a central difference would step outside 1800-2050 and
    raise; use a one-sided difference there instead of failing on a valid date.
    """
    if days - dt < FIRST:
        a = body_position(name, days)
        b = body_position(name, days + dt)
        return tuple((y - x) / dt for x, y in zip(a, b))
    if days + dt > LAST:
        a = body_position(name, days - dt)
        b = body_position(name, days)
        return tuple((y - x) / dt for x, y in zip(a, b))
    a = body_position(name, days - dt)
    b = body_position(name, days + dt)
    return tuple((y - x) / (2 * dt) for x, y in zip(a, b))


def speed_kms(name, days):
    v = velocity(name, days)
    return sqrt(sum(c * c for c in v)) * AU_PER_DAY_KMS


def distance(a, b, days):
    """Distance in AU between two modelled bodies (or a fixed point)."""
    pa = a if isinstance(a, (tuple, list)) else body_position(a, days)
    pb = b if isinstance(b, (tuple, list)) else body_position(b, days)
    return sqrt(sum((x - y) ** 2 for x, y in zip(pa, pb)))


def compress(vec, factor=4):
    """Log-compress a radial vector for readable orrery layouts."""
    r = sqrt(sum(x * x for x in vec))
    if r == 0:
        return tuple(vec)
    return tuple(x * log1p(factor * r) / r for x in vec)


def sky_unit(ra_deg, dec_deg):
    """Unit vector for a right ascension and declination in degrees."""
    a, d = radians(ra_deg), radians(dec_deg)
    return (cos(d) * cos(a), cos(d) * sin(a), sin(d))


def sky_coords(ra_deg, dec_deg, distance):
    """Cartesian position in arbitrary distance units from RA/Dec."""
    a, d = radians(ra_deg), radians(dec_deg)
    return (distance * cos(d) * cos(a), distance * cos(d) * sin(a), distance * sin(d))


def sky_units(ra_deg, dec_deg, distance_ly, scale=60.0):
    """Log-compressed 3D sky position in scene units.

    The direction is the true RA/Dec direction.  The radius is compressed so
    that the Solar System, the stellar neighbourhood and extragalactic space
    can share one camera.  Ordering by true distance is preserved.
    """
    radius = 0.0 if distance_ly <= 0 else scale * log1p(distance_ly / 10.0)
    u = sky_unit(ra_deg, dec_deg)
    return tuple(c * radius for c in u)


def days_for(value):
    text = value.strip().replace("Z", "")
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    result = (dt - J2000).total_seconds() / 86400
    if not FIRST <= result <= LAST:
        raise ValueError("Use dates from 1800 to 2050.")
    return result


def date_for(days):
    return (J2000 + timedelta(days=days)).strftime("%Y-%m-%d")


def utc_for(days):
    return J2000 + timedelta(days=days)


def utc_text(days):
    return utc_for(days).strftime("%Y-%m-%d %H:%M UTC")


def julian_date(days):
    """Julian Date for a day offset from J2000."""
    return JULIAN_J2000 + days


def days_from_julian(jd):
    return jd - JULIAN_J2000


def format_au(value):
    """Compact human-readable distance in AU."""
    if value < 0.01:
        return f"{value * AU_KM:,.0f} km"
    return f"{value:,.2f} AU"


def format_ly(value):
    if value >= 1e6:
        return f"{value / 1e6:,.2f} Mly"
    if value >= 1e3:
        return f"{value / 1e3:,.1f} kly"
    return f"{value:,.1f} ly"


__all__ = [
    "J2000", "FIRST", "LAST", "JULIAN_J2000", "AU_KM", "AU_PER_DAY_KMS", "JPL",
    "ELEMENTS", "MOON_PERIOD_DAYS", "MOON_SEMI_MAJOR_AU", "elements", "anomaly",
    "position_with_angle", "orbit", "planet", "body_position", "lunar_offset",
    "velocity", "speed_kms", "distance", "compress", "sky_unit", "sky_coords",
    "sky_units", "days_for", "date_for", "utc_for", "utc_text", "julian_date",
    "days_from_julian", "format_au", "format_ly",
]
