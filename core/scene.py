"""Scene documents shared with the OpenGL renderer.

A scene document is plain JSON-friendly data: no Tk objects, no GL objects.
The atlas writes one to a temporary file; ``engine.renderer`` interpolates
between the orrery and true-scale fields so the scale switch is smooth.
"""
from __future__ import annotations

import math

from sim import ephemeris as eph
from sim.ephemeris import AU_KM, compress
from core.catalog import GROUPS
from core.settings import Settings

GALACTIC_POLE = eph.sky_unit(192.85948, 27.12825)
GALACTIC_CENTER = eph.sky_unit(266.40499, -28.93617)
MODELED = set(eph.ELEMENTS) | {"sun", "moon"}
KIND_COLORS = {
    "exoplanet": "#d9b8ff",
    "galaxy": "#dbb4f4",
    "nebula": "#79c8ef",
}
DEEP_SIZES = {"exoplanet": 0.09, "galaxy": 1.5, "nebula": 1.2, "object": 0.7}


def orrery_radius(radius_km, kind="planet"):
    """Visible radius in scene units for the compressed layout."""
    base = 0.022 if kind == "moon" else 0.045
    return base + 0.018 * math.log10(max(float(radius_km), 1.0) / 1000.0)


def visual_radius(radius_km, kind="planet"):
    return orrery_radius(radius_km, kind)


def true_radius(radius_km):
    return max(float(radius_km), 1.0) / AU_KM


def _unit(vec):
    n = math.sqrt(sum(c * c for c in vec))
    if n < 1e-12:
        return (1.0, 0.0, 0.0)
    return tuple(c / n for c in vec)


def _circle(center, radius, n=96):
    cx, cy, cz = center
    return [(cx + radius * math.cos(2 * math.pi * i / n),
             cy + radius * math.sin(2 * math.pi * i / n),
             cz) for i in range(n + 1)]


def _compress_circle(center, radius, n=96):
    return [compress(point) for point in _circle(center, radius, n)]


def _body_common(row, catalog, kind):
    physical = catalog.physical(row["id"])
    radius_km = float(physical.get("radius_km", 0.0) or 0.0)
    entry = catalog.textures.get(row["id"]) or {}
    return {
        "id": row["id"],
        "name": row["name"],
        "type": kind,
        "color": row.get("color", KIND_COLORS.get(row.get("group"), "#a9c4ec")),
        "radius_km": radius_km,
        "radius": max(0.022, visual_radius(radius_km, kind)),
        "radius_true": true_radius(radius_km),
        "texture": entry.get("file") if entry else None,
        "normal_texture": entry.get("normal") if entry else None,
        "specular_texture": entry.get("specular") if entry else None,
        "night_texture": entry.get("night") if entry else None,
        "clouds": row["id"] in ("earth", "venus"),
        "axial_tilt": float(physical.get("axial_tilt_deg", 0.0) or 0.0),
        "spin_hours": float(physical.get("rotation_h", 0.0) or 0.0),
        "atmosphere": physical.get("atmosphere"),
        "rings": physical.get("rings"),
        "bands": bool(physical.get("bands")),
        "icy": bool(physical.get("icy")),
        "night": row["id"] == "earth",
        "spectral": physical.get("spectral"),
    }


