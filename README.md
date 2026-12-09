# Orbitarium · Universe Atlas & Physics Lab

A standalone desktop application with a separate, synchronized OpenGL 3.3 viewport. The atlas window holds the catalog, date and physics controls, images, tours, and papers. **Open GPU view** opens the real-time renderer; if OpenGL is unavailable the main atlas still provides a responsive 3D diagram.

## Launch

### Debian / Ubuntu
Download the supplied `orbitarium_0.1.0_all.deb`, then install the actual downloaded file. Example for a download in Downloads:

    pkg="$HOME/Downloads/orbitarium_0.1.0_all.deb"
    dpkg-deb --info "$pkg" && sudo apt install "$pkg"

Open **Orbitarium** in the app menu. Run `orbitarium-shortcut` as your normal user to create the optional desktop shortcut. On some desktops you may need to right-click and choose **Allow Launching**.

### Launch from source
Extract the ZIP. Use Python 3.10+ with Tk, Pillow for JPEG viewing, and your system's OpenGL 3.3+ support. Pyglet is included in the ZIP under its BSD license. Install Pillow with `python -m pip install Pillow`. From the extracted folder:

- Linux/macOS: `python3 app.py`
- Windows: `py -3 app.py` or double-click `Launch-Orbitarium.cmd`

On Linux, install your distribution’s Tk package if `python3 -m tkinter` cannot open a test window. The Debian build was verified on Linux; the portable source hasn't been run on Windows or macOS. Start the OpenGL viewport with **Open GPU view**. Drag to rotate, scroll to zoom, **R** to reset. Change the object, date, or physics setup in the atlas window; the viewport follows the selected scene.

## Explore

- **Solar System:** Eight planet paths from NASA/JPL's [J2000 approximate planetary elements, Table 1](https://ssd.jpl.nasa.gov/planets/approx_pos.html). Play time forward or backward, select 1800–2050 dates, or switch between linear AU and log distance. The orbit labeled Earth uses the Earth–Moon barycenter. Object sizes are exaggerated. Other Solar System objects in the catalog do not have computed paths. The fitted orbit model is for learning, not precision pointing, N-body integration, or a live ephemeris.
- **Exoplanets, galaxies and nebulae:** The catalog shows approximate 3D positions when a distance and direction are available. Exoplanet positions refer to their hosts; nebula positions refer to the source image's target field. Positions are observer-centric and distance-compressed; markers are not surfaces and distant positions are not cosmological reconstructions. A few entries are catalog-only.
- **Black holes:** Vary the ray's impact parameter, mass and a stationary clock probe. In Schwarzschild coordinates the horizon is at one Schwarzschild radius, the photon sphere at 1.5, and the innermost stable circular orbit of massive test particles at three. Incoming light rays solve the equatorial null equation u″ + u = 3u²/2 with RK4, where u = rₛ/r. They start at 50 rₛ with the selected impact parameter. The analytic capture threshold is 3√3/2 rₛ for light arriving from infinity. The visualization ends at capture, exit, or the integration cutoff. This is a nonrotating, uncharged model, not an EHT image reconstruction or a simulation of an accretion flow. The clock ratio compares a clock held stationary outside the horizon with a far-away stationary clock; it does not describe a clock in free fall. See [NASA’s light-bending visualization](https://science.nasa.gov/svs/isolated-black-hole-visualization/) and the papers in **Studies**.
- **Observation images:** Open a credited image, then choose **Full pixels** or **Fit**. The actual 4000 × 2330 EHT publication image of M87* is available in the black-hole lab. False-color and reconstructed measurements are labeled. The asset manifests list credits, originals, rights and modifications. GPU textures are mapped mission data where credited; diagram orientations, displayed sizes and lighting are illustrative. Untextured globes are schematic.
- **Studies and exhibit tour:** The four-stop offline exhibit connects controls to observable evidence. Six linked primary papers include EHT observations, the first LIGO gravitational-wave detection, TRAPPIST-1, Proxima b, and Webb spectroscopy. Each entry identifies the measurement, conclusion and limit. The links need internet; the summaries are bundled.
- **Optional local AI:** Start a loaded chat model in [LM Studio](https://lmstudio.ai/docs/developer/core/server) or [Ollama](https://docs.ollama.com/api/chat). Select an exhibit, click **Ask local AI guide**, choose a provider and discover models or enter the exact model name. The app connects only to loopback on the providers' default ports (LM Studio 1234, Ollama 11434). Optional bearer tokens are held only in memory. The guide receives the current exhibit and its source references; it can still make mistakes. The offline exhibit does not need a model.

## Verification

Run `python3 -m unittest -v` from the project directory. Native Tk tests require a display. The OpenGL path was verified with Mesa's software renderer in the Linux test environment; hardware acceleration depends on your installed graphics driver. Provider tests use local protocol fixtures rather than live model inference. Run `sh packaging/build-deb.sh` to rebuild the Debian package from this source.
