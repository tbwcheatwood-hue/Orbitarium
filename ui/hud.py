"""Dark, minimal widget theme shared by the atlas panels."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

BG = "#070a12"
PANEL = "#0e1422"
PANEL_2 = "#131b2d"
INK = "#eef2fb"
MUTED = "#8f9db8"
ACCENT = "#7fe3c8"
ACCENT_2 = "#f6c177"
CANVAS = "#04060d"
BORDER = "#22304b"
FONT = ("TkDefaultFont", 10)


def apply_style(root):
    """Configure ttk once for the whole application."""
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass
    style.configure(".", background=PANEL, foreground=INK, font=FONT,
                    fieldbackground=PANEL_2, bordercolor=BORDER, lightcolor=BORDER,
                    darkcolor=BORDER)
    style.configure("TFrame", background=PANEL)
    style.configure("Panel.TFrame", background=PANEL)
    style.configure("Card.TFrame", background=PANEL_2)
    style.configure("TLabel", background=PANEL, foreground=INK)
    style.configure("Muted.TLabel", background=PANEL, foreground=MUTED)
    style.configure("Accent.TLabel", background=PANEL, foreground=ACCENT)
    style.configure("Title.TLabel", background=BG, foreground=INK,
                    font=("TkDefaultFont", 20, "bold"))
    style.configure("Subtitle.TLabel", background=BG, foreground=ACCENT,
                    font=("TkDefaultFont", 9, "bold"))
    style.configure("TButton", background=PANEL_2, foreground=INK,
                    padding=(9, 5), borderwidth=1, relief="flat")
    style.map("TButton",
              background=[("active", "#1c2942"), ("pressed", "#223453"),
                          ("disabled", PANEL)],
              foreground=[("disabled", "#5d6a82")])
    style.configure("Accent.TButton", background="#1b5c4f", foreground="#ecfff9")
    style.map("Accent.TButton", background=[("active", "#257a68")])
    style.configure("Ghost.TButton", background=PANEL, foreground=MUTED)
    style.map("Ghost.TButton", background=[("active", PANEL_2)],
              foreground=[("active", INK)])
    style.configure("TCombobox", fieldbackground=PANEL_2, background=PANEL_2,
                    foreground=INK, arrowcolor=MUTED, borderwidth=1)
    style.map("TCombobox",
              fieldbackground=[("readonly", PANEL_2)],
              foreground=[("readonly", INK)],
              selectbackground=[("readonly", PANEL_2)],
              selectforeground=[("readonly", INK)])
    style.configure("TEntry", fieldbackground=PANEL_2, foreground=INK,
                    insertcolor=INK, bordercolor=BORDER)
    style.configure("TCheckbutton", background=PANEL, foreground=INK)
    style.map("TCheckbutton", background=[("active", PANEL)],
              foreground=[("active", ACCENT)])
    style.configure("TRadiobutton", background=PANEL, foreground=INK)
    style.configure("Horizontal.TScale", background=PANEL, troughcolor="#1a2338",
                    darkcolor=ACCENT, lightcolor=ACCENT)
    style.configure("Vertical.TScrollbar", background=PANEL_2, troughcolor=PANEL,
                    arrowcolor=MUTED)
    style.configure("TNotebook", background=PANEL, borderwidth=0, tabmargins=(0, 0, 0, 0))
    style.configure("TNotebook.Tab", background=PANEL_2, foreground=MUTED,
                    padding=(12, 6), borderwidth=0)
    style.map("TNotebook.Tab",
              background=[("selected", "#1b5c4f"), ("active", "#1c2942")],
              foreground=[("selected", "#ecfff9"), ("active", INK)])


def label(parent, text, size=10, fg=INK, bg=PANEL, bold=False, **kwargs):
    return tk.Label(parent, text=text, font=("TkDefaultFont", size, "bold" if bold else "normal"),
                    bg=bg, fg=fg, justify="left", **kwargs)


def divider(parent, bg=PANEL):
    frame = tk.Frame(parent, bg=BORDER, height=1)
    return frame
