"""Slim bottom timeline: date scrubber, time warp and view toggles."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from core.state import TIME_PRESETS
from sim import ephemeris as eph
from ui import hud


class TimelineBar(ttk.Frame):
    def __init__(self, master, state, actions):
        super().__init__(master, padding=(12, 5))
        self.state = state
        self.actions = actions
        self._updating = False

        row1 = ttk.Frame(self)
        row1.pack(fill="x")
        self.date_var = tk.StringVar()
        ttk.Label(row1, textvariable=self.date_var, style="Accent.TLabel",
                  font=("TkDefaultFont", 10, "bold")).pack(side="left", padx=(0, 10))
        self.scrub = ttk.Scale(row1, from_=eph.FIRST, to=eph.LAST,
                               command=self._on_scrub)
        self.scrub.pack(side="left", fill="x", expand=True, padx=(0, 12))
        ttk.Label(row1, text="UTC", style="Muted.TLabel").pack(side="left")

        row2 = ttk.Frame(self)
        row2.pack(fill="x", pady=(4, 0))
        self.play_btn = ttk.Button(row2, text="Play", width=6, command=self.actions["toggle_play"])
        self.play_btn.pack(side="left", padx=(0, 4))
        self.reverse_btn = ttk.Button(row2, text="Reverse", width=8,
                                      command=self.actions["toggle_reverse"])
        self.reverse_btn.pack(side="left", padx=(0, 8))

        self.rate_var = tk.StringVar(value=state.rate_label)
        self.rate_box = ttk.Combobox(row2, textvariable=self.rate_var, state="readonly",
                                     width=11, values=[name for name, _ in TIME_PRESETS])
        self.rate_box.pack(side="left", padx=(0, 4))
        self.rate_box.bind("<<ComboboxSelected>>", self._on_rate)
        self.rate_scale = ttk.Scale(row2, from_=0, to=len(TIME_PRESETS) - 1,
                                    command=self._on_rate_slider, length=110)
        self.rate_scale.pack(side="left", padx=(0, 12))

        self.orrery_btn = ttk.Button(row2, text="Orrery", width=7,
                                     command=lambda: self.actions["set_scale"]("orrery"))
        self.orrery_btn.pack(side="left", padx=(0, 2))
        self.true_btn = ttk.Button(row2, text="True scale", width=9,
                                   command=lambda: self.actions["set_scale"]("true"))
        self.true_btn.pack(side="left", padx=(0, 12))

        self.sandbox_var = tk.BooleanVar(value=state.sandbox)
        ttk.Checkbutton(row2, text="N-body", variable=self.sandbox_var,
                        command=self.actions["toggle_sandbox"]).pack(side="left", padx=(0, 8))
        self.freefly_var = tk.BooleanVar(value=state.free_fly)
        ttk.Checkbutton(row2, text="Free-fly", variable=self.freefly_var,
                        command=self.actions["toggle_freefly"]).pack(side="left", padx=(0, 8))
        self.overlays_var = tk.BooleanVar(value=state.overlays)
        ttk.Checkbutton(row2, text="Hill / L-points", variable=self.overlays_var,
                        command=self.actions["toggle_overlays"]).pack(side="left", padx=(0, 8))
        self.sound_var = tk.BooleanVar(value=not state.muted)
        ttk.Checkbutton(row2, text="Sound", variable=self.sound_var,
                        command=self.actions["toggle_sound"]).pack(side="left", padx=(0, 8))
        ttk.Button(row2, text="Open 3D view", style="Accent.TButton",
                   command=self.actions["open_view"]).pack(side="right")

    # -- callbacks --------------------------------------------------------
    def _on_scrub(self, _value):
        if self._updating:
            return
        try:
            days = float(self.scrub.get())
        except (tk.TclError, ValueError):
            return
        self.actions["scrub"](days)

    def _on_rate(self, _event=None):
        if self._updating:
            return
        self.actions["set_rate"](self.rate_var.get())

    def _on_rate_slider(self, _value):
        if self._updating:
            return
        index = int(round(float(self.rate_scale.get())))
        index = max(0, min(len(TIME_PRESETS) - 1, index))
        label = TIME_PRESETS[index][0]
        self.rate_var.set(label)
        self.actions["set_rate"](label)

    # -- state mirror -----------------------------------------------------
    def refresh(self, utc_text, days):
        self._updating = True
        try:
            self.date_var.set(utc_text)
            self.scrub.set(days)
            self.rate_var.set(self.state.rate_label)
            index = [name for name, _ in TIME_PRESETS].index(self.state.rate_label)
            self.rate_scale.set(index)
            self.play_btn.configure(text="Pause" if not self.state.paused else "Play")
            self.reverse_btn.configure(style="Accent.TButton" if self.state.reverse else "TButton")
            self.orrery_btn.configure(style="Accent.TButton" if self.state.scale_mode == "orrery" else "TButton")
            self.true_btn.configure(style="Accent.TButton" if self.state.scale_mode == "true" else "TButton")
            self.sandbox_var.set(self.state.sandbox)
            self.freefly_var.set(self.state.free_fly)
            self.overlays_var.set(self.state.overlays)
            self.sound_var.set(not self.state.muted)
        finally:
            self._updating = False
