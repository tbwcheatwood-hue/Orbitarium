"""Catalog access, physical metadata and fuzzy search.

JSON assets stay the source of truth.  Physical constants that the renderer
and telemetry need are read from an optional ``physical`` block in
``catalog.json``, with a built-in fallback so older data still loads.
"""
from __future__ import annotations

import json
from pathlib import Path

ASSETS = Path(__file__).resolve().parent.parent / "assets"

GROUPS = ["Solar System", "Exoplanets", "Galaxies", "Nebulae", "Black holes"]
COLORS = dict(sun="#ffbe65", mercury="#a6a0a5", venus="#dab384", earth="#5d9aff",
              moon="#afbbd2", mars="#f68e68", jupiter="#eac293", saturn="#f1d09a",
              uranus="#85dedb", neptune="#6289ec", pluto="#c9b8a8", ceres="#9a958f")
RADII = dict(sun=17, mercury=4, venus=6, earth=7, moon=4, mars=5, jupiter=12,
             saturn=10, uranus=8, neptune=8, pluto=4, ceres=3)

# radius_km, mass_kg, rotation_h, axial_tilt_deg, atmosphere, rings
PHYSICAL = {
    "sun": dict(radius_km=696340.0, mass_kg=1.9885e30, rotation_h=609.12, axial_tilt_deg=7.25,
                atmosphere=None, rings=None, spectral="G2V"),
    "mercury": dict(radius_km=2439.7, mass_kg=3.3011e23, rotation_h=1407.6, axial_tilt_deg=0.034,
                    atmosphere=None, rings=None),
    "venus": dict(radius_km=6051.8, mass_kg=4.8675e24, rotation_h=-5832.5, axial_tilt_deg=177.36,
                  atmosphere="#e8d3a0", rings=None),
    "earth": dict(radius_km=6371.0, mass_kg=5.9722e24, rotation_h=23.9345, axial_tilt_deg=23.44,
                  atmosphere="#5b9dff", rings=None),
    "moon": dict(radius_km=1737.4, mass_kg=7.342e22, rotation_h=655.72, axial_tilt_deg=6.68,
                 atmosphere=None, rings=None),
    "mars": dict(radius_km=3389.5, mass_kg=6.4171e23, rotation_h=24.6229, axial_tilt_deg=25.19,
                 atmosphere="#e0a07a", rings=None),
    "jupiter": dict(radius_km=69911.0, mass_kg=1.8982e27, rotation_h=9.925, axial_tilt_deg=3.13,
                    atmosphere="#e8c79a", rings=None, bands=True),
    "saturn": dict(radius_km=58232.0, mass_kg=5.6834e26, rotation_h=10.56, axial_tilt_deg=26.73,
                   atmosphere="#f0d7a6", rings=dict(inner=1.24, outer=2.27, color="#e6d3a6"), bands=True),
    "uranus": dict(radius_km=25362.0, mass_kg=8.6810e25, rotation_h=-17.24, axial_tilt_deg=97.77,
                   atmosphere="#9fe9e4", rings=dict(inner=1.6, outer=2.0, color="#b9d8dd"), bands=True),
    "neptune": dict(radius_km=24622.0, mass_kg=1.02413e26, rotation_h=16.11, axial_tilt_deg=28.32,
                    atmosphere="#7fa8ff", rings=None, bands=True),
    "pluto": dict(radius_km=1188.3, mass_kg=1.303e22, rotation_h=-153.29, axial_tilt_deg=122.53,
                  atmosphere="#bcd6ff", rings=None, icy=True),
    "ceres": dict(radius_km=469.7, mass_kg=9.3839e20, rotation_h=9.074, axial_tilt_deg=4.0,
                  atmosphere=None, rings=None, icy=True),
}

HOLE = {
    "id": "black-hole", "name": "Schwarzschild lab", "group": "Black holes",
    "summary": "Vary the impact parameter of a light ray near an ideal spherical black hole. "
               "Compare the ray's capture or escape with the analytic critical value.",
    "facts": {
        "Model": "Schwarzschild spacetime: no spin or electric charge",
        "Event horizon": "1 rₛ",
        "Photon sphere": "1.5 rₛ (unstable circular path for light)",
        "ISCO": "3 rₛ for massive test particles on circular orbits",
        "Critical impact parameter": "(3√3/2) rₛ ≈ 2.598 rₛ",
        "Clock ratio": "√(1 − rₛ/r), stationary observer versus one far away",
        "Ray equation": "u″ + u = 3u²/2, where u = rₛ/r; RK4 integration in azimuth",
    },
    "sources": [
        {"label": "Sean Carroll: Lecture Notes on General Relativity, Schwarzschild geodesics",
         "url": "https://arxiv.org/abs/gr-qc/9712019"},
        {"label": "NASA scientific visualization",
         "url": "https://science.nasa.gov/svs/isolated-black-hole-visualization/"},
        {"label": "EHT observations via ESO",
         "url": "https://www.eso.org/public/images/eso2208-eht-mwd/"},
    ],
}

