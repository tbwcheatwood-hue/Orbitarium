"""Orbitarium desktop atlas: catalog, live canvas, timeline and 3D hand-off."""
from __future__ import annotations

import json
import math as M
import queue
import random
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
import webbrowser
from datetime import datetime, timezone
from pathlib import Path
from tkinter import font as tkfont
from tkinter import ttk

import tours
from core.catalog import ASSETS, GROUPS, Catalog, shade
from core.scene import build_scene
from core.settings import Settings, default_path
from core.state import AppState
from engine.audio import Ambience
import physics as p
from sim.nbody import System
from ui import hud
from ui.palette import CommandPalette
from ui.settings import SettingsDialog
from ui.telemetry import compare_radius, notes_for, rows_for
from ui.timeline import TimelineBar

ROOT = Path(__file__).resolve().parent.parent
KMS_TO_AU_YEAR = 0.210949


def renderer_python():
    """Return an interpreter that can import pyglet, or None."""
    try:
        import pyglet  # noqa: F401
        return sys.executable
    except ImportError:
        pass
    candidates = (ROOT / ".venv" / "bin" / "python",
                  ROOT / ".venv" / "Scripts" / "python.exe")
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return None


class Orbitarium:
    def __init__(self, root, settings=None, settings_path=None, persist=True):
        self.root = root
        self.settings_path = Path(settings_path) if settings_path is not None else default_path()
        self.persist = bool(persist)
        self.settings = (settings.copy() if settings is not None
                         else Settings.load(self.settings_path))
        self.catalog = Catalog()
        self.gallery = self.catalog.images
        self.textures = self.catalog.textures
        self.rows = self.catalog.rows
        self.byid = self.catalog.byid
        self.studies = self.catalog.studies

        self.state = AppState()
        self.state.rate_label = self.settings.default_rate
        self.state.paused = bool(self.settings.start_paused)
        self.state.hud = bool(self.settings.start_with_hud)
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        self.state.days = max(p.FIRST, min(p.LAST, (now - p.J2000).total_seconds() / 86400))
        self.state.selected = "earth"
        self.group = "Solar System"
        self.selected = "earth"
        self.date = self.state.days

        self.cam_yaw, self.cam_tilt, self.cam_zoom = 0.38, 0.85, 1.0
        self.goal_yaw, self.goal_tilt, self.goal_zoom = 0.38, 0.85, 1.0
        self.vel_yaw = self.vel_tilt = self.vel_zoom = 0.0
        self.last = time.monotonic()
        self.drag = None
        self.curves = {}
        self.cache_key = None
        self.trails = {}
        self.system = None
        self.hud_visible = True
        self.settings_dialog = None
        self.closed = False
        self.tick_job = None
        self.telemetry_open = True
        self._last_telemetry = 0.0
        self._trail_time = 0.0

        self.job_queue = queue.Queue()
        self.busy = False
        self.revision = 0
        self.gpu = None
        self.gpudir = None
        self.gputime = 0.0
        self.gpuseen = None

        self.audio = Ambience(enabled=True, volume=self.settings.volume,
                              muted=self.settings.start_muted,
                              ui_tones=self.settings.ui_tones,
                              start_ambience=False)
        self.audio.set_ambience(self.settings.ambience)
        self.state.muted = bool(self.settings.start_muted)

        root.protocol("WM_DELETE_WINDOW", self.close)
        rng = random.Random(42)
        self.stars = [(rng.random(), rng.random(), rng.choice([1, 1, 1, 2]),
                       rng.choice(["#172239", "#253451", "#354564", "#7d8eaf"]))
                      for _ in range(300)]

        root.title("Orbitarium | Universe Atlas & Physics Lab")
        root.configure(bg=hud.BG)
        root.geometry("1280x840")
        root.minsize(1040, 680)
        hud.apply_style(root)

        self.palette = CommandPalette(root, self.catalog, self.palette_choose)
        self.build()
        self.update_ai_state()
        group = self.settings.start_group
        if self.settings.remember_view and self.settings.last_group in GROUPS:
            group = self.settings.last_group
        self.set_group(group if group in GROUPS else "Solar System")
        if (self.settings.remember_view
                and self.settings.last_selected in self.byid
                and self.byid[self.settings.last_selected].get("group") == self.group):
            self.select(self.settings.last_selected)
        self.state.paused = bool(self.settings.start_paused)
        if not self.settings.start_with_hud:
            self.toggle_hud()
        self.refresh_telemetry()
        self.timeline.refresh(p.utc_text(self.state.days), self.state.days)
        self.bind_keys()
        self.tick_job = self.root.after(34, self.tick)

    # ------------------------------------------------------------------
    # construction
    # ------------------------------------------------------------------
    def lab(self, parent, value, size=10, fg=hud.INK, bg=hud.PANEL, bold=False, **kwargs):
        return hud.label(parent, value, size, fg, bg, bold, **kwargs)

    def button(self, parent, text, action, main=False):
        return ttk.Button(parent, text=text, command=action,
                          style="Accent.TButton" if main else "TButton")

    def build(self):
        self.header = tk.Frame(self.root, bg=hud.BG, padx=18, pady=10)
        self.header.pack(fill="x")
        row = tk.Frame(self.header, bg=hud.BG)
        row.pack(fill="x")
        self.lab(row, "ORBITARIUM", 20, hud.INK, hud.BG, True).pack(side="left")
        self.lab(row, "  UNIVERSE ATLAS / PHYSICS LAB", 9, hud.ACCENT, hud.BG, True).pack(side="left")
        self.button(row, "Open 3D view", self.open_gpu, True).pack(side="right", padx=4)
        self.button(row, "Settings  Ctrl+,", self.open_settings).pack(side="right", padx=4)
        self.button(row, "Exhibit tour", self.exhibit).pack(side="right", padx=4)
        self.button(row, "Studies", self.open_studies).pack(side="right", padx=4)
        self.button(row, "Quick jump  Ctrl+K", self.palette.show).pack(side="right", padx=4)

        self.nav = ttk.Frame(self.root, padding=(12, 5))
        self.nav.pack(fill="x", padx=12, pady=(0, 6))
        self.nav_buttons = {}
        for group in GROUPS:
            btn = ttk.Button(self.nav, text=group, command=lambda g=group: self.set_group(g))
            btn.pack(side="left", padx=3)
            self.nav_buttons[group] = btn
        self.scene_flag = self.lab(self.nav, "", 9, hud.ACCENT, hud.PANEL, True)
        self.scene_flag.pack(side="right", padx=6)

        self.body = tk.Frame(self.root, bg=hud.BG)
        self.body.pack(fill="both", expand=True, padx=12, pady=(0, 8))
        self.body.rowconfigure(0, weight=1)
        self.body.columnconfigure(1, weight=1)

        self.left = ttk.Frame(self.body, padding=8)
        self.left.grid(row=0, column=0, sticky="nsew", padx=(0, 7))
        self.lab(self.left, "OBJECT INDEX", 9, hud.ACCENT, hud.PANEL, True).pack(anchor="w", pady=(0, 6))
        self.search = tk.StringVar()
        self.search.trace_add("write", lambda *_: self.rebuild())
        ttk.Entry(self.left, textvariable=self.search, width=22).pack(fill="x", pady=(0, 6))
        self.listing = tk.Listbox(self.left, width=22, bg=hud.PANEL, fg=hud.INK,
                                  selectbackground="#27405f", selectforeground="white",
                                  highlightthickness=0, relief="flat", activestyle="none",
                                  exportselection=False)
        self.listing.pack(fill="both", expand=True)
        self.listing.bind("<<ListboxSelect>>", self.on_list)
        self.lab(self.left, "Type to filter", 8, hud.MUTED).pack(anchor="w", pady=(6, 0))

        self.mid = ttk.Frame(self.body)
        self.mid.grid(row=0, column=1, sticky="nsew")
        self.info = self.lab(self.mid, "", 10, hud.ACCENT, hud.PANEL, True, anchor="w", wraplength=700)
        self.info.pack(fill="x", padx=9, pady=6)
        self.scene = tk.Canvas(self.mid, background=hud.CANVAS, highlightthickness=0, takefocus=True)
        self.scene.pack(fill="both", expand=True)
        self.scene.bind("<Configure>", lambda _e: self.redraw())
        self.scene.bind("<ButtonPress-1>", self.down)
        self.scene.bind("<B1-Motion>", self.move)
        self.scene.bind("<ButtonRelease-1>", self.up)
        self.scene.bind("<MouseWheel>", lambda e: self.magnify(1.14 if e.delta > 0 else 1 / 1.14))
        self.scene.bind("<Button-4>", lambda _e: self.magnify(1.14))
        self.scene.bind("<Button-5>", lambda _e: self.magnify(1 / 1.14))
        self.scene.bind("<Left>", lambda _e: self.turn(-0.12))
        self.scene.bind("<Right>", lambda _e: self.turn(0.12))
        self.scene.bind("<Up>", lambda _e: self.turn(0, 0.12))
        self.scene.bind("<Down>", lambda _e: self.turn(0, -0.12))

        self.camera_bar = ttk.Frame(self.mid, padding=(8, 5))
        self.camera_bar.pack(fill="x")
        for label, command in (("−", lambda: self.magnify(1 / 1.2)),
                               ("+", lambda: self.magnify(1.2)),
                               ("Reset view", self.reset_camera)):
            self.button(self.camera_bar, label, command).pack(side="left", padx=2)
        self.lab(self.camera_bar, "Drag to orbit  ·  Wheel to zoom  ·  H hides the HUD",
                 9, hud.MUTED).pack(side="right", padx=2)

        self.controls = ttk.Frame(self.mid, padding=(8, 4))
        self.controls.pack(fill="x")
        self.solar_controls()
        self.black_controls()
        self.sandbox_controls()

        self.right = ttk.Frame(self.body, padding=9, width=290)
        self.right.grid(row=0, column=2, sticky="nsew", padx=(7, 0))
        self.lab(self.right, "OBJECT BRIEF", 9, hud.ACCENT, hud.PANEL, True).pack(anchor="w", pady=(0, 5))
        self.title = self.lab(self.right, "", 15, bold=True, anchor="w", wraplength=255)
        self.title.pack(fill="x")
        read = ttk.Frame(self.right)
        read.pack(fill="both", expand=True, pady=(6, 4))
        self.detail = tk.Text(read, width=34, height=9, wrap="word", bg=hud.PANEL, fg=hud.INK,
                              relief="flat", highlightthickness=0, padx=3, pady=2,
                              font=("TkDefaultFont", 10), state="disabled")
        scroll = ttk.Scrollbar(read, command=self.detail.yview)
        self.detail.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.detail.pack(side="left", fill="both", expand=True)
        self.detail.tag_config("fact", foreground=hud.ACCENT, spacing1=4)
        self.photo = self.button(self.right, "Observation image", self.open_photo)
        self.photo.pack(fill="x", pady=2)
        self.src = self.button(self.right, "Sources for this object", self.open_sources)
        self.src.pack(fill="x", pady=2)
        self.ai_button = self.button(self.right, "Ask local AI guide", self.open_ai, True)
        self.ai_button.pack(fill="x", pady=(2, 0))

        self.telemetry_box = ttk.Frame(self.right)
        self.telemetry_box.pack(fill="x", pady=(10, 0))
        head = ttk.Frame(self.telemetry_box)
        head.pack(fill="x")
        self.lab(head, "TELEMETRY", 9, hud.ACCENT, hud.PANEL, True).pack(side="left")
        self.telemetry_toggle = ttk.Button(head, text="Hide", style="Ghost.TButton",
                                           command=self.toggle_telemetry)
        self.telemetry_toggle.pack(side="right")
        self.telemetry_body = ttk.Frame(self.telemetry_box)
        self.telemetry_body.pack(fill="x", pady=(4, 0))
        self.telemetry_vars = []
        for _ in range(9):
            line = ttk.Frame(self.telemetry_body)
            line.pack(fill="x", pady=1)
            name = self.lab(line, "", 9, hud.MUTED)
            name.pack(side="left")
            value = self.lab(line, "", 9, hud.INK)
            value.pack(side="right")
            self.telemetry_vars.append((name, value))
        self.notes_var = tk.StringVar(value="")
        self.notes_label = self.lab(self.telemetry_body, "", 8, hud.MUTED, wraplength=260)
        self.notes_label.pack(fill="x", pady=(6, 2))
        self.notes_label.configure(textvariable=self.notes_var)
        self.compare_var = tk.BooleanVar(value=self.state.compare)
        ttk.Checkbutton(self.telemetry_body, text="Compare size to Earth",
                        variable=self.compare_var, command=self.on_compare).pack(anchor="w", pady=(4, 0))
        self.button(self.telemetry_body, "Open related studies", self.open_studies).pack(fill="x", pady=(6, 0))

        self.timeline = TimelineBar(self.root, self.state, {
            "toggle_play": self.toggle,
            "toggle_reverse": self.toggle_reverse,
            "set_rate": self.set_rate,
            "scrub": self.scrub_to,
            "set_scale": self.set_scale,
            "toggle_sandbox": self.toggle_sandbox,
            "toggle_freefly": self.toggle_free_fly,
            "toggle_overlays": self.toggle_overlays,
            "toggle_sound": self.toggle_sound,
            "open_view": self.open_gpu,
        })
        self.timeline.pack(side="bottom", fill="x", before=self.body)

    def solar_controls(self):
        self.sol = ttk.Frame(self.controls)
        self.sol.pack(fill="x")
        self.play = self.button(self.sol, "Play", self.toggle)
        self.play.pack(side="left", padx=2)
        self.date_text = tk.StringVar(value=p.date_for(self.state.days))
        box = ttk.Entry(self.sol, textvariable=self.date_text, width=15)
        box.pack(side="left", padx=4)
        box.bind("<Return>", lambda _e: self.change_date())
        self.button(self.sol, "Set date", self.change_date).pack(side="left", padx=2)
        self.button(self.sol, "Now", self.go_now).pack(side="left", padx=2)
        self.lab(self.sol, "JPL J2000 elements · dates 1800–2050", 9, hud.MUTED).pack(side="right", padx=4)

    def black_controls(self):
        self.bh = ttk.Frame(self.controls)
        self.impact = tk.DoubleVar(value=self.state.impact)
        self.probe = tk.DoubleVar(value=self.state.probe)
        self.mass = tk.StringVar(value=f"{self.state.black_hole_mass:g}")
        for text, var, low, high in (("Impact b/rₛ", self.impact, 1.6, 6.0),
                                     ("Clock r/rₛ", self.probe, 1.02, 12.0)):
            row = ttk.Frame(self.bh)
            row.pack(fill="x", pady=2)
            self.lab(row, text, 9, hud.ACCENT).pack(side="left")
            ttk.Scale(row, from_=low, to=high, variable=var,
                      command=lambda _v: self.on_black()).pack(fill="x", side="left", expand=True, padx=8)
        row = ttk.Frame(self.bh)
        row.pack(fill="x")
        self.lab(row, "Mass (M☉)", 9, hud.MUTED).pack(side="left")
        field = ttk.Entry(row, textvariable=self.mass, width=12)
        field.pack(side="left", padx=5)
        field.bind("<Return>", lambda _e: self.on_black())
        self.button(row, "Apply", self.on_black).pack(side="left")
        self.ray_info = self.lab(row, "", 9, hud.ACCENT, anchor="w")
        self.ray_info.pack(side="left", fill="x", padx=8)

    def sandbox_controls(self):
        self.sandbox_frame = ttk.Frame(self.controls)
        row = ttk.Frame(self.sandbox_frame)
        row.pack(fill="x", pady=2)
        self.lab(row, "N-BODY SANDBOX", 9, hud.ACCENT, bold=True).pack(side="left", padx=(0, 10))
        self.button(row, "Spawn body…", self.spawn_dialog, True).pack(side="left", padx=3)
        self.button(row, "Reset to ephemeris", self.reset_sandbox).pack(side="left", padx=3)
        self.sandbox_status = self.lab(row, "", 9, hud.MUTED)
        self.sandbox_status.pack(side="left", padx=8)

    # ------------------------------------------------------------------
    # view state
    # ------------------------------------------------------------------
    def item(self):
        return self.byid.get(self.selected, self.catalog.byid.get("black-hole"))

    def rebuild(self):
        query = self.search.get().casefold().strip()
        self.shown = [row for row in self.catalog.rows
                      if row.get("group") == self.group and query in row["name"].casefold()]
        self.listing.delete(0, "end")
        for index, row in enumerate(self.shown):
            self.listing.insert("end", row["name"])
            if row["id"] == self.selected:
                self.listing.selection_set(index)

    def on_list(self, _event):
        selection = self.listing.curselection()
        if selection:
            self.select(self.shown[selection[0]]["id"])

    def set_group(self, group):
        if self.state.sandbox and group != "Solar System":
            self.state.sandbox = False
            self.sandbox_frame.pack_forget()
        if not self.state.paused:
            self.toggle()
        self.group = group
        self.state.group = group
        self.state.touch()
        self.sol.pack_forget()
        self.bh.pack_forget()
        self.sandbox_frame.pack_forget()
        if group == "Solar System":
            self.sol.pack(fill="x")
            if self.state.sandbox:
                self.sandbox_frame.pack(fill="x")
        elif group == "Black holes":
            self.bh.pack(fill="x")
        self.search.set("")
        self.rebuild()
        defaults = {"Solar System": "earth", "Black holes": "black-hole"}
        rows = [row["id"] for row in self.catalog.rows if row.get("group") == group]
        if rows:
            self.select(defaults.get(group, rows[0]))
        self.update_nav()
        self.reset_camera(instant=True)
        self.sync_gpu(force=True)

    def update_nav(self):
        for group, button in self.nav_buttons.items():
            button.configure(style="Accent.TButton" if group == self.group else "TButton")

    def select(self, ident):
        if ident not in self.byid:
            return
        self.selected = ident
        self.state.selected = ident
        self.state.focus_revision += 1
        self.state.touch()
        row = self.item()
        self.title.configure(text=row["name"])
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        self.detail.insert("end", row["summary"] + "\n\n")
        for label, value in row.get("facts", {}).items():
            self.detail.insert("end", label + "\n", "fact")
            self.detail.insert("end", str(value) + "\n")
        self.detail.configure(state="disabled")
        self.photo.state(["!disabled" if ident in self.gallery else "disabled"])
        self.rebuild()
        self.cam_tilt = min(self.cam_tilt, 1.0)
        self.goal_tilt = 0.72 if self.group == "Solar System" else self.goal_tilt
        self.goal_zoom = max(self.goal_zoom, 0.95)
        self.refresh_telemetry()
        self.redraw()
        self.sync_gpu(force=True)
        self.audio.play_ui("select")

    def set_camera(self, yaw, tilt, zoom, instant=False):
        self.goal_yaw, self.goal_tilt, self.goal_zoom = yaw, tilt, zoom
        if instant:
            self.cam_yaw, self.cam_tilt, self.cam_zoom = yaw, tilt, zoom
            self.vel_yaw = self.vel_tilt = self.vel_zoom = 0.0

    def turn(self, yaw, tilt=0):
        self.goal_yaw += yaw
        self.goal_tilt = max(-1.5, min(1.5, self.goal_tilt + tilt))

    def reset_camera(self, instant=False):
        if self.group == "Black holes":
            self.set_camera(0.1, 0.56, 1.0, instant)
        elif self.group == "Solar System":
            self.set_camera(0.38, 0.85, 1.0, instant)
        else:
            self.set_camera(0.4, 0.5, 0.75, instant)
        if instant:
            self.redraw()

    def magnify(self, factor):
        self.goal_zoom = max(0.25, min(24.0, self.goal_zoom * factor))

    def change_date(self):
        try:
            self.state.set_days(p.days_for(self.date_text.get()))
        except ValueError:
            self.info.configure(text="Enter YYYY-MM-DD or YYYY-MM-DD HH:MM between 1800 and 2050.")
            return
        self.date_text.set(p.date_for(self.state.days))
        self.after_time_change()

    def go_now(self):
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        self.state.set_days(max(p.FIRST, min(p.LAST, (now - p.J2000).total_seconds() / 86400)))
        self.date_text.set(p.date_for(self.state.days))
        self.after_time_change()

    def after_time_change(self):
        self.refresh_telemetry()
        self.redraw()
        self.sync_gpu(force=True)

    def toggle(self):
        self.state.paused = not self.state.paused
        self.state.touch()
        self.last = time.monotonic()
        self.timeline.refresh(p.utc_text(self.state.days), self.state.days)
        self.sync_gpu(force=True)

    def toggle_reverse(self):
        self.state.reverse = not self.state.reverse
        self.state.touch()
        self.timeline.refresh(p.utc_text(self.state.days), self.state.days)
        self.sync_gpu(force=True)

    def set_rate(self, label):
        try:
            self.state.set_rate(label)
        except ValueError:
            return
        self.timeline.refresh(p.utc_text(self.state.days), self.state.days)
        self.sync_gpu(force=True)

    def scrub_to(self, days):
        self.state.set_days(days)
        self.date = self.state.days
        self.date_text.set(p.date_for(self.state.days))
        self.after_time_change()

    def set_scale(self, mode):
        self.state.set_scale(mode)
        self.cache_key = None
        self.timeline.refresh(p.utc_text(self.state.days), self.state.days)
        self.redraw()
        self.sync_gpu(force=True)

    def toggle_sandbox(self):
        if not self.state.sandbox and self.group != "Solar System":
            self.set_group("Solar System")
        self.state.sandbox = not self.state.sandbox
        self.state.touch()
        if self.state.sandbox:
            self.system = System.from_ephemeris(self.state.days)
            self.trails = {}
            self.sandbox_frame.pack(fill="x")
            self.sandbox_status.configure(text="Running · spawn a body or add a velocity")
        else:
            self.sandbox_frame.pack_forget()
            self.system = None
            self.trails = {}
        self.timeline.refresh(p.utc_text(self.state.days), self.state.days)
        self.redraw()
        self.sync_gpu(force=True)

    def toggle_free_fly(self):
        self.state.toggle_free_fly()
        self.timeline.refresh(p.utc_text(self.state.days), self.state.days)
        self.sync_gpu(force=True)

    def toggle_overlays(self):
        self.state.toggle_overlays()
        self.timeline.refresh(p.utc_text(self.state.days), self.state.days)
        self.redraw()
        self.sync_gpu(force=True)

    def toggle_sound(self):
        muted = self.audio.toggle_mute() if self.audio.status != "unavailable" else True
        self.state.muted = bool(muted)
        self.timeline.refresh(p.utc_text(self.state.days), self.state.days)

    def on_compare(self):
        self.state.compare = bool(self.compare_var.get())
        self.state.touch()
        self.redraw()
        self.sync_gpu(force=True)

    def on_black(self):
        self.state.impact = float(self.impact.get())
        self.state.probe = float(self.probe.get())
        try:
            self.state.black_hole_mass = float(self.mass.get())
        except ValueError:
            pass
        self.state.touch()
        self.refresh_telemetry()
        self.redraw()
        self.sync_gpu(force=True)

    def toggle_hud(self):
        self.hud_visible = not self.hud_visible
        self.state.hud = self.hud_visible
        if self.hud_visible:
            self.header.pack(fill="x", before=self.body)
            self.nav.pack(fill="x", padx=12, pady=(0, 6), before=self.body)
            self.timeline.pack(side="bottom", fill="x", before=self.body)
            self.left.grid()
            self.right.grid()
            self.controls.pack(fill="x")
            self.camera_bar.pack(fill="x", before=self.controls)
        else:
            for widget in (self.header, self.nav, self.timeline):
                widget.pack_forget()
            self.left.grid_remove()
            self.right.grid_remove()
            self.camera_bar.pack_forget()
            self.controls.pack_forget()
        self.redraw()

    def toggle_telemetry(self):
        self.telemetry_open = not self.telemetry_open
        if self.telemetry_open:
            self.telemetry_body.pack(fill="x", pady=(4, 0))
            self.telemetry_toggle.configure(text="Hide")
        else:
            self.telemetry_body.pack_forget()
            self.telemetry_toggle.configure(text="Show")

    def bind_keys(self):
        self.root.bind("<Control-k>", lambda _e: self.palette.show())
        self.root.bind("<Control-K>", lambda _e: self.palette.show())
        self.root.bind("<Control-comma>", lambda _e: self.open_settings())
        self.root.bind("<h>", self._hud_key)
        self.root.bind("<H>", self._hud_key)
        self.root.bind("<Escape>", lambda _e: self.reset_camera())

    def _hud_key(self, event):
        if event.widget.winfo_class() in ("Entry", "TEntry", "Text", "TCombobox", "Listbox"):
            return None
        self.toggle_hud()
        return "break"

    def palette_choose(self, kind, payload):
        if kind == "tour":
            self.start_tour(payload)
            return
        if kind == "object":
            self.set_group(payload["group"])
            self.select(payload["id"])
            self.audio.play_ui("confirm")

    def refresh_telemetry(self):
        rows = rows_for(self.catalog, self.state,
                        self.system if self.state.sandbox else None)
        for index, (name_label, value_label) in enumerate(self.telemetry_vars):
            if index < len(rows):
                name, value = rows[index]
                name_label.configure(text=name)
                value_label.configure(text=value)
            else:
                name_label.configure(text="")
                value_label.configure(text="")
        self.notes_var.set(notes_for(self.catalog, self.selected))
        self.compare_var.set(self.state.compare)

    # ------------------------------------------------------------------
    # canvas
    # ------------------------------------------------------------------
    def project(self, v):
        x, y, z = v
        cy, sy, ct, st = self.angles
        a = x * cy - y * sy
        b = x * sy + y * cy
        screen_y = b * ct - z * st
        depth = b * st + z * ct
        perspective = 1 / (1 + max(-0.52, min(0.7, depth * 0.022)))
        return (self.w / 2 + a * self.scale * perspective,
                self.h / 2 + screen_y * self.scale * perspective, depth)

    def curve(self, points, color, width=1, dash=None):
        coords = [s for point in points for s in self.project(point)[:2]]
        if len(coords) > 3:
            self.scene.create_line(*coords, fill=color, width=width, dash=dash)

    def redraw(self):
        canvas = self.scene
        if not canvas.winfo_exists():
            return
        self.w = max(1, canvas.winfo_width())
        self.h = max(1, canvas.winfo_height())
        canvas.delete("all")
        self.hits = []
        self._label_boxes = []
        if self.w < 10 or self.h < 10:
            return
        self.angles = (M.cos(self.cam_yaw), M.sin(self.cam_yaw),
                       M.cos(self.cam_tilt), M.sin(self.cam_tilt))
        self.scale = min(self.w, self.h) * 0.084 * self.cam_zoom
        if self.settings.show_atlas_stars:
            for x, y, radius, color in self.stars:
                canvas.create_oval(x * self.w, y * self.h, x * self.w + radius,
                                   y * self.h + radius, fill=color, outline="")
        if self.group == "Solar System":
            if self.state.sandbox and self.system is not None:
                self.draw_sandbox()
            else:
                self.draw_solar()
        elif self.group == "Black holes":
            self.draw_hole()
        else:
            self.draw_sky()
        if not self.hud_visible:
            canvas.create_text(12, self.h - 12, anchor="sw", text="H  ·  show HUD",
                               fill=hud.MUTED, font=("TkDefaultFont", 9))

    def place_label(self, x, y, text, fill, size=9, point=None):
        """Place a label near (x, y) without covering an earlier label."""
        if not hasattr(self, "_label_fonts"):
            self._label_fonts = {}
        font = self._label_fonts.get(size)
        if font is None:
            font = tkfont.nametofont("TkDefaultFont").copy()
            font.configure(size=size)
            self._label_fonts[size] = font
        width = font.measure(text) + 2
        height = font.metrics("linespace") + 2
        x = min(max(2, x), max(2, self.w - width - 4))
        for dy in (0, 14, -14, 28, -28, 42, -42, 56, -56):
            ly = y + dy
            box = (x, ly - height / 2, x + width, ly + height / 2)
            if box[1] < 2 or box[3] > self.h - 2:
                continue
            if any(not (box[2] < other[0] - 1 or box[0] > other[2] + 1 or
                        box[3] < other[1] - 1 or box[1] > other[3] + 1)
                   for other in self._label_boxes):
                continue
            self.scene.create_text(x, ly, anchor="w", text=text, fill=fill,
                                   font=("TkDefaultFont", size))
            self._label_boxes.append(box)
            if point is not None and dy:
                self.scene.create_line(point[0], point[1], x - 2, ly,
                                       fill=fill, width=1, dash=(2, 3))
            return
        self.scene.create_text(x, y, anchor="w", text=text, fill=fill,
                               font=("TkDefaultFont", size))

    def marker(self, row, pos, radius, color):
        x, y, _ = self.project(pos)
        if not (-60 < x < self.w + 60 and -60 < y < self.h + 60):
            return
        canvas = self.scene
        selected = self.selected == row["id"]
        if selected:
            canvas.create_oval(x - radius - 6, y - radius - 6, x + radius + 6,
                               y + radius + 6, outline=hud.ACCENT, width=1)
        if row["id"] == "saturn":
            for k in (1.4, 1.75):
                canvas.create_oval(x - radius * k, y - radius * 0.51,
                                   x + radius * k, y + radius * 0.51,
                                   outline=shade(color, 0.66), width=2)
        canvas.create_oval(x - radius, y - radius, x + radius, y + radius,
                           fill=shade(color, 0.48), outline="")
        for factor in (1, 0.81, 0.61, 0.4, 0.22):
            rr = max(1, radius * factor * 0.8)
            xx = x - radius * 0.24 * (1 - factor)
            yy = y - radius * 0.28 * (1 - factor)
            canvas.create_oval(xx - rr, yy - rr, xx + rr, yy + rr,
                               fill=shade(color, 1.04 - factor * 0.49), outline="")
        if self.state.compare and selected and row["id"] != "earth":
            earth_r, ratio = compare_radius(self.catalog, row["id"], radius)
            if earth_r:
                ox, oy = x + radius + earth_r + 16, y
                canvas.create_oval(ox - earth_r, oy - earth_r, ox + earth_r, oy + earth_r,
                                   outline="#7fb8ff", dash=(3, 3), width=1)
                canvas.create_text(ox, oy + earth_r + 8, text=f"Earth ×{ratio:.2f}",
                                   fill="#7fb8ff", font=("TkDefaultFont", 8))
        show_label = self.settings.show_labels and (selected or self.cam_zoom > 0.68)
        if getattr(self, "hide_inner_labels", False) and not selected and row["id"] in (
                "mercury", "venus", "earth", "moon", "mars", "ceres"):
            show_label = False
        if show_label:
            self.place_label(x + radius + 6, y, row["name"],
                             hud.INK if selected else hud.MUTED, point=(x, y))
        self.hits.append((x, y, radius, row["id"]))

    def draw_solar(self):
        linear = self.state.scale_mode == "true"
        if linear:
            self.scale /= 6.7
        transform = (lambda v: v) if linear else p.compress
        self.scene_flag.configure(text="ORBIT SIMULATION")
        self.info.configure(text="SOLAR SYSTEM · JPL J2000 fit · "
                                 + ("True scale" if linear else "Orrery scale (log distance)")
                                 + " · Earth = Earth–Moon barycentre")
        key = (int(self.state.days / 12), linear)
        if self.cache_key != key:
            self.curves = {ident: [transform(v) for v in p.orbit(ident, self.state.days)]
                           for ident in p.ELEMENTS}
            self.cache_key = key
        for ident, points in self.curves.items():
            self.curve(points, "#5f88ab" if ident == self.selected else "#243854",
                       2 if ident == self.selected else 1)
        points = []
        for ident in p.ELEMENTS:
            row = self.byid.get(ident)
            if row is None:
                continue
            position = transform(p.planet(ident, self.state.days))
            points.append((row, position, self._radius_for(row)))
        if "sun" in self.byid:
            points.append((self.byid["sun"], (0, 0, 0), self._radius_for(self.byid["sun"])))
        if "moon" in self.byid and "earth" in self.byid:
            earth = p.planet("earth", self.state.days)
            offset = p.lunar_offset(self.state.days)
            length = M.sqrt(sum(c * c for c in offset)) or 1.0
            unit = tuple(c / length for c in offset)
            if linear:
                moon_pos = tuple(earth[i] + offset[i] for i in range(3))
            else:
                base = p.compress(earth)
                moon_pos = tuple(base[i] + unit[i] * 0.11 for i in range(3))
            points.append((self.byid["moon"], moon_pos, self._radius_for(self.byid["moon"])))
        self.hide_inner_labels = linear
        for row, position, radius in sorted(points, key=lambda item: self.project(item[1])[2],
                                            reverse=True):
            self.marker(row, position, radius, self.byid[row["id"]].get("color", "#a9c4ec"))
        self.hide_inner_labels = False

    def _radius_for(self, row):
        ident = row["id"]
        radius_km = self.catalog.radius_km(ident)
        if radius_km <= 0:
            return 7
        base = 2.0 + 2.5 * M.log10(max(radius_km, 100.0) / 1000.0 + 1.0)
        return max(3, int(base))

    def draw_sandbox(self):
        linear = self.state.scale_mode == "true"
        transform = (lambda v: v) if linear else p.compress
        self.scene_flag.configure(text="N-BODY SANDBOX")
        self.info.configure(text="N-BODY SANDBOX · Velocity Verlet · G = 4π² AU³ M☉⁻¹ yr⁻²"
                                 + (" · true scale" if linear else " · orrery scale"))
        for ident, trail in self.trails.items():
            color = self.byid.get(ident, {}).get("color", "#7fc7e8")
            self.curve([transform(point) for point in trail], color, 1)
        if self.system is None:
            return
        points = []
        for body in self.system.bodies:
            row = self.byid.get(body.id) or {
                "id": body.id, "name": body.name, "group": "Solar System",
                "color": body.color,
            }
            radius = max(3, int(self._radius_for({"id": body.id})))
            points.append((row, transform(body.pos), radius, body.color))
        for row, position, radius, color in sorted(points, key=lambda item: self.project(item[1])[2],
                                                   reverse=True):
            self.marker(row, position, radius, color)
        if self.state.overlays:
            self.draw_overlays(transform)

    def draw_overlays(self, transform):
        body = self.system.get(self.selected) if self.system else None
        if body is None or body.id == "sun":
            return
        try:
            radius = self.system.hill_radius(body.id, "sun")
        except ValueError:
            return
        ring = []
        for i in range(96):
            angle = M.tau * i / 96
            point = (body.pos[0] + radius * M.cos(angle),
                     body.pos[1] + radius * M.sin(angle), body.pos[2])
            ring.append(transform(point))
        self.curve(ring + ring[:1], "#4fd1c5", 1)
        for name, point in self.system.lagrange("sun", body.id).items():
            x, y, _ = self.project(transform(point))
            self.scene.create_oval(x - 3, y - 3, x + 3, y + 3, outline="#f6c177")
            self.scene.create_text(x + 5, y - 4, text=name, fill="#f6c177",
                                   font=("TkDefaultFont", 8))

    def draw_sky(self):
        rows = [row for row in self.catalog.rows if row.get("group") == self.group]
        coords = {}
        for row in rows:
            if isinstance(row.get("ra_deg"), (int, float)) and isinstance(row.get("dec_deg"), (int, float)):
                ly = row.get("distance_ly", 0) or 0
                if ly > 0:
                    coords[row["id"]] = p.sky_units(row["ra_deg"], row["dec_deg"], ly, scale=60.0)
        self.scene_flag.configure(text="OBSERVATION CATALOG")
        if coords:
            max_radius = max(M.sqrt(sum(c * c for c in value)) for value in coords.values()) or 1.0
            fit = 5.6 / max_radius
            points = [(row, tuple(c * fit for c in coords[row["id"]]))
                      for row in rows if row["id"] in coords]
            self.info.configure(text=self.group.upper() +
                                " · true RA/Dec directions · log-compressed distances"
                                " · markers are not surfaces")
            self.curve([(0, 0, 0), (2, 0, 0)], "#223651", 1)
            self.curve([(0, 0, 0), (0, 2, 0)], "#223651", 1)
            x, y, _ = self.project((0, 0, 0))
            self.place_label(x + 8, y, "Solar neighbourhood", "#7c9cb8", point=(x, y))
        else:
            self.info.configure(text=self.group.upper() +
                                " · symbolic exhibit layout · no sky coordinates")
            points = [(row, (3.5 * M.cos(i * M.tau / max(1, len(rows))),
                             3.5 * M.sin(i * M.tau / max(1, len(rows))),
                             0.42 * M.sin(i * 1.3)))
                      for i, row in enumerate(rows)]
            self.curve([(3.5 * M.cos(a / 16), 3.5 * M.sin(a / 16), 0) for a in range(102)],
                       "#263755")
        if not points:
            self.scene.create_text(self.w / 2, self.h / 2, text="No exhibits in this section.",
                                   fill=hud.MUTED)
        for row, position in sorted(points, key=lambda item: self.project(item[1])[2], reverse=True):
            color = "#dbb4f4" if self.group == "Galaxies" else "#79c8ef"
            self.marker(row, position, 8, color)

    def draw_hole(self):
        self.scene_flag.configure(text="GENERAL RELATIVITY MODEL")
        self.info.configure(text="SCHWARZSCHILD LAB · equatorial light rays · "
                                 "non-rotating, uncharged model")
        impact = round(float(self.impact.get()), 4)
        probe = float(self.probe.get())
        self.state.impact = impact
        self.state.probe = probe
        try:
            mass = float(self.mass.get())
            radius = p.schwarzschild_radius_km(mass)
            if not M.isfinite(radius):
                raise ValueError
            text = f"rₛ = {radius:,.4g} km"
            self.state.black_hole_mass = mass
        except ValueError:
            text = "Enter a finite positive mass"
        result, points = p.ray(impact)
        self.ray_info.configure(text=f"b {impact:.3f} · clock {p.clock_ratio(probe):.3f}× · {text}")
        canvas = self.scene
        for radius, color, width, dash in ((3, "#334369", 1, (5, 5)),
                                           (1.5, "#af7f4c", 2, (4, 4)),
                                           (1, "#fbba72", 2, None)):
            ring = [(radius * M.cos(a / 16), radius * M.sin(a / 16), 0) for a in range(102)]
            if radius == 1:
                coords = [s for point in ring for s in self.project(point)[:2]]
                canvas.create_polygon(*coords, fill="#010208", outline="")
            self.curve(ring, color, width, dash)
        visible = [(x, y, 0) for x, y in points if x * x + y * y <= 400]
        self.curve(visible, hud.ACCENT, 2)
        x, y, _ = self.project((probe, 0, 0))
        canvas.create_oval(x - 3, y - 3, x + 3, y + 3, fill="#fcabdf", outline="")
        canvas.create_text(11, 10, anchor="nw",
                           text=result.upper() + f"  ·  critical b/rₛ = {p.B_CRITICAL:.3f}",
                           fill=hud.ACCENT, font=("TkDefaultFont", 10, "bold"))
        for index, note in enumerate(("Event horizon  ·  1 rₛ", "Photon sphere  ·  1.5 rₛ",
                                      "ISCO (massive particles)  ·  3 rₛ",
                                      "Clock probe  ·  pink marker")):
            canvas.create_text(11, self.h - 72 + index * 17, anchor="nw", text=note,
                               fill=hud.MUTED)

    # ------------------------------------------------------------------
    # pointer / camera
    # ------------------------------------------------------------------
    def down(self, event):
        self.scene.focus_set()
        self.drag = (event.x, event.y, 0)

    def move(self, event):
        if not self.drag:
            return
        x, y, distance = self.drag
        dx, dy = event.x - x, event.y - y
        self.drag = (event.x, event.y, distance + abs(dx) + abs(dy))
        self.turn(dx * 0.009, dy * 0.007)

    def up(self, event):
        distance = self.drag[2] if self.drag else 100
        self.drag = None
        if distance > 5:
            return
        hits = [((event.x - x) ** 2 + (event.y - y) ** 2, index)
                for x, y, radius, index in self.hits
                if (event.x - x) ** 2 + (event.y - y) ** 2 < (radius + 7) ** 2]
        if hits:
            self.select(min(hits)[1])

    # ------------------------------------------------------------------
    # simulation loop
    # ------------------------------------------------------------------
    def tick(self):
        if self.closed:
            return
        now = time.monotonic()
        dt = min(0.1, now - self.last)
        self.last = now
        try:
            if not self.state.paused:
                if self.state.advance(dt, p.FIRST, p.LAST):
                    self.date = self.state.days
                    self.date_text.set(p.date_for(self.state.days))
                    if now - self._last_telemetry > 0.25:
                        self.refresh_telemetry()
                        self._last_telemetry = now
            if self.state.sandbox and self.system is not None and not self.state.paused:
                years = dt * self.state.rate_days / 365.25
                years = max(-0.8, min(0.8, years))
                self.system.step(years)
                if now - self._trail_time > 0.15:
                    self._trail_time = now
                    for body in self.system.bodies:
                        trail = self.trails.setdefault(body.id, [])
                        trail.append(body.pos)
                        if len(trail) > 360:
                            del trail[:120]
            self.update_camera(dt)
            self.redraw()
            self.timeline.refresh(p.utc_text(self.state.days), self.state.days)
            self.audio.update(dt)
            try:
                event = self.job_queue.get_nowait()
                self.busy = False
                event[0](event[1], event[2])
            except queue.Empty:
                pass
            self.sync_gpu()
        finally:
            if not self.closed:
                self.tick_job = self.root.after(34, self.tick)

    def update_camera(self, dt):
        def spring(value, velocity, goal, omega):
            distance = value - goal
            decay = M.exp(-omega * dt)
            new_value = goal + (distance + (velocity + omega * distance) * dt) * decay
            new_velocity = (velocity - omega * (velocity + omega * distance) * dt) * decay
            return new_value, new_velocity

        self.cam_yaw, self.vel_yaw = spring(self.cam_yaw, self.vel_yaw, self.goal_yaw, 5.5)
        self.cam_tilt, self.vel_tilt = spring(self.cam_tilt, self.vel_tilt, self.goal_tilt, 5.5)
        self.cam_zoom, self.vel_zoom = spring(self.cam_zoom, self.vel_zoom, self.goal_zoom, 6.3)

    # ------------------------------------------------------------------
    # sandbox actions
    # ------------------------------------------------------------------
    def spawn_dialog(self):
        if self.system is None:
            self.system = System.from_ephemeris(self.state.days)
        win = tk.Toplevel(self.root)
        win.title("Spawn a body")
        win.configure(bg=hud.PANEL)
        win.geometry("520x400")
        win.transient(self.root)
        frame = ttk.Frame(win, padding=14)
        frame.pack(fill="both", expand=True)
        self.lab(frame, "SPAWN BODY", 12, hud.ACCENT, hud.PANEL, True).pack(anchor="w", pady=(0, 8))
        kind = tk.StringVar(value="planet")
        mass = tk.StringVar(value="")
        vx, vy, vz = tk.StringVar(value="0"), tk.StringVar(value="0"), tk.StringVar(value="0")
        distance = tk.StringVar(value="1.0")
        form = ttk.Frame(frame)
        form.pack(fill="x")
        rows = [("Type", ttk.Combobox(form, textvariable=kind, state="readonly",
                                      values=("rogue-star", "black-hole", "planet", "asteroid"), width=14)),
                ("Mass (M☉, blank = default)", ttk.Entry(form, textvariable=mass, width=16)),
                ("vx (km/s)", ttk.Entry(form, textvariable=vx, width=16)),
                ("vy (km/s)", ttk.Entry(form, textvariable=vy, width=16)),
                ("vz (km/s)", ttk.Entry(form, textvariable=vz, width=16)),
                ("Offset from selected body (AU)", ttk.Entry(form, textvariable=distance, width=16))]
        for index, (text, widget) in enumerate(rows):
            self.lab(form, text, 9, hud.MUTED).grid(row=index, column=0, sticky="w", pady=4)
            widget.grid(row=index, column=1, sticky="ew", padx=(10, 0))
        form.columnconfigure(1, weight=1)
        status = self.lab(frame, "Velocity is heliocentric. 1 km/s = 0.2109 AU/yr.",
                          9, hud.MUTED, wraplength=470)
        status.pack(anchor="w", pady=(10, 6))

        def spawn():
            try:
                v = (float(vx.get()) * KMS_TO_AU_YEAR, float(vy.get()) * KMS_TO_AU_YEAR,
                     float(vz.get()) * KMS_TO_AU_YEAR)
                offset = float(distance.get())
                base_body = self.system.get(self.selected) or self.system.get("sun")
                base = base_body.pos if base_body else (0.0, 0.0, 0.0)
                angle = random.uniform(0, M.tau)
                position = (base[0] + offset * M.cos(angle), base[1] + offset * M.sin(angle), base[2])
                chosen_mass = float(mass.get()) if mass.get().strip() else None
                body = self.system.add_custom(kind.get(), pos=position, vel=v, mass=chosen_mass)
            except ValueError as exc:
                status.configure(text=str(exc))
                return
            self.state.select(body.id)
            self.selected = body.id
            self.trails[body.id] = [body.pos]
            win.destroy()
            self.sandbox_status.configure(text=f"{body.name} spawned · mass {body.mass:.3g} M☉")
            self.refresh_telemetry()
            self.sync_gpu(force=True)

        self.button(frame, "Spawn", spawn, True).pack(anchor="w")

    def reset_sandbox(self):
        self.system = System.from_ephemeris(self.state.days)
        self.trails = {}
        self.state.select("earth")
        self.selected = "earth"
        self.sandbox_status.configure(text="Reset to J2000 ephemeris initial conditions")
        self.refresh_telemetry()
        self.redraw()
        self.sync_gpu(force=True)

    # ------------------------------------------------------------------
    # 3D hand-off
    # ------------------------------------------------------------------
    def sync_gpu(self, force=False):
        if not self.gpudir or (not force and (not self.gpu or self.gpu.poll() is not None)):
            return
        now = time.monotonic()
        if not force and now - self.gputime < 0.12:
            return
        self.gputime = now
        doc = build_scene(self.state, self.catalog,
                          self.system if self.state.sandbox else None,
                          self.trails if self.state.sandbox else None,
                          self.settings)
        doc["caption"] = getattr(self.state, "caption", "")
        dest = Path(self.gpudir.name) / "scene.json"
        temporary = dest.with_suffix(".tmp")
        try:
            temporary.write_text(json.dumps(doc), encoding="utf-8")
            temporary.replace(dest)
        except OSError:
            pass

    def open_gpu(self):
        if self.gpu and self.gpu.poll() is None:
            self.info.configure(text="The 3D view is already open; use your window switcher.")
            return
        python = renderer_python()
        if python is None:
            self.info.configure(text="3D view needs pyglet 2.1. Run: python3 -m venv .venv "
                                     "&& .venv/bin/pip install -r requirements.txt")
            return
        if not self.gpudir:
            self.gpudir = tempfile.TemporaryDirectory(prefix="orbitarium-")
        self.sync_gpu(force=True)
        folder = Path(self.gpudir.name)
        scene = folder / "scene.json"
        log = (folder / "graphics.log").open("w", encoding="utf-8")
        command = [python, "-m", "engine.renderer", str(scene)]
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
        try:
            self.gpu = subprocess.Popen(command, cwd=str(ROOT), stdout=log, stderr=log,
                                        creationflags=flags)
        except OSError as exc:
            log.close()
            self.info.configure(text=f"3D view could not start: {exc}")
            return
        process = self.gpu

        def check():
            if self.gpu is process and process.poll() not in (None, 0):
                try:
                    lines = (folder / "graphics.log").read_text(encoding="utf-8",
                                                                errors="replace").splitlines()
                except OSError:
                    lines = []
                reason = lines[-1] if lines else "OpenGL could not start."
                self.info.configure(text="3D view unavailable: " + reason[:160] +
                                         ". The atlas canvas still works.")

        self.root.after(1500, check)

    # ------------------------------------------------------------------
    # dialogs
    # ------------------------------------------------------------------
    def popup(self, title, width=760, height=560):
        win = tk.Toplevel(self.root)
        win.title(title)
        win.geometry(f"{width}x{height}")
        win.configure(bg=hud.PANEL)
        panel = ttk.Frame(win, padding=15)
        panel.pack(fill="both", expand=True)
        self.lab(panel, title, 18, hud.INK, hud.PANEL, True, anchor="w").pack(fill="x", pady=(0, 9))
        return win, panel

    def textpanel(self, parent):
        frame = ttk.Frame(parent)
        frame.pack(fill="both", expand=True, pady=(4, 8))
        text = tk.Text(frame, wrap="word", bg=hud.CANVAS, fg=hud.INK, relief="flat",
                       padx=13, pady=8, height=8, font=("TkDefaultFont", 11))
        scroll = ttk.Scrollbar(frame, command=text.yview)
        text.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        text.pack(fill="both", expand=True)
        return text

    def open_sources(self):
        row = self.item()
        win, panel = self.popup(row["name"] + " · Sources", 700, 400)
        self.lab(panel, "Open a source in your browser. The atlas does not need internet for "
                        "the bundled exhibits.", 10, hud.MUTED, wraplength=650).pack(anchor="w")
        for source in row.get("sources", []):
            self.button(panel, source.get("label", "Source"),
                        lambda url=source["url"]: webbrowser.open(url)).pack(fill="x", pady=4)
        image = self.gallery.get(row["id"])
        if image:
            self.button(panel, "Observation and image credits",
                        lambda: webbrowser.open(image["source"])).pack(fill="x", pady=4)
        texture = self.textures.get(row["id"])
        if texture:
            self.lab(panel, "Globe texture: " + texture["kind"] + " · " + texture["credit"],
                     9, hud.MUTED, wraplength=640).pack(anchor="w")
            self.button(panel, "Globe texture source and credit",
                        lambda: webbrowser.open(texture["source"])).pack(fill="x", pady=4)

    def open_studies(self):
        win, panel = self.popup("Studies · How we know", 870, 620)
        names = [row["title"] for row in self.studies]
        choice = tk.StringVar(value=names[0] if names else "")
        combo = ttk.Combobox(panel, state="readonly", textvariable=choice, values=names)
        combo.pack(fill="x")
        body = self.textpanel(panel)

        def current():
            return self.studies[names.index(choice.get())] if choice.get() in names else None

        def render(*_event):
            body.configure(state="normal")
            body.delete("1.0", "end")
            row = current()
            if row:
                body.insert("end", row["citation"] + "\n\nWHAT THEY MEASURED\n" + row["measured"] +
                            "\n\nWHAT THEY CONCLUDED\n" + row["conclusion"] +
                            "\n\nLIMITS / WHAT THE ATLAS DOES NOT SHOW\n" + row["limit"])
            else:
                body.insert("end", "No studies available.")
            body.configure(state="disabled")

        combo.bind("<<ComboboxSelected>>", render)
        render()

        def open_study():
            row = current()
            if row:
                webbrowser.open(row["url"])

        self.button(panel, "Open original study", open_study, True).pack(anchor="w")

    def open_photo(self):
        row = self.item()
        entry = self.gallery.get(row["id"])
        if not entry:
            return
        win, panel = self.popup(row["name"] + " · Image exhibit", 960, 780)
        self.lab(panel, entry["kind"] + "  |  " + entry["credit"], 9, hud.MUTED,
                 wraplength=900).pack(anchor="w", pady=(0, 7))
        toolbar = ttk.Frame(panel)
        toolbar.pack(fill="x")
        self.button(toolbar, "Source and credit",
                    lambda: webbrowser.open(entry["source"]), True).pack(side="left", padx=(0, 8))
        if entry.get("original"):
            self.button(toolbar, "Original image",
                        lambda: webbrowser.open(entry["original"])).pack(side="left", padx=(0, 6))
        if entry.get("rights"):
            self.button(toolbar, "Image rights",
                        lambda: webbrowser.open(entry["rights"])).pack(side="left", padx=(0, 6))
        frame = ttk.Frame(panel)
        frame.pack(fill="both", expand=True, pady=(8, 0))
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        canvas = tk.Canvas(frame, bg="#050814", highlightthickness=0)
        canvas.grid(row=0, column=0, sticky="nsew")
        sx = ttk.Scrollbar(frame, orient="horizontal", command=canvas.xview)
        sx.grid(row=1, column=0, sticky="ew")
        sy = ttk.Scrollbar(frame, command=canvas.yview)
        sy.grid(row=0, column=1, sticky="ns")
        canvas.configure(xscrollcommand=sx.set, yscrollcommand=sy.set)
        filename = ASSETS / entry.get("file", "")
        try:
            from PIL import Image, ImageTk
            with Image.open(filename) as raw:
                original = raw.copy()
        except (ImportError, OSError):
            canvas.create_text(18, 18, anchor="nw",
                               text="Image viewer needs Pillow or this image is not bundled. "
                                    "Use Source and credit.", fill=hud.INK, width=520)
            return

        def show(scale):
            scale = min(1, max(0.05, scale))
            size = tuple(max(1, int(x * scale)) for x in original.size)
            data = original.resize(size, Image.Resampling.LANCZOS) if size != original.size else original
            photo = ImageTk.PhotoImage(data, master=win)
            canvas.image = photo
            canvas.delete("all")
            canvas.create_image(0, 0, anchor="nw", image=photo)
            canvas.configure(scrollregion=(0, 0, *size))
            win.scale = scale

        win.scale = 0.4

        def fit():
            show(min((canvas.winfo_width() - 8) / original.width,
                     (canvas.winfo_height() - 8) / original.height))

        self.button(toolbar, "Fit", fit).pack(side="left", padx=2)
        self.button(toolbar, "Full pixels", lambda: show(1)).pack(side="left", padx=2)
        self.button(toolbar, "−", lambda: show(win.scale / 1.4)).pack(side="left", padx=2)
        self.button(toolbar, "+", lambda: show(win.scale * 1.4)).pack(side="left", padx=2)
        self.lab(toolbar, f"{original.width:,} × {original.height:,} px", 9, hud.MUTED).pack(side="right")
        canvas.bind("<ButtonPress-1>", lambda e: canvas.scan_mark(e.x, e.y))
        canvas.bind("<B1-Motion>", lambda e: canvas.scan_dragto(e.x, e.y, gain=1))
        win.after(100, fit)

    def start_job(self, work, done):
        if self.busy:
            return False
        self.busy = True

        def task():
            try:
                self.job_queue.put((done, work(), None))
            except tours.TourError as exc:
                self.job_queue.put((done, None, str(exc)))
            except Exception:
                self.job_queue.put((done, None, "The local request did not complete. "
                                                "Check your model server."))

        threading.Thread(target=task, daemon=True).start()
        return True

    def update_ai_state(self):
        if getattr(self, "ai_button", None) is None:
            return
        self.ai_button.state(["!disabled"] if self.settings.ai_enabled else ["disabled"])

    def open_ai(self):
        if not self.settings.ai_enabled:
            self.info.configure(text="The local AI guide is off. Enable it in Settings · AI.")
            return
        row = self.item()
        win, panel = self.popup(row["name"] + " · Local AI guide", 840, 610)
        self.lab(panel, "Optional model-written explanation. Uses selected exhibit notes as context. "
                        "Verify claims using Sources.", 10, hud.MUTED, wraplength=800).pack(anchor="w")
        provider = tk.StringVar(value=self.settings.ai_provider)
        model = tk.StringVar(value=(self.settings.lmstudio_model
                                    if self.settings.ai_provider == "LM Studio" else ""))
        token = tk.StringVar(value=(self.settings.lmstudio_token
                                    if self.settings.ai_provider == "LM Studio" else ""))
        tools = ttk.Frame(panel)
        tools.pack(fill="x", pady=5)
        ttk.Combobox(tools, textvariable=provider, values=("LM Studio", "Ollama"),
                     state="readonly", width=11).pack(side="left")
        select = ttk.Combobox(tools, textvariable=model, width=24)
        select.pack(side="left", padx=3)
        self.lab(tools, "Token (optional)", 9, hud.MUTED).pack(side="left", padx=(7, 1))
        ttk.Entry(tools, textvariable=token, width=12, show="*").pack(side="left", padx=2)
        status = self.lab(panel, "Start your local model server first. No model runs inside Orbitarium. "
                                 f"LM Studio uses 127.0.0.1:{self.settings.lmstudio_port}; "
                                 "change it in Settings · AI.", 9, hud.ACCENT, wraplength=780)
        status.pack(anchor="w")
        question = tk.StringVar()
        ttk.Entry(panel, textvariable=question).pack(fill="x", pady=4)
        body = self.textpanel(panel)

        def done(which):
            def callback(result, error):
                if not win.winfo_exists():
                    return
                if error:
                    status.configure(text=error)
                    return
                if which == "models":
                    select.configure(values=result)
                    if result:
                        model.set(result[0])
                    if provider.get() == "LM Studio" and model.get():
                        self.settings.lmstudio_model = model.get().strip()
                    status.configure(text=f"{len(result)} local model(s) found.")
                else:
                    status.configure(text="Model response · source references are not proof of accuracy")
                    body.delete("1.0", "end")
                    body.insert("end", result)
                    for index, source in enumerate(row.get("sources", []), 1):
                        body.insert("end", f"\n\n[S{index}] {source['label']}\n{source['url']}")
            return callback

        def go(which):
            pr, mo, qu, key = provider.get(), model.get(), question.get(), token.get()
            port = self.settings.lmstudio_port if pr == "LM Studio" else None
            self.settings.ai_provider = pr
            if pr == "LM Studio":
                self.settings.lmstudio_model = mo.strip()
                self.settings.lmstudio_token = key.strip()
            work = ((lambda: tours.list_models(pr, token=key, port=port)) if which == "models"
                    else (lambda: tours.guide(pr, mo, row, qu, token=key, port=port)))
            started = self.start_job(work, done(which))
            status.configure(text="Contacting the local model server…" if started
                             else "Please wait for the previous guide request.")

        self.button(tools, "Discover models", lambda: go("models")).pack(side="left", padx=4)
        self.button(panel, "Generate guide or answer question", lambda: go("guide"), True).pack(anchor="w")

    # ------------------------------------------------------------------
    # tours
    # ------------------------------------------------------------------
    def start_tour(self, tour):
        self.director = tours.TourDirector(tour)
        self.show_tour_window(tour)

    def exhibit(self):
        self.show_tour_window(None)

    def show_tour_window(self, tour):
        win, panel = self.popup("Exhibit tour · Follow the evidence", 780, 540)
        choice = tk.StringVar(value=(tour or tours.TOURS[0]).name)
        combo = ttk.Combobox(panel, state="readonly", textvariable=choice,
                             values=[item.name for item in tours.TOURS])
        combo.pack(fill="x", pady=(0, 6))
        director = [tours.TourDirector(tour or tours.TOURS[0])]
        text = self.lab(panel, "", 12, hud.INK, wraplength=710, anchor="w")
        text.pack(fill="x", pady=10)
        progress = self.lab(panel, "", 9, hud.MUTED, anchor="w")
        progress.pack(anchor="w")

        def apply():
            stop = director[0].stop
            self.set_group(stop.group)
            self.select(stop.object_id)
            self.state.caption = stop.caption
            text.configure(text=f"{stop.title}\n\n{stop.caption}")
            index, total = director[0].progress()
            progress.configure(text=f"{index} / {total}")
            self.sync_gpu(force=True)
            self.audio.play_ui("confirm")

        def step(offset):
            director[0].next(offset)
            apply()

        self.button(panel, "Previous", lambda: step(-1)).pack(side="left", padx=4)
        self.button(panel, "Next", lambda: step(1), True).pack(side="left", padx=4)
        self.button(panel, "Explore this stop", win.destroy).pack(side="right")

        def switch(*_args):
            self._set_tour(director, choice.get())
            apply()

        combo.bind("<<ComboboxSelected>>", switch)
        apply()

    @staticmethod
    def _set_tour(director, name):
        for item in tours.TOURS:
            if item.name == name:
                director[0] = tours.TourDirector(item)
                return

    # ------------------------------------------------------------------
    # close
    # ------------------------------------------------------------------
    def open_settings(self):
        if self.settings_dialog is not None:
            try:
                self.settings_dialog.focus()
            except tk.TclError:
                self.settings_dialog = None
            else:
                return
        self.settings_dialog = SettingsDialog(
            self.root, self.settings, self.apply_settings,
            config_path=self.settings_path, on_test=self.test_audio,
            on_close=lambda: setattr(self, "settings_dialog", None))

    def apply_settings(self, settings):
        self.settings = settings.copy()
        self.update_ai_state()
        self.audio.set_volume(self.settings.volume)
        self.audio.set_ambience(self.settings.ambience)
        self.audio.set_ui_tones(self.settings.ui_tones)
        self.state.set_rate(self.settings.default_rate)
        self.timeline.refresh(p.utc_text(self.state.days), self.state.days)
        self.redraw()
        self.sync_gpu(force=True)
        if self.persist:
            self.settings.save(self.settings_path)

    def test_audio(self):
        self.audio.play_ui("confirm", force=True)

    def _remember_view(self):
        if self.settings.remember_view and self.selected in self.byid:
            self.settings.last_group = self.group
            self.settings.last_selected = self.selected

    def close(self):
        self.closed = True
        if self.tick_job is not None:
            try:
                self.root.after_cancel(self.tick_job)
            except tk.TclError:
                pass
            self.tick_job = None
        self._remember_view()
        if self.persist:
            try:
                self.settings.save(self.settings_path)
            except OSError:
                pass
        if self.settings_dialog is not None:
            self.settings_dialog.close()
        try:
            self.audio.close()
        except Exception:
            pass
        if self.gpu and self.gpu.poll() is None:
            self.gpu.terminate()
            try:
                self.gpu.wait(timeout=1)
            except subprocess.TimeoutExpired:
                self.gpu.kill()
                self.gpu.wait()
        if self.gpudir:
            self.gpudir.cleanup()
        self.root.destroy()
