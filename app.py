"""Orbitarium: a thin desktop entrypoint.

The atlas UI lives in :mod:`ui.atlas`, catalog data in :mod:`core.catalog`,
physics in :mod:`sim`, and the real-time OpenGL view in :mod:`engine.renderer`.
"""
from core.catalog import ASSETS  # noqa: F401 - part of the public module surface
from ui.atlas import Orbitarium  # noqa: F401


def main():
    import tkinter as tk

    root = tk.Tk()
    Orbitarium(root)
    root.mainloop()


if __name__ == "__main__":
    main()
