"""Application state shared by the atlas window and the 3D renderer."""
from __future__ import annotations

from dataclasses import dataclass, field

# Labels and days advanced per real second.  The renderer and the atlas use
# the same list so a saved preset always means the same thing.
TIME_PRESETS = (
    ("Real time", 1 / 86400.0),
    ("1 hour/s", 1 / 24.0),
    ("1 day/s", 1.0),
    ("30 days/s", 30.0),
    ("1 year/s", 365.25),
    ("10 years/s", 3652.5),
    ("100 years/s", 36525.0),
)
RATE_BY_LABEL = dict(TIME_PRESETS)
DEFAULT_RATE_LABEL = "30 days/s"


@dataclass
class AppState:
    """Everything the view needs, independent of Tk widgets."""

    group: str = "Solar System"
    selected: str = "earth"
    days: float = 0.0
    paused: bool = True
    reverse: bool = False
    rate_label: str = DEFAULT_RATE_LABEL
    scale_mode: str = "orrery"          # 'orrery' or 'true'
    sandbox: bool = False
    free_fly: bool = False
    muted: bool = True
    hud: bool = True
    compare: bool = False
    overlays: bool = False
    caption: str = ""
    impact: float = 2.65
    black_hole_mass: float = 10.0
    probe: float = 2.0
    revision: int = 0
    focus_revision: int = 0
    history: list = field(default_factory=list, repr=False)

    # -- time -------------------------------------------------------------
    @property
    def rate_days(self):
        """Signed days per second."""
        rate = RATE_BY_LABEL.get(self.rate_label, 30.0)
        return -rate if self.reverse else rate

    def set_rate(self, label):
        if label not in RATE_BY_LABEL:
            raise ValueError(f"Unknown time rate: {label}")
        self.rate_label = label
        self.touch()

    def advance(self, seconds, first, last):
        """Advance simulated time.  Returns True when the date changed."""
        if self.paused:
            return False
        before = self.days
        self.days = max(first, min(last, self.days + seconds * self.rate_days))
        if self.days == before:
            return False
        self.touch()
        return True

    def set_days(self, days):
        self.days = float(days)
        self.touch()

    # -- selection --------------------------------------------------------
    def select(self, ident, group=None):
        if group is not None:
            self.group = group
        self.selected = ident
        self.focus_revision += 1
        self.touch()

    def set_group(self, group):
        self.group = group
        self.touch()

    def set_scale(self, mode):
        if mode not in ("orrery", "true"):
            raise ValueError("Scale mode must be 'orrery' or 'true'.")
        self.scale_mode = mode
        self.focus_revision += 1
        self.touch()

    def toggle_scale(self):
        self.set_scale("true" if self.scale_mode == "orrery" else "orrery")

    def toggle_sandbox(self):
        self.sandbox = not self.sandbox
        self.touch()

    def toggle_free_fly(self):
        self.free_fly = not self.free_fly
        self.touch()

    def toggle_mute(self):
        self.muted = not self.muted
        self.touch()

    def toggle_compare(self):
        self.compare = not self.compare
        self.touch()

    def toggle_overlays(self):
        self.overlays = not self.overlays
        self.touch()

    def toggle_hud(self):
        self.hud = not self.hud

    def touch(self):
        self.revision += 1

    # -- serialization ----------------------------------------------------
    @property
    def scale_blend(self):
        return 1.0 if self.scale_mode == "true" else 0.0

    def snapshot(self):
        return {
            "group": self.group,
            "selected": self.selected,
            "days": self.days,
            "paused": self.paused,
            "reverse": self.reverse,
            "rate": self.rate_days,
            "scale": self.scale_mode,
            "sandbox": self.sandbox,
            "free_fly": self.free_fly,
            "muted": self.muted,
            "compare": self.compare,
            "impact": self.impact,
            "mass": self.black_hole_mass,
            "probe": self.probe,
            "revision": self.revision,
            "focus_revision": self.focus_revision,
        }


def rate_label_for(days_per_second):
    """Nearest preset label for a numeric rate (used when loading state)."""
    value = abs(days_per_second)
    return min(TIME_PRESETS, key=lambda item: abs(item[1] - value))[0]
