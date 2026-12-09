"""Tabbed settings dialog for the atlas, renderer, camera and audio."""
from __future__ import annotations

import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

import tours
from core.catalog import GROUPS
from core.settings import AI_PROVIDERS, Settings, default_path
from core.state import RATE_BY_LABEL
from ui import hud


class SettingsDialog:
    """Modal editor for :class:`core.settings.Settings`.

    ``on_apply`` receives a validated copy.  The caller owns persistence, so
    the dialog is equally usable from tests with a path that must not be
    written.
    """

    def __init__(self, parent, settings, on_apply=None, config_path=None,
                 on_test=None, on_close=None):
        self.parent = parent
        self.settings = (settings or Settings()).copy()
        self.on_apply = on_apply or (lambda _settings: None)
        self.on_test = on_test
        self.on_close_callback = on_close
        self.path = Path(config_path) if config_path is not None else default_path()
        self.vars = {}
        self.value_labels = {}
        self._test_queue = queue.Queue()
        self._closed = False

        self.window = tk.Toplevel(parent)
        self.window.title("Settings · Orbitarium")
        self.window.configure(bg=hud.BG)
        self.window.geometry("780x650")
        self.window.minsize(680, 560)
        self.window.transient(parent)
        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.window.bind("<Escape>", lambda _event: self.close())
        self.window.bind("<Control-Return>", lambda _event: self.ok())

        head = tk.Frame(self.window, bg=hud.BG, padx=18, pady=12)
        head.pack(fill="x")
        hud.label(head, "Settings", 18, hud.INK, hud.BG, True).pack(anchor="w")
        hud.label(head, "Atlas, time, renderer, camera and sound — saved on this computer",
                  9, hud.MUTED, hud.BG).pack(anchor="w", pady=(2, 0))

        self.notebook = ttk.Notebook(self.window)
        self.notebook.pack(fill="both", expand=True, padx=14, pady=(0, 8))
        self._build_general()
        self._build_time()
        self._build_render()
        self._build_camera()
        self._build_audio()
        self._build_ai()
        self._build_about()

        footer = ttk.Frame(self.window, padding=(14, 8))
        footer.pack(fill="x")
        ttk.Separator(footer).pack(fill="x", pady=(0, 8))
        self.status = hud.label(footer, "", 9, hud.MUTED, hud.PANEL)
        self.status.pack(side="left", fill="x", expand=True)
        ttk.Button(footer, text="OK", command=self.ok,
                   style="Accent.TButton").pack(side="right", padx=(6, 0))
        ttk.Button(footer, text="Cancel", command=self.close).pack(side="right", padx=3)
        ttk.Button(footer, text="Apply", command=self.apply).pack(side="right", padx=3)
        ttk.Button(footer, text="Restore defaults", command=self.restore,
                   style="Ghost.TButton").pack(side="right", padx=3)

        self._load_values()
        self.window.grab_set()

    # -- construction -----------------------------------------------------
    def _tab(self, title):
        frame = ttk.Frame(self.notebook, padding=16)
        self.notebook.add(frame, text=title)
        return frame

    def _check(self, parent, key, text, hint=None):
        var = tk.BooleanVar(value=bool(getattr(self.settings, key)))
        self.vars[key] = var
        ttk.Checkbutton(parent, text=text, variable=var).pack(anchor="w", pady=(7, 0))
        if hint:
            hud.label(parent, hint, 9, hud.MUTED, hud.PANEL, wraplength=610).pack(
                anchor="w", padx=(24, 0), pady=(1, 2))
        return var

    def _combo(self, parent, key, text, values, hint=None):
        outer = ttk.Frame(parent)
        outer.pack(fill="x", pady=(7, 1))
        hud.label(outer, text, 10, hud.INK, hud.PANEL).pack(anchor="w")
        var = tk.StringVar(value=str(getattr(self.settings, key)))
        self.vars[key] = var
        combo = ttk.Combobox(outer, textvariable=var, values=list(values), state="readonly",
                             width=30)
        combo.pack(anchor="w", pady=(3, 0))
        if hint:
            hud.label(outer, hint, 9, hud.MUTED, hud.PANEL, wraplength=610).pack(
                anchor="w", pady=(2, 0))
        return combo

    def _entry(self, parent, key, text, hint=None, show=None, width=30):
        outer = ttk.Frame(parent)
        outer.pack(fill="x", pady=(7, 1))
        hud.label(outer, text, 10, hud.INK, hud.PANEL).pack(anchor="w")
        var = tk.StringVar(value=str(getattr(self.settings, key)))
        self.vars[key] = var
        field = ttk.Entry(outer, textvariable=var, width=width, show=show or "")
        field.pack(anchor="w", pady=(3, 0))
        if hint:
            hud.label(outer, hint, 9, hud.MUTED, hud.PANEL, wraplength=610).pack(
                anchor="w", pady=(2, 0))
        return field

    def _scale(self, parent, key, text, low, high, formatter, hint=None):
        outer = ttk.Frame(parent)
        outer.pack(fill="x", pady=(8, 0))
        line = ttk.Frame(outer)
        line.pack(fill="x")
        hud.label(line, text, 10, hud.INK, hud.PANEL).pack(side="left")
        value_label = hud.label(line, "", 9, hud.ACCENT, hud.PANEL)
        value_label.pack(side="right")
        var = tk.DoubleVar(value=float(getattr(self.settings, key)))
        self.vars[key] = var
        self.value_labels[key] = (value_label, formatter)
        ttk.Scale(outer, from_=low, to=high, variable=var,
                  command=lambda _value, k=key: self._show_value(k)).pack(fill="x", pady=(3, 0))
        if hint:
            hud.label(outer, hint, 9, hud.MUTED, hud.PANEL, wraplength=610).pack(
                anchor="w", pady=(1, 0))
        self._show_value(key)

    def _show_value(self, key):
        label, formatter = self.value_labels[key]
        try:
            label.configure(text=formatter(float(self.vars[key].get())))
        except (tk.TclError, ValueError):
            pass

    def _build_general(self):
        tab = self._tab("General")
        self._check(tab, "start_with_hud", "Show the atlas HUD on start",
                    "Hide it to open a cleaner canvas; press H to bring it back.")
        self._check(tab, "remember_view", "Remember the last group and object",
                    "Restores your place next time Orbitarium starts.")
        self._check(tab, "show_labels", "Draw object names on the atlas",
                    "Turns off the small labels around markers.")
        self._check(tab, "show_atlas_stars", "Draw background stars on the atlas")
        self._combo(tab, "start_group", "Default group on launch", GROUPS,
                    "Used when Remember view is off or there is no previous place.")

    def _build_time(self):
        tab = self._tab("Time")
        self._combo(tab, "default_rate", "Default time rate", RATE_BY_LABEL,
                    "The timeline changes this while you explore; this is the startup rate.")
        self._check(tab, "start_paused", "Start paused",
                    "The date stays fixed until you press Play.")

    def _build_render(self):
        tab = self._tab("3D View")
        self._check(tab, "bloom", "Bloom and HDR exposure",
                    "Soft glow around bright planets and the Sun.")
        self._scale(tab, "exposure", "Exposure", 0.5, 2.0,
                    lambda value: f"{value:.2f}", "Brighter or darker 3D image.")
        self._scale(tab, "bloom_strength", "Bloom strength", 0.0, 2.0,
                    lambda value: f"{value:.2f}")
        self._check(tab, "clouds", "Cloud layers", "Earth and Venus cloud shells.")
        self._check(tab, "atmospheres", "Atmospheric rims",
                    "Thin glowing limb around planets with an atmosphere.")
        self._check(tab, "rings", "Planetary rings", "Ring systems and their shadows.")
        self._check(tab, "milky_way", "Milky Way sky", "The procedural galactic band.")
        self._check(tab, "starfield", "Background starfield",
                    "Replace the field with a plain background if desired.")
        hud.label(tab, "Changes reach a 3D view that is already open.",
                  9, hud.MUTED, hud.PANEL).pack(anchor="w", pady=(12, 0))

    def _build_camera(self):
        tab = self._tab("Camera")
        self._scale(tab, "fov_deg", "Field of view", 35.0, 90.0,
                    lambda value: f"{value:.0f}°", "Wide views show more sky; narrow views magnify.")
        self._scale(tab, "damping", "Orbit damping", 0.4, 3.0,
                    lambda value: f"{value:.1f}×", "Higher values settle the camera faster.")
        self._scale(tab, "mouse_sensitivity", "Mouse sensitivity", 0.2, 3.0,
                    lambda value: f"{value:.2f}×")
        self._scale(tab, "freefly_speed", "Free-fly base speed", 0.1, 20.0,
                    lambda value: f"{value:.2f}×",
                    "Wheel still changes speed during free flight.")
        self._check(tab, "invert_y", "Invert vertical look / orbit",
                    "Use this if dragging feels upside down on your pointing device.")

    def _build_audio(self):
        tab = self._tab("Audio")
        self._check(tab, "start_muted", "Start muted",
                    "The HUD speaker button and M toggle mute at any time.")
        self._scale(tab, "volume", "Master volume", 0.0, 1.0,
                    lambda value: f"{value:.0%}")
        self._check(tab, "ambience", "Ambient drone")
        self._check(tab, "ui_tones", "Interface tones",
                    "Short tones for selection and confirmation.")
        test = ttk.Button(tab, text="Test tone", command=self._test_audio)
        test.pack(anchor="w", pady=(16, 0))
        hud.label(tab, "Audio is synthesised locally; no download is needed. If pyglet "
                       "or an audio device is unavailable the atlas stays silent.",
                  9, hud.MUTED, hud.PANEL, wraplength=610).pack(anchor="w", pady=(8, 0))

    def _build_ai(self):
        tab = self._tab("AI")
        self._check(tab, "ai_enabled", "Enable the local AI guide",
                    "The Ask local AI guide button uses a model server on this computer. "
                    "No model runs inside Orbitarium.")
        self._combo(tab, "ai_provider", "Default provider", AI_PROVIDERS)
        self._entry(tab, "lmstudio_port", "LM Studio port",
                    "Loopback only: 127.0.0.1. The default LM Studio server uses port 1234.", width=10)
        self._entry(tab, "lmstudio_model", "Default LM Studio model",
                    "Leave blank to choose after Discover models. The guide still lists all local models.",
                    width=40)
        self._entry(tab, "lmstudio_token", "LM Studio API token (optional)",
                    "Stored as plain text in your local settings file. Leave blank when the server has no token.",
                    show="*", width=40)
        ttk.Button(tab, text="Test LM Studio connection",
                   command=self._test_lmstudio).pack(anchor="w", pady=(12, 0))
        hud.label(tab, "The test uses the port and token above. It does not save them.",
                  9, hud.MUTED, hud.PANEL).pack(anchor="w", pady=(3, 0))

    def _test_lmstudio(self):
        try:
            port = int(self.vars["lmstudio_port"].get())
        except (KeyError, ValueError):
            self.status.configure(text="Enter a port from 1 to 65535.", foreground="#ff9b9b")
            return
        if not 1 <= port <= 65535:
            self.status.configure(text="Enter a port from 1 to 65535.", foreground="#ff9b9b")
            return
        token = self.vars["lmstudio_token"].get() if "lmstudio_token" in self.vars else ""
        self.status.configure(text=f"Testing LM Studio on 127.0.0.1:{port}…", foreground=hud.MUTED)

        def work():
            try:
                result = tours.list_models("LM Studio", token=token, port=port)
            except tours.TourError as exc:
                return None, str(exc)
            except Exception:
                return None, "The connection test did not complete."
            return result, None

        def finish(result, error):
            if self._closed:
                return
            if error:
                self.status.configure(text=error, foreground="#ff9b9b")
                return
            if not self.vars["lmstudio_model"].get() and result:
                self.vars["lmstudio_model"].set(result[0])
            self.status.configure(text=f"LM Studio ready · {len(result)} local model(s) found.",
                                  foreground=hud.ACCENT)

        def poll():
            if self._closed:
                return
            try:
                result, error = self._test_queue.get_nowait()
            except queue.Empty:
                self.window.after(100, poll)
                return
            finish(result, error)

        def run():
            self._test_queue.put(work())

        threading.Thread(target=run, daemon=True).start()
        self.window.after(100, poll)

    def _build_about(self):
        tab = self._tab("About")
        hud.label(tab, "Orbitarium settings", 13, hud.INK, hud.PANEL, True).pack(anchor="w")
        hud.label(tab, "Preferences are stored as JSON on this computer only.",
                  9, hud.MUTED, hud.PANEL).pack(anchor="w", pady=(3, 12))
        hud.label(tab, "Settings file", 9, hud.ACCENT, hud.PANEL, True).pack(anchor="w")
        hud.label(tab, str(self.path), 9, hud.INK, hud.PANEL, wraplength=610).pack(
            anchor="w", pady=(2, 12))
        hud.label(tab, "A corrupt or unreadable file is ignored and safe defaults are used.",
                  9, hud.MUTED, hud.PANEL, wraplength=610).pack(anchor="w")
        hud.label(tab, "Keyboard", 9, hud.ACCENT, hud.PANEL, True).pack(anchor="w", pady=(16, 2))
        hud.label(tab, "Ctrl+,  opens Settings     H  toggles the atlas HUD     "
                       "F  toggles free flight", 9, hud.INK, hud.PANEL).pack(anchor="w")
        hud.label(tab, "The AI tab stores LM Studio defaults; the guide never contacts a remote host.",
                  9, hud.MUTED, hud.PANEL, wraplength=610).pack(anchor="w", pady=(12, 0))

    def _test_audio(self):
        if self.on_test is not None:
            self.on_test()

    # -- values -----------------------------------------------------------
    def _load_values(self):
        for key, var in self.vars.items():
            try:
                var.set(getattr(self.settings, key))
            except (tk.TclError, ValueError):
                pass
        for key in self.value_labels:
            self._show_value(key)

    def collect(self):
        data = self.settings.to_dict()
        for key, var in self.vars.items():
            data[key] = var.get()
        return Settings.from_dict(data).validate()

    def apply(self):
        candidate = self.collect()
        try:
            self.on_apply(candidate)
        except Exception as exc:  # a bad callback must not close the dialog
            self.status.configure(text=f"Could not apply: {exc}", foreground="#ff9b9b")
            return None
        self.settings = candidate
        self._load_values()
        self.status.configure(text="Applied", foreground=hud.ACCENT)
        return candidate

    def ok(self):
        if self.apply() is not None:
            self.close()

    def restore(self):
        if not messagebox.askyesno("Restore defaults",
                                   "Reset all settings to their defaults?",
                                   parent=self.window):
            return
        self.settings = Settings().validate()
        self._load_values()
        self.apply()
        self.status.configure(text="Defaults restored", foreground=hud.ACCENT)

    def focus(self):
        self.window.lift()
        self.window.focus_force()

    def close(self):
        if self._closed:
            return
        self._closed = True
        try:
            self.window.grab_release()
        except tk.TclError:
            pass
        self.window.destroy()
        if self.on_close_callback is not None:
            self.on_close_callback()