GRAVITY_G = 6.67430e-11


def load(name, default):
    path = ASSETS / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def shade(color, n):
    """Scale an ``#rrggbb`` colour by n, clamped to 0..255."""
    col = tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(c * n))) for c in col)


def fuzzy_score(query, text):
    """Score a fuzzy subsequence match.  Higher is better; 0 means no match."""
    q = query.casefold().strip()
    t = text.casefold().strip()
    if not q:
        return 1.0
    if t.startswith(q):
        return 100.0 - len(t) * 0.02
    at = t.find(q)
    if at >= 0:
        return 70.0 - at * 0.5 - len(t) * 0.02
    pos = 0
    gaps = 0
    last = -1
    for ch in q:
        i = t.find(ch, pos)
        if i < 0:
            return 0.0
        gaps += i - last - 1
        last = i
        pos = i + 1
    return max(1.0, 35.0 - gaps * 0.6 - len(t) * 0.02)


class Catalog:
    """Loaded, read-only view of the bundled atlas data."""

    def __init__(self, assets: Path = ASSETS):
        self.assets = Path(assets)
        self.rows = load("catalog.json", []) + [json.loads(json.dumps(HOLE))]
        self.byid = {}
        for row in self.rows:
            row.setdefault("color", COLORS.get(row["id"], "#a9c4ec"))
            self.byid[row["id"]] = row
        self.images = load("images.json", {})
        self.textures = load("textures.json", {})
        self.studies = load("studies.json", [])

    # -- groups -----------------------------------------------------------
    def group_rows(self, group):
        return [row for row in self.rows if row.get("group") == group]

    def groups(self):
        return [g for g in GROUPS if any(r["group"] == g for r in self.rows)]

    # -- physical data ----------------------------------------------------
    def physical(self, ident):
        row = self.byid.get(ident, {})
        base = dict(PHYSICAL.get(ident, {}))
        base.update(row.get("physical") or {})
        return base

    def radius_km(self, ident):
        return float(self.physical(ident).get("radius_km", 0.0))

    def mass_kg(self, ident):
        return float(self.physical(ident).get("mass_kg", 0.0))

    def surface_gravity(self, ident):
        """Surface gravity in m/s^2, or None when mass/radius are unknown."""
        radius = self.radius_km(ident)
        mass = self.mass_kg(ident)
        if radius <= 0 or mass <= 0:
            return None
        return GRAVITY_G * mass / (radius * 1000.0) ** 2

    def body_type(self, ident):
        row = self.byid.get(ident, {})
        group = row.get("group")
        if ident == "black-hole":
            return "blackhole"
        if group == "Solar System":
            if ident == "sun":
                return "star"
            if ident in ("moon",):
                return "moon"
            if ident in ("pluto", "ceres"):
                return "dwarf"
            return "planet"
        if group == "Exoplanets":
            return "exoplanet"
        if group == "Galaxies":
            return "galaxy"
        if group == "Nebulae":
            return "nebula"
        return "object"

    def texture_file(self, ident):
        entry = self.textures.get(ident)
        if not entry:
            return None
        path = self.assets / entry.get("file", "")
        return path if path.is_file() else None

    def distance_ly(self, ident):
        try:
            value = float(self.byid.get(ident, {}).get("distance_ly", 0) or 0)
        except (TypeError, ValueError):
            return 0.0
        return value

    # -- search -----------------------------------------------------------
    def search(self, query, limit=16, group=None):
        query = (query or "").strip()
        scored = []
        for row in self.rows:
            if group and row.get("group") != group:
                continue
            score = fuzzy_score(query, row.get("name", ""))
            if score <= 0 and query:
                score = fuzzy_score(query, row["id"]) * 0.7
            if query and score <= 0:
                continue
            scored.append((score, row))
        scored.sort(key=lambda item: (-item[0], item[1]["name"]))
        return [row for _, row in scored[:limit]]

    def related_studies(self, ident):
        row = self.byid.get(ident, {})
        keys = {ident}
        if ident in ("m87", "black-hole"):
            keys |= {"M87", "Sagittarius"}
        if ident in ("earth", "mars", "venus", "moon"):
            keys |= {"TRAPPIST", "Proxima"}
        found = []
        for study in self.studies:
            text = (study.get("title", "") + " " + study.get("conclusion", "")).casefold()
            if any(k.casefold() in text for k in keys):
                found.append(study)
        if not found and row.get("group") in ("Galaxies", "Nebulae"):
            found = self.studies[:1]
        return found
