# Orbitarium

**An offline universe atlas, J2000 orrery, N-body sandbox and real-time
OpenGL deep-sky explorer.**

Orbitarium is a native desktop exhibit. The Tk atlas holds a credited
catalog, observation images, source papers, live telemetry, a timeline and a
command palette. **Open 3D view** starts a separate OpenGL 3.3 viewport that
shows planets, rings, atmospheres, a procedural Sun, deep-sky targets and a
Schwarzschild black hole. The atlas still works when Pyglet, OpenGL or an
audio device is missing.

![Earth and the Moon in the Orbitarium 3D view](docs/screenshots/3d-earth-moon.png)

## Highlights

- **28-object atlas** in five sections: Solar System, Exoplanets, Galaxies,
  Nebulae and Black holes.
- **J2000 Solar System** with JPL approximate planetary elements, Pluto, Ceres,
  the Moon, a Julian Date clock and time warp from real time to 100 years/s.
- **Orrery and true scale** with a smooth camera transition between readable
  proportions and physical distances.
- **N-body sandbox** with Velocity Verlet, optional RK4, spawning, trails, Hill
  spheres and L1–L5.
- **Textured 3D planets** with normal/bump shading, ocean glint, night lights,
  clouds, atmospheres, ring shadows and procedural fallbacks.
- **Deep-sky placement** at true right ascension and declination, with
  log-compressed distance for one continuous zoom from the Solar System to
  extragalactic space.
- **Critically damped camera** and 6-DOF free flight.
- **Persistent settings** for the atlas, timeline, 3D renderer, camera and
  audio, with a tabbed live editor and safe JSON storage.
- **Dark HUD**, fuzzy quick-jump palette, timeline, telemetry drawer,
  Earth-size comparison, procedural audio and guided tours.
- **Optional local AI guide** that talks only to LM Studio or Ollama on the
  loopback interface. No model is bundled.

## Screenshots

### Atlas

| Solar System, orrery scale | Solar System, true scale |
| --- | --- |
| ![Solar System atlas](docs/screenshots/atlas-solar-system.png) | ![True-scale atlas](docs/screenshots/atlas-true-scale.png) |
| **Galaxies** | **Black-hole laboratory** |
| ![Galaxy atlas](docs/screenshots/atlas-galaxies.png) | ![Black-hole lab](docs/screenshots/atlas-black-hole.png) |

The atlas has an object index, catalog search, observation images, source
links, studies and a telemetry drawer. The timeline drives both the 2D canvas
and the 3D viewport.

### 3D view

| Earth and Moon | Saturn, true scale |
| --- | --- |
| ![Earth and Moon](docs/screenshots/3d-earth-moon.png) | ![Saturn in true scale](docs/screenshots/3d-saturn-true.png) |
| **Andromeda (procedural exhibit)** | **Cosmic Cliffs (procedural exhibit)** |
| ![Galaxy view](docs/screenshots/3d-galaxies.png) | ![Nebula view](docs/screenshots/3d-nebula.png) |
| **Schwarzschild lens** | **Exoplanet marker** |
| ![Black-hole lens](docs/screenshots/3d-black-hole.png) | ![Exoplanet marker](docs/screenshots/3d-exoplanets.png) |

The galaxy and nebula sprites are procedural exhibit markers, not photographs.
Their positions use the catalog's true RA/Dec directions. Observation images
are shown in the atlas and are credited in the JSON manifests.

## Quick start

### Requirements

- Python 3.10 or newer
- Tk (`python3-tk` on Debian/Ubuntu)
- OpenGL 3.3 for the 3D view
- Pyglet 2.1 or newer for the 3D view
- Pillow for the observation-image viewer (optional; the viewer explains when
  it is missing)

### Linux and macOS, from the checkout

```sh
cd Orbitarium
./Launch-Orbitarium.sh --setup     # creates .venv and installs requirements
./Launch-Orbitarium.sh             # atlas; use Open 3D view for the viewport
```

`--setup` is safe to run again; it reuses the existing virtual environment.

### Windows

```bat
cd Orbitarium
Launch-Orbitarium.cmd --setup
Launch-Orbitarium.cmd
```

The `.cmd` launcher uses `.venv\Scripts\python.exe` when it exists.

### System interpreter

```sh
python3 -m pip install --user "pyglet>=2.1,<3" Pillow
python3 app.py
```

The atlas works without Pyglet. Only the 3D view needs it.