def _solar(scene, state, catalog):
    days = state.days
    scene["mode"] = "solar"
    scene["label"] = "SOLAR SYSTEM"
    scene["note"] = (f"JPL J2000 elements · {eph.utc_text(days)} · "
                     f"{'true scale' if state.scale_mode == 'true' else 'orrery scale (distances compressed)'}")
    focus_distance = 3.0
    for row in catalog.group_rows("Solar System"):
        ident = row["id"]
        if ident not in MODELED:
            continue
        kind = catalog.body_type(ident)
        body = _body_common(row, catalog, kind)
        if ident == "sun":
            position = (0.0, 0.0, 0.0)
            display = (0.0, 0.0, 0.0)
        elif ident == "moon":
            earth = eph.planet("earth", days)
            position = eph.body_position("moon", days)
            direction = _unit(tuple(position[i] - earth[i] for i in range(3)))
            display = tuple(compress(earth)[i] + direction[i] * 0.17 for i in range(3))
        else:
            position = eph.body_position(ident, days)
            display = compress(position)
        body["pos"] = list(display)
        body["pos_true"] = list(position)
        body["fade"] = 1.0
        scene["bodies"].append(body)
        if ident == state.selected:
            if state.scale_mode == "true":
                focus_distance = max(0.010, body["radius_true"] * 6.0)
            else:
                focus_distance = max(0.30, body["radius"] * 5.6)
    scene["focus_distance"] = focus_distance
    for ident in eph.ELEMENTS:
        row = catalog.byid.get(ident)
        if not row:
            continue
        points = eph.orbit(ident, days)
        scene["lines"].append({
            "id": ident,
            "color": "#6fa4c9" if ident == state.selected else "#263c5a",
            "width": 2.0 if ident == state.selected else 1.0,
            "points": [list(compress(point)) for point in points],
            "points_true": [list(point) for point in points],
        })
    # A faint ecliptic reference ring helps orientation when zoomed out.
    ref = 3.2 if state.scale_mode == "orrery" else 32.0
    scene["lines"].append({
        "id": "ecliptic",
        "color": "#1d2b42",
        "width": 1.0,
        "points": [list(compress(point)) for point in _circle((0, 0, 0), ref)],
        "points_true": [list(point) for point in _circle((0, 0, 0), ref)],
    })


def _sky(scene, state, catalog):
    scene["mode"] = "sky"
    scene["label"] = state.group.upper()
    scene["note"] = "True RA/Dec directions · log-compressed distances · markers are not surfaces"
    scene["focus_distance"] = 6.0
    for row in catalog.group_rows(state.group):
        try:
            ra = float(row.get("ra_deg"))
            dec = float(row.get("dec_deg"))
            ly = float(row.get("distance_ly") or 0)
        except (TypeError, ValueError):
            continue
        if ly <= 0:
            continue
        kind = catalog.body_type(row["id"])
        body = _body_common(row, catalog, kind)
        body["radius"] = DEEP_SIZES.get(kind, 0.8)
        body["radius_true"] = body["radius"]
        position = eph.sky_units(ra, dec, ly, scale=60.0)
        body["pos"] = list(position)
        body["pos_true"] = list(position)
        body["distance_ly"] = ly
        body["fade_start"] = max(2.0, math.dist((0, 0, 0), position) * 0.18)
        body["fade_end"] = max(body["fade_start"] + 2.0, math.dist((0, 0, 0), position) * 0.75)
        scene["bodies"].append(body)
        if row["id"] == state.selected:
            scene["focus_distance"] = max(1.2, body["radius"] * 3.2)
    # Faint galactic plane marker and Solar-neighbourhood origin.
    scene["lines"].append({
        "id": "neighbourhood",
        "color": "#22344f", "width": 1.0,
        "points": [list(compress(point)) for point in _circle((0, 0, 0), 1.0, 48)],
        "points_true": [list(point) for point in _circle((0, 0, 0), 1.0, 48)],
    })


