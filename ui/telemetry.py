"""Live telemetry rows for the selected catalog object."""
from __future__ import annotations

import math

from sim import ephemeris as eph
from sim import relativity as rel


def _fmt(value, digits=2):
    if value is None:
        return "—"
    if abs(value) >= 1000:
        return f"{value:,.0f}"
    return f"{value:,.{digits}f}"


def _fmt_km(km):
    if km is None or km <= 0:
        return "—"
    return f"{km:,.0f} km"


def rows_for(catalog, state, system=None):
    """Return an ordered list of (label, value) strings for the drawer."""
    ident = state.selected
    row = catalog.byid.get(ident, {})
    physical = catalog.physical(ident)
    group = row.get("group", "")
    rows = []
    if ident == "black-hole":
        rows.extend([
            ("Model", "Schwarzschild, no spin"),
            ("Impact b/rₛ", f"{state.impact:.3f}"),
            ("Clock probe r/rₛ", f"{state.probe:.2f}"),
            ("Mass", f"{state.black_hole_mass:,.3g} M☉"),
            ("Horizon", f"{rel.schwarzschild_radius_km(state.black_hole_mass):,.4g} km"),
            ("Critical b", f"{rel.B_CRITICAL:.3f} rₛ"),
        ])
        return rows

    radius = physical.get("radius_km")
    mass = physical.get("mass_kg")
    gravity = catalog.surface_gravity(ident)
    rows.append(("Radius", _fmt_km(radius)))
    rows.append(("Surface gravity", "—" if gravity is None else f"{gravity:,.2f} m/s²"))
    if mass:
        rows.append(("Mass", f"{mass:.4g} kg"))
    if physical.get("rotation_h") is not None and physical.get("rotation_h") != 0:
        rows.append(("Rotation", f"{abs(float(physical['rotation_h'])):,.2f} h"))
    if physical.get("axial_tilt_deg") is not None:
        rows.append(("Axial tilt", f"{float(physical['axial_tilt_deg']):,.2f}°"))

    if system is not None:
        body = system.get(ident)
        sun = system.get("sun")
        if body is not None:
            speed = math.sqrt(sum(c * c for c in body.vel)) * eph.AU_PER_DAY_KMS
            rows.append(("Orbital speed", f"{speed:,.2f} km/s"))
            if sun is not None:
                rows.append(("Distance to Sun", eph.format_au(math.dist(body.pos, sun.pos))))
            earth = system.get("earth")
            if earth is not None and earth is not body:
                rows.append(("Distance to Earth", eph.format_au(math.dist(body.pos, earth.pos))))
            rows.append(("N-body mass", f"{body.mass:.3g} M☉"))
            return rows

    modelled = ident in eph.ELEMENTS or ident in ("sun", "moon")
    if modelled:
        days = state.days
        try:
            speed = 0.0 if ident == "sun" else eph.speed_kms(ident, days)
            rows.append(("Orbital speed", f"{speed:,.2f} km/s"))
            if ident != "sun":
                rows.append(("Distance to Sun", eph.format_au(eph.distance("sun", ident, days))))
            if ident not in ("earth", "sun"):
                rows.append(("Distance to Earth", eph.format_au(eph.distance("earth", ident, days))))
        except (KeyError, ValueError):
            pass

    if group and group != "Solar System":
        ly = catalog.distance_ly(ident)
        if ly > 0:
            rows.append(("Distance", eph.format_ly(ly)))
        ra, dec = row.get("ra_deg"), row.get("dec_deg")
        if isinstance(ra, (int, float)) and isinstance(dec, (int, float)):
            rows.append(("Sky position", f"RA {ra:.2f}° · Dec {dec:+.2f}°"))
        rows.append(("Marker", "Observed target, not a surface"))
    return rows


def compare_radius(catalog, ident, display_radius):
    """Earth radius in display units for the size comparison overlay."""
    radius_km = catalog.radius_km(ident)
    if radius_km <= 0:
        return None, 1.0
    ratio = 6371.0 / radius_km
    return min(display_radius * ratio, display_radius * 1.4), ratio


def notes_for(catalog, ident):
    row = catalog.byid.get(ident, {})
    summary = row.get("summary", "")
    studies = catalog.related_studies(ident)
    if studies:
        names = "; ".join(study.get("title", "") for study in studies[:2])
        return f"{summary}\n\nRelated studies: {names}."
    return summary