### Debian / Ubuntu package

```sh
cd Orbitarium
sh packaging/build-deb.sh
sudo apt install ./dist/orbitarium_0.2.0_all.deb
```

The package installs the app in `/usr/share/orbitarium`, the `orbitarium`
launcher in `/usr/bin`, the menu entry and the icon. The desktop shortcut uses
the same launcher, so it always starts the installed copy.

The packaged launcher prefers a private environment at
`/usr/share/orbitarium/.venv`. To install the 3D dependencies there:

```sh
sudo python3 -m venv /usr/share/orbitarium/.venv
sudo /usr/share/orbitarium/.venv/bin/pip install -r /usr/share/orbitarium/requirements.txt
```

To refresh an installed copy after changing the source, rebuild the package and
install it again. The local QA build was refreshed this way.

## Controls

### Atlas

| Input | Action |
| --- | --- |
| `H` | Hide or show the whole HUD |
| `Ctrl+,` | Open the tabbed Settings dialog |
| `Ctrl+K` | Quick Jump fuzzy palette for objects and tours |
| Drag / wheel / arrow keys | Orbit, zoom and nudge the live canvas |
| Object index / search | Select and filter catalog entries |
| `Observation image` | Open the credited observation image |
| `Sources for this object` | Open source papers and data links |
| `Ask local AI guide` | Optional explanation from a local model server |
| `Exhibit tour` | Follow a curated tour with captions |

### Timeline

| Control | Action |
| --- | --- |
| Scrubber | Jump to a date from 1800 to 2050 |
| Play / Reverse | Start or reverse the clock |
| Speed presets | Real time through 100 years/s |
| Orrery / True scale | Switch the distance representation |
| N-body | Open the sandbox controls |
| Free-fly | Ask the 3D view for 6-DOF flight |
| Hill / L-points | Show the two-body overlay in the sandbox |
| Sound | Enable procedural ambience and UI tones; starts muted |

### Settings

The **Settings** button and `Ctrl+,` open a modal, tabbed editor. **Apply**
changes the running atlas and 3D view; **OK** also closes the dialog;
**Restore defaults** resets every tab after confirmation. Preferences are saved
when you apply them and when the atlas closes.

| Tab | Options |
| --- | --- |
| **General** | Start with the HUD, remember the last group and object, atlas object labels, atlas starfield, default group |
| **Time** | Startup time rate and start-paused state |
| **3D View** | Bloom, exposure, bloom strength, clouds, atmospheres, rings, Milky Way, background starfield |
| **Camera** | Field of view, orbit damping, mouse sensitivity, inverted vertical look, free-fly base speed |
| **Audio** | Start muted, master volume, ambience, interface tones, test tone |
| **AI** | Enable the guide, default provider, LM Studio port, default model, optional token, connection test |
| **About** | Settings-file location and keyboard reference |

The renderer options travel inside the scene document, so an already-open 3D
window changes without a restart. The settings file is validated on load;
unknown, missing or out-of-range values fall back to safe defaults. A corrupt
file is ignored rather than stopping the atlas.

| Platform | Default settings file |
| --- | --- |
| Linux | `$XDG_CONFIG_HOME/orbitarium/settings.json`, normally `~/.config/orbitarium/settings.json` |
| Windows | `%APPDATA%\orbitarium\settings.json` |

Set `ORBITARIUM_SETTINGS` to use a different file. Nothing is written into the
source tree.

### 3D view

| Input | Action |
| --- | --- |
| Drag / wheel | Orbit / zoom |
| `F` | Enter or leave free flight |
| `W A S D` | Move in free flight |
| `Q E` | Roll in free flight |
| Drag while free-flying | Look around |
| Wheel in free flight | Change the speed multiplier |
| `H` | Hide or show the HUD |
| `R` | Reset the camera |
| `C` | Toggle the Earth-size comparison |
| `Esc` | Close the 3D window |

## What is modelled

### Atlas and catalog

`assets/catalog.json` contains the object records, physical data, facts and
source links. `assets/images.json`, `assets/textures.json` and
`assets/studies.json` hold the observation gallery, globe textures and
long-form studies. Existing entries are preserved; the overhaul added a
`physical` block for twelve Solar System bodies.

The atlas shows:

- object summaries, facts and credits;
- a live J2000 canvas with orbit curves and Earth–Moon geometry;
- true RA/Dec sky charts for deep-sky groups;
- a laboratory view for the Schwarzschild ray equation;
- telemetry: radius, gravity, mass, rotation, axial tilt, orbital speed,
  distance to the Sun and Earth, sky position and study notes.

