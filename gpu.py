"""Compatibility launcher for the OpenGL viewport.

The renderer now lives in :mod:`engine.renderer`.  This file is kept so that
existing shortcuts and documentation that call ``python gpu.py scene.json``
continue to work.
"""
from __future__ import annotations

import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    from engine.renderer import main  # noqa: E402
except ImportError as exc:  # pyglet is optional for the atlas, not the 3D view
    print("Orbitarium's 3D view needs Pyglet 2.1 or newer. Run "
          "'./Launch-Orbitarium.sh --setup' first. "
          f"({exc})", file=sys.stderr)
    raise SystemExit(3) from None

if __name__ == "__main__":
    raise SystemExit(main())
