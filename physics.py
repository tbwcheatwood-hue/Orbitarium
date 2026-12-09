"""Compatibility facade for the original ``physics`` module name.

The implementation now lives in :mod:`sim.ephemeris` and :mod:`sim.relativity`.
Existing imports (``import physics as p``) keep working unchanged.
"""
from sim.ephemeris import (  # noqa: F401
    J2000, FIRST, LAST, JULIAN_J2000, AU_KM, AU_PER_DAY_KMS, JPL, ELEMENTS,
    elements, anomaly, position_with_angle, orbit, planet, body_position,
    lunar_offset, velocity, speed_kms, distance, compress, sky_unit,
    sky_coords, sky_units, days_for, date_for, utc_for, utc_text, julian_date,
    days_from_julian, format_au, format_ly,
)
from sim.relativity import (  # noqa: F401
    B_CRITICAL, EHT, GR, clock_ratio, schwarzschild_radius_km, ray,
)