### J2000 ephemeris

Heliocentric positions use NASA/JPL's approximate planetary elements. Pluto and
Ceres use J2000 osculating elements with a linear mean-longitude rate. The Moon
uses a simple circular, inclined geocentric orbit.

The Julian Date clock covers 1800–2050. Presets are real time, 1 hour/s,
1 day/s, 30 days/s, 1 year/s, 10 years/s and 100 years/s. The clock can pause
and reverse. These positions are for teaching and orientation, not precision
pointing or mission planning.

### Scale modes

- **Orrery scale** log-compresses distances and exaggerates body radii so the
  inner planets remain visible.
- **True scale** uses AU distances and real body radii. Planets become tiny
  beside their orbits.

The 3D renderer blends between the two representations. The atlas canvas
redraws immediately.

### N-body sandbox

The Sun and ten catalog planets start from the selected date's ephemeris.
Spawn a rogue star, a 10 M☉ black hole, a planet or an asteroid with a mass and
a 3D velocity vector. Velocity Verlet is the default integrator; RK4 is
available in `sim/nbody.py`. Trails fade with age. Hill spheres and L1–L5 are
two-body, coplanar estimates. **Reset to ephemeris** restores the date's
initial conditions.

### Deep sky

Galaxies, nebulae and exoplanets keep their true RA/Dec directions. Distance is
log-compressed so the Solar System, the stellar neighbourhood and
extragalactic space share one continuous camera. Ordering by true distance is
preserved. Markers are targets, not resolved surfaces. Observations and their
credits remain in the atlas gallery.

### Black hole

The 3D mode ray-marches null geodesics around a non-rotating, uncharged
Schwarzschild hole and draws an accretion disk. The desktop lab integrates the
equatorial ray equation

```text
u'' + u = 3u² / 2
```

and reports the analytic critical impact parameter `3√3/2 rₛ`. This is not an
EHT image reconstruction or a magnetohydrodynamic accretion simulation.

### Rendering

- logarithmic fragment depth for very different scales;
- equirectangular diffuse maps with sRGB decode, normal/bump, ocean glint and
  night-side city lights;
- separate rotating cloud sphere for Earth and Venus;
- Fresnel atmospheres and technical ring shadows;
- procedural gas-giant, icy and rocky surfaces when a map is missing;
- procedural solar plasma and corona;
- HDR RGBA16F bloom with a direct-rendering fallback;
- magnitude and colour starfield with a Milky Way band;
- procedural galaxy, nebula and exoplanet markers at true sky positions;
- texture mipmaps and graceful fallbacks for missing maps.

The renderer was verified on OpenGL 4.6 with an AMD Mesa driver. The required
shader profile is GLSL 330 core. Hardware support depends on the installed
OpenGL 3.3 driver.

## Architecture

```text
app.py                  thin Tk entrypoint
core/
  catalog.py            catalog, physical data, textures, search
  settings.py           validated persistent preferences
  state.py              shared application state and time presets
  scene.py              JSON scene document for the renderer
sim/
  ephemeris.py          J2000 elements, Julian dates, sky helpers
  relativity.py         Schwarzschild ray and clock functions
  nbody.py              Velocity Verlet / RK4, Hill spheres, L1–L5
engine/
  renderer.py           Pyglet window, scene passes, HUD
  shaders.py            GLSL 330 vertex and fragment sources
  postprocess.py        HDR framebuffer and bloom
  camera.py             damped orbit camera and free flight
  mathutil.py           small pure-Python matrix/vector helpers
  audio.py              procedural ambience and UI tones
ui/
  atlas.py              main Tk atlas
  hud.py                dark theme helpers
  palette.py            Ctrl+K fuzzy palette
  settings.py           tabbed settings dialog
  telemetry.py          live telemetry and Earth-size comparison
  timeline.py           clock, scale and simulation controls
assets/                 catalog, images, textures, studies
tours.py                tour data, local model transport, director
gpu.py                  compatibility launcher for the 3D view
physics.py              compatibility facade for the original physics module
```

Data flow: the atlas owns `AppState`. It builds a scene document with
`core.scene.build_scene()` and writes it atomically to a temporary folder. The
3D process reads the document about eight times per second and interpolates the
camera. The two windows stay independent; closing the 3D view does not close
the atlas.

