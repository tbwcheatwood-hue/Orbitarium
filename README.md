# Orbitarium · Universe Atlas & Physics Lab

Orbitarium is an offline desktop atlas and real-time 3D space explorer. The
desktop window holds the catalog, images, papers, telemetry, timeline,
command palette and N-body controls. **Open 3D view** starts a separate
OpenGL 3.3 viewport; if OpenGL or Pyglet is unavailable, the atlas canvas
still works and explains what is missing.

## Install and launch

Python 3.10 or newer is required. Tk is part of the standard library on most
platforms; on Debian/Ubuntu install `python3-tk` if `python3 -m tkinter` cannot
open a test window.

### Local virtual environment (recommended)

```sh
./Launch-Orbitarium.sh --setup     # creates .venv and installs requirements
./Launch-Orbitarium.sh
```

On Windows:

```bat
Launch-Orbitarium.cmd --setup
Launch-Orbitarium.cmd
```

`requirements.txt` pins `pyglet>=2.1,<3`. Pillow is optional and only used by
the observation-image viewer; without it the viewer shows a short notice and
the source links still work. Pyglet is no longer vendored in this repository.

If you prefer the system interpreter:

```sh
python3 -m pip install --user "pyglet>=2.1,<3" Pillow
python3 app.py
```

### Debian / Ubuntu package

```sh
pkg="$HOME/Downloads/orbitarium_0.2.0_all.deb"
dpkg-deb --info "$pkg" && sudo apt install "$pkg"
```

The package installs the atlas and launcher. Pyglet 2.1 is not in every
distribution repository; if the 3D view reports a missing or old Pyglet, run
`sudo apt install python3-venv`, then in `/usr/share/orbitarium`:

```sh
sudo python3 -m venv .venv
sudo ./.venv/bin/pip install "pyglet>=2.1,<3"
```

The `orbitarium` launcher uses `/usr/share/orbitarium/.venv` when it exists.

## Controls

| Where | Input | Action |
| --- | --- | --- |
| Atlas | `H` | Hide or show the whole HUD for clean viewing |
| Atlas | `Ctrl+K` | Quick Jump fuzzy palette (objects and tours) |
| Atlas | Drag / wheel / arrows | Orbit, zoom, nudge the live canvas |
| Timeline | Scrubber | Jump to any date from 1800 to 2050 |
| Timeline | Play / Reverse / speed slider | Time warp from real time to 100 years per second |
| Timeline | Orrery / True scale | Animate between readable and physical proportions |
| Timeline | N-body | Toggle the Velocity Verlet sandbox |
| Timeline | Free-fly | Ask the 3D view for 6-DOF flight |
| Timeline | Sound | Enable the procedural ambience and UI tones (starts muted) |
| 3D view | Drag / wheel | Orbit / zoom |
| 3D view | `F` | Free flight |
| 3D view | `W A S D` / `Q E` | Move / roll in free flight |
| 3D view | Wheel in free flight | Speed multiplier |
| 3D view | `H` / `R` / `C` | HUD / reset camera / Earth size comparison |

## What is modelled

- **J2000 Solar System.** Heliocentric positions use NASA/JPL's approximate
  planetary elements (Table 1). Pluto and Ceres use J2000 osculating elements
  with a linear mean-longitude rate, so they are approximate. The Moon uses a
  circular, inclined geocentric orbit. Positions are for orientation and
  teaching, not precision pointing or mission planning.
- **Time machine.** One Julian Date clock drives the orbits. Presets cover
  real time, 1 hour/s, 1 day/s, 30 days/s, 1 year/s, 10 years/s and
  100 years/s, with pause and reverse. Dates are limited to 1800–2050.
- **Scale modes.** *Orrery scale* log-compresses distances and exaggerates
  radii so the inner planets are readable. *True scale* uses AU distances and
  real radii, so planets become tiny beside their orbits. The renderer
  interpolates between both representations.
- **N-body sandbox.** The Sun and ten catalog planets start from the ephemeris
  at the selected date. Spawn a rogue star, a 10 M☉ black hole, a planet or an
  asteroid with a mass and a 3D velocity vector. Velocity Verlet is the
  default; RK4 is available in `sim/nbody.py`. Hill spheres and L1–L5 are
  two-body, coplanar estimates. *Reset to ephemeris* restores the date's
  initial conditions.
- **Deep sky.** Galaxies, nebulae and exoplanets keep their true RA/Dec
  directions. Distance is log-compressed so the Solar System, the stellar
  neighbourhood and extragalactic space share one continuous camera; ordering
  by true distance is preserved. Markers are observation targets, not solid
  surfaces.
- **Black hole.** The 3D mode ray-marches null geodesics around a
  non-rotating, uncharged Schwarzschild hole and draws an accretion disk. The
  desktop lab still integrates the equatorial ray equation
  `u″ + u = 3u²/2` and reports the analytic critical impact parameter
  `3√3/2 rₛ`. This is not an EHT image reconstruction or a magnetohydrodynamic
  accretion simulation.
- **Rendering.** OpenGL 3.3 core shaders use a logarithmic depth buffer,
  equirectangular diffuse maps with normal/bump, ocean glint and night-side
  city lights, procedural gas-giant/icy/rocky surfaces, Fresnel atmospheres,
  technical ring shadows, procedural solar plasma, an HDR bloom pass, a
  magnitude/spectral-class starfield and a Milky Way band. Missing textures or
  maps fall back to procedural shading; a missing audio device falls back to
  silence.

## Layout

| Path | Role |
| --- | --- |
| `app.py` | Thin Tk entrypoint |
| `core/` | Catalog, application state, scene documents |
| `engine/` | Renderer, shaders, post-processing, camera, audio |
| `sim/` | J2000 ephemeris, relativity probes, N-body sandbox |
| `ui/` | Atlas window, HUD theme, palette, telemetry, timeline |
| `gpu.py` | Compatibility launcher for the 3D view |
| `physics.py` | Compatibility facade for the original `physics` module |
| `assets/` | Catalog, images, texture manifests, studies |

## Verification

```sh
./.venv/bin/python -m unittest -v
ORBIT_GL_TEST=1 ./.venv/bin/python -m unittest test_shaders -v
```

The GUI test opens a real Tk window and needs a display. Provider tests use a
loopback HTTP fixture, not live model inference. The renderer has a timed smoke
mode:

```sh
./.venv/bin/python -m engine.renderer scene.json --smoke --screenshot shot.png
```

Run from this directory. `sh packaging/build-deb.sh` rebuilds the Debian
package. The GL path was verified with an AMD Mesa driver; hardware support
depends on the installed OpenGL 3.3 driver.

## Data and credits

`assets/catalog.json` keeps its original entries and adds a `physical` block
(radius, mass, rotation, axial tilt, atmosphere, rings) used by telemetry and
the renderer. Images, textures and studies keep their credits, source links
and usage notes in the JSON manifests. The optional local AI guide connects
only to loopback LM Studio (port 1234) or Ollama (11434); no model runs inside
Orbitarium and no catalog text leaves the machine unless you ask for a guide.
The app starts with sound off.
