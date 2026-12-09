"""Instant fuzzy Quick Jump overlay (Ctrl+K)."""
from __future__ import annotations

import tkinter as tk

import tours
from core.catalog import fuzzy_score
from ui import hud


class CommandPalette:
    """A small modal palette over the atlas.  Esc closes it."""

    def __init__(self, root, catalog, on_choose):
        self.root = root
        self.catalog = catalog
        self.on_choose = on_choose
        self.win = None
        self.entry = None
        self.listing = None
        self.items = []

    def show(self):
        if self.win is not None and self.win.winfo_exists():
            self.win.lift()
            self.entry.focus_force()
            return
        win = tk.Toplevel(self.root)
        self.win = win
        win.overrideredirect(True)
        win.configure(bg=hud.BORDER)
        width, height = 640, 430
        x = self.root.winfo_rootx() + max(0, (self.root.winfo_width() - width) // 2)
        y = self.root.winfo_rooty() + max(20, (self.root.winfo_height() - height) // 3)
        win.geometry(f"{width}x{height}+{x}+{y}")
        frame = tk.Frame(win, bg=hud.PANEL)
        frame.pack(fill="both", expand=True, padx=1, pady=1)
        hud.label(frame, "QUICK JUMP", 9, hud.ACCENT, hud.PANEL, True).pack(
            anchor="w", padx=14, pady=(12, 4))
        self.entry = tk.Entry(frame, bg=hud.PANEL_2, fg=hud.INK, insertbackground=hud.INK,
                              relief="flat", font=("TkDefaultFont", 14))
        self.entry.pack(fill="x", padx=12, pady=(0, 8), ipady=8)
        self.entry.bind("<KeyRelease>", lambda _e: self.refresh())
        self.entry.bind("<Return>", lambda _e: self.choose())
        self.entry.bind("<Escape>", lambda _e: self.close())
        self.entry.bind("<Down>", self._move)
        self.entry.bind("<Up>", lambda e: self._move(e, -1))
        self.listing = tk.Listbox(frame, bg=hud.PANEL, fg=hud.INK, relief="flat",
                                  highlightthickness=0, activestyle="none",
                                  selectbackground="#27405f", selectforeground="#ffffff",
                                  font=("TkDefaultFont", 11))
        self.listing.pack(fill="both", expand=True, padx=12, pady=(0, 6))
        self.listing.bind("<Double-Button-1>", lambda _e: self.choose())
        self.listing.bind("<Return>", lambda _e: self.choose())
        hud.label(frame, "Type to filter planets, moons, deep-sky objects and tours · Enter to jump",
                  9, hud.MUTED).pack(anchor="w", padx=14, pady=(0, 10))
        win.bind("<Escape>", lambda _e: self.close())
        win.bind("<FocusOut>", lambda _e: None)
        self.refresh()
        self.entry.focus_force()
        try:
            win.grab_set()
        except tk.TclError:
            pass

    def _move(self, _event, step=1):
        size = self.listing.size()
        if not size:
            return "break"
        current = self.listing.curselection()
        index = (current[0] + step) % size if current else 0
        self.listing.selection_clear(0, "end")
        self.listing.selection_set(index)
        self.listing.see(index)
        return "break"

    def refresh(self):
        query = self.entry.get().strip() if self.entry else ""
        items = []
        for row in self.catalog.search(query, limit=30):
            items.append(("object", row, f"{row['name']}   ·   {row['group']}"))
        for tour in tours.TOURS:
            score = fuzzy_score(query, tour.name) if query else 1.0
            if score > 0:
                items.append(("tour", tour, f"Tour · {tour.name}   ·   {len(tour.stops)} stops"))
        if not query:
            items.sort(key=lambda item: (item[0] != "object", item[2].casefold()))
        self.items = items
        self.listing.delete(0, "end")
        for _kind, _payload, text in items:
            self.listing.insert("end", text)
        if items:
            self.listing.selection_set(0)

    def choose(self):
        selection = self.listing.curselection()
        if not selection or not self.items:
            self.close()
            return
        kind, payload, _text = self.items[selection[0]]
        self.close()
        self.on_choose(kind, payload)

    def close(self):
        if self.win is not None:
            try:
                self.win.grab_release()
            except tk.TclError:
                pass
            self.win.destroy()
        self.win = None