## Testing

Run from the `Orbitarium` directory:

```sh
./.venv/bin/python -m unittest -v
ORBIT_GL_TEST=1 ./.venv/bin/python -m unittest test_shaders -v
```

There are 78 tests. The default run skips the real-GL shader compile and needs a
display for `test_atlas.test_native_window`. The GL run compiles the actual
shaders on the current driver. The settings tests use a temporary file and
never touch your real preferences.

The renderer has a timed smoke mode:

```sh
./.venv/bin/python -m engine.renderer scene.json --smoke --delay 1.5 \
  --screenshot shot.png
```

The suite covers catalog data, state, ephemeris, camera damping, N-body
integration, scene documents, tours, audio fallbacks, shader source rules and
the Tk window. There is no network dependency in the tests.

## Packaging

```sh
sh packaging/build-deb.sh
```

The script stages the application, assets, launcher, menu entry and icon into
`dist/orbitarium_0.2.0_all.deb`. It does not include `.venv`, the test files or
the `dist/` directory. The package depends on Python 3.10+, Tk, the Pillow
ImageTk bridge and `libgl1`.

## Optional local AI guide

The guide is optional. No model runs inside Orbitarium and no catalog text
leaves the machine unless the user asks for a guide.

- **LM Studio:** OpenAI-compatible server on `127.0.0.1:1234`; change the
  port, default model and optional token in **Settings > AI**
- **Ollama:** API on `127.0.0.1:11434`
- **Optional token:** bearer token for a protected local server; it is stored
  as plain text in the local settings file (mode `600` on Linux)
- **Model discovery:** the guide lists the models installed in the running
  server; select one from the dropdown
- **Privacy:** requests use a literal loopback connection and do not follow
  redirects or proxy environment variables
- **Model updates:** update the model in LM Studio or Ollama, start its server,
  then use **Discover models** again to refresh the dropdown

The **AI** settings tab can test the LM Studio port and token before you apply
them. The guide still lists models from the running server. The guide uses the
selected exhibit's notes as context. Model output can be wrong; the Sources
links are the authority.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| `Open 3D view` reports missing Pyglet | Install `pyglet>=2.1,<3` in the environment the launcher uses |
| 3D window closes at once | Run `python -m engine.renderer scene.json` in a terminal and read the error; check the OpenGL 3.3 driver |
| Blank or dark 3D image | Check that the HDR framebuffer fallback logged a message and that the camera is not inside a body |
| No audio | The app starts muted; enable Sound in the timeline. A missing audio device falls back to silence |
| Image viewer unavailable | Install Pillow; source links still work |
| Atlas runs but no 3D | The atlas is designed to work without Pyglet; install it only for the viewport |
| Wayland desktop | Tk and Pyglet use XWayland on many systems; a working X11 display is required |
| Stale installed app | Rebuild and reinstall the Debian package, or run from the checkout with `./Launch-Orbitarium.sh` |

## Data, credits and limits

The catalog keeps its original entries and source links. Observation images,
globe textures and studies keep their credits, source URLs, rights notes and
modification notes in `assets/images.json`, `assets/textures.json` and
`assets/studies.json`. Credits include NASA, JPL, NASA SVS, USGS, ESA, Hubble,
Webb, ESO and the EHT Collaboration as recorded per item.

The application code is proprietary. Bundled media remains subject to the
terms recorded with each item. The 3D galaxy, nebula and exoplanet views are
procedural displays, not photographs.

Known limits:

- The JPL elements are approximate and the Moon model is simplified.
- Pluto and Ceres are approximate.
- Deep-sky distances are log-compressed for the shared camera.
- N-body Hill and Lagrange values are two-body estimates.
- The black hole is Schwarzschild only; no spin, charge or MHD disk.
- The renderer does not use a physical atmosphere model, scattering tables or
  terrain elevation.
- Screenshots show the 0.2.0 build; later data or driver changes can alter the
  exact colours.

## Screenshots

All screenshots in `docs/screenshots/` were captured from the 0.2.0 build on
Ubuntu with an AMD Mesa driver. Atlas captures are 1280 × 840; 3D captures are
1180 × 800. The HUD is visible in the captures. See
[`docs/screenshots/README.md`](docs/screenshots/README.md) for provenance.

## License

The application code is proprietary. Observation images, textures and studies
are credited and used under the terms recorded in their manifests. If you
reuse an image or texture, follow its source and rights link.