def _sandbox(scene, state, system, trails, catalog):
    scene["mode"] = "sandbox"
    scene["label"] = "N-BODY SANDBOX"
    scene["note"] = "Velocity Verlet · G = 4π² AU³ M☉⁻¹ yr⁻² · trail history is not ephemeris data"
    scene["focus_distance"] = 3.0
    position_by_id = system.positions() if system else {}
    for body in (system.bodies if system else []):
        kind = "star" if body.kind in ("star", "rogue-star") else (
            "blackhole" if body.kind == "black-hole" else "planet")
        entry = catalog.byid.get(body.id, {})
        item = _body_common(entry or {"id": body.id, "name": body.name, "color": body.color}, catalog, kind)
        item.update({
            "id": body.id, "name": body.name, "type": body.kind,
            "color": body.color, "radius_km": body.radius_km,
            "radius": max(0.03, visual_radius(body.radius_km, "moon" if body.kind == "asteroid" else "planet")),
            "radius_true": true_radius(body.radius_km),
            "pos": list(compress(body.pos)), "pos_true": list(body.pos),
        })
        scene["bodies"].append(item)
        if body.id == state.selected:
            scene["focus_distance"] = max(0.18, item["radius"] * 3.4)
    for ident, points in (trails or {}).items():
        if len(points) < 2:
            continue
        scene["trails"].append({
            "id": ident,
            "color": (catalog.byid.get(ident, {}).get("color") or "#7fc7e8"),
            "points": [list(compress(p)) for p in points],
            "points_true": [list(p) for p in points],
        })
    if state.overlays and system:
        body = system.get(state.selected)
        primary = system.get("sun")
        if body and primary and body is not primary:
            try:
                radius = system.hill_radius(body.id, "sun")
                scene["overlays"].append({
                    "kind": "hill", "color": "#4fd1c5", "width": 1.5,
                    "points": [list(compress(p)) for p in _circle(body.pos, radius)],
                    "points_true": [list(p) for p in _circle(body.pos, radius)],
                })
                for name, point in system.lagrange("sun", body.id).items():
                    mark = 0.035 if state.scale_mode == "orrery" else 0.012
                    scene["overlays"].append({
                        "kind": name, "color": "#f6c177", "width": 1.5,
                        "points": [list(compress(p)) for p in _circle(point, mark, 12)],
                        "points_true": [list(p) for p in _circle(point, mark, 12)],
                        "label": name,
                        "label_pos": list(compress(point)),
                    })
            except ValueError:
                pass
    _ = position_by_id


def build_scene(state, catalog, system=None, trails=None, settings=None):
    """Build the JSON-friendly scene document for the renderer."""
    settings = settings or Settings()
    scene = {
        "version": 2,
        "mode": "solar",
        "group": state.group,
        "label": "ORBITARIUM",
        "note": "",
        "date": eph.date_for(state.days),
        "utc": eph.utc_text(state.days),
        "days": state.days,
        "selected": state.selected,
        "focus": state.selected,
        "focus_revision": state.focus_revision,
        "focus_distance": 3.0,
        "scale": state.scale_mode,
        "scale_blend": 1.0 if state.scale_mode == "true" else 0.0,
        "compare": bool(state.compare),
        "hud": bool(state.hud),
        "free_fly": bool(state.free_fly),
        "paused": bool(state.paused),
        "caption": getattr(state, "caption", ""),
        "revision": state.revision,
        "fov": float(settings.fov_deg),
        "settings": {
            "bloom": bool(settings.bloom),
            "exposure": float(settings.exposure),
            "bloom_strength": float(settings.bloom_strength),
            "clouds": bool(settings.clouds),
            "atmospheres": bool(settings.atmospheres),
            "rings": bool(settings.rings),
            "milky_way": bool(settings.milky_way),
            "starfield": bool(settings.starfield),
            "fov": float(settings.fov_deg),
            "damping": float(settings.damping),
            "mouse_sensitivity": float(settings.mouse_sensitivity),
            "invert_y": bool(settings.invert_y),
            "freefly_speed": float(settings.freefly_speed),
        },
        "bodies": [],
        "lines": [],
        "trails": [],
        "overlays": [],
        "blackhole": {
            "impact": float(state.impact),
            "mass": float(state.black_hole_mass),
            "probe": float(state.probe),
        },
        "stars": {"count": 3200, "seed": 1701},
        "galactic_pole": list(GALACTIC_POLE),
        "galactic_center": list(GALACTIC_CENTER),
    }
    if state.group == "Black holes":
        scene["mode"] = "blackhole"
        scene["label"] = "SCHWARZSCHILD LENS"
        scene["note"] = "Ray-marched null geodesics · non-rotating, uncharged black hole"
        scene["focus_distance"] = 26.0
        return scene
    if state.sandbox and system is not None:
        _sandbox(scene, state, system, trails, catalog)
    elif state.group == "Solar System":
        _solar(scene, state, catalog)
    elif state.group in GROUPS:
        _sky(scene, state, catalog)
    else:
        scene["note"] = "No scene for this group."
    return scene
