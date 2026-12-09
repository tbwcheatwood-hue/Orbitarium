"""Persistent, validated application settings.

Settings live outside the repository so a checkout, a Debian package and a
Windows install all keep their own preferences.  Every field has a safe
default; a missing, corrupt or partial file never stops the atlas.
"""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from core.catalog import GROUPS
from core.state import RATE_BY_LABEL

SCHEMA = 1
RATES = tuple(RATE_BY_LABEL)
AI_PROVIDERS = ("LM Studio", "Ollama")


def default_path() -> Path:
    """Return the per-user settings file, honoring an explicit override."""
    override = os.environ.get("ORBITARIUM_SETTINGS")
    if override:
        return Path(override).expanduser()
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming"))
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return base / "orbitarium" / "settings.json"


def _bool(value, fallback):
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        text = value.strip().casefold()
        if text in ("1", "true", "yes", "on"):
            return True
        if text in ("0", "false", "no", "off"):
            return False
    return fallback


def _number(value, fallback, low, high):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return fallback
    if number != number:  # NaN
        return fallback
    return max(low, min(high, number))


def _integer(value, fallback, low, high):
    try:
        number = int(value)
    except (TypeError, ValueError):
        return fallback
    return max(low, min(high, number))


@dataclass
class Settings:
    schema: int = SCHEMA

    # General / atlas
    start_with_hud: bool = True
    remember_view: bool = True
    show_labels: bool = True
    show_atlas_stars: bool = True
    start_group: str = "Solar System"

    # Time
    default_rate: str = "30 days/s"
    start_paused: bool = True

    # 3D view
    bloom: bool = True
    exposure: float = 1.05
    bloom_strength: float = 0.72
    clouds: bool = True
    atmospheres: bool = True
    rings: bool = True
    milky_way: bool = True
    starfield: bool = True

    # Camera
    fov_deg: float = 55.0
    damping: float = 1.0
    mouse_sensitivity: float = 1.0
    invert_y: bool = False
    freefly_speed: float = 1.0

    # Audio
    start_muted: bool = True
    volume: float = 0.16
    ambience: bool = True
    ui_tones: bool = True

    # Local AI guide (LM Studio defaults to 127.0.0.1:1234)
    ai_enabled: bool = True
    ai_provider: str = "LM Studio"
    lmstudio_port: int = 1234
    lmstudio_model: str = ""
    lmstudio_token: str = ""

    # Last session (only used when remember_view is true)
    last_group: str = "Solar System"
    last_selected: str = "earth"

    def validate(self):
        self.schema = SCHEMA
        self.start_with_hud = _bool(self.start_with_hud, True)
        self.remember_view = _bool(self.remember_view, True)
        self.show_labels = _bool(self.show_labels, True)
        self.show_atlas_stars = _bool(self.show_atlas_stars, True)
        self.start_group = self.start_group if self.start_group in GROUPS else "Solar System"
        self.default_rate = self.default_rate if self.default_rate in RATES else "30 days/s"
        self.start_paused = _bool(self.start_paused, True)
        self.bloom = _bool(self.bloom, True)
        self.clouds = _bool(self.clouds, True)
        self.atmospheres = _bool(self.atmospheres, True)
        self.rings = _bool(self.rings, True)
        self.milky_way = _bool(self.milky_way, True)
        self.starfield = _bool(self.starfield, True)
        self.invert_y = _bool(self.invert_y, False)
        self.start_muted = _bool(self.start_muted, True)
        self.ambience = _bool(self.ambience, True)
        self.ui_tones = _bool(self.ui_tones, True)
        self.ai_enabled = _bool(self.ai_enabled, True)
        if not isinstance(self.ai_provider, str) or self.ai_provider not in AI_PROVIDERS:
            self.ai_provider = "LM Studio"
        self.lmstudio_port = _integer(self.lmstudio_port, 1234, 1, 65535)
        self.lmstudio_model = (self.lmstudio_model.strip()[:240]
                               if isinstance(self.lmstudio_model, str) else "")
        self.lmstudio_token = (self.lmstudio_token.strip()[:2048]
                               if isinstance(self.lmstudio_token, str) else "")
        self.exposure = _number(self.exposure, 1.05, 0.5, 2.0)
        self.bloom_strength = _number(self.bloom_strength, 0.72, 0.0, 2.0)
        self.fov_deg = _number(self.fov_deg, 55.0, 35.0, 90.0)
        self.damping = _number(self.damping, 1.0, 0.4, 3.0)
        self.mouse_sensitivity = _number(self.mouse_sensitivity, 1.0, 0.2, 3.0)
        self.freefly_speed = _number(self.freefly_speed, 1.0, 0.1, 20.0)
        self.volume = _number(self.volume, 0.16, 0.0, 1.0)
        if not isinstance(self.last_group, str) or self.last_group not in GROUPS:
            self.last_group = self.start_group
        if not isinstance(self.last_selected, str) or not self.last_selected.strip():
            self.last_selected = "earth"
        self.last_selected = self.last_selected.strip()[:120]
        return self

    def to_dict(self):
        return asdict(self)

    def copy(self):
        return Settings.from_dict(self.to_dict())

    def save(self, path=None):
        target = Path(path) if path is not None else default_path()
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(target.suffix + ".tmp")
        temporary.write_text(json.dumps(self.to_dict(), indent=2) + "\n", encoding="utf-8")
        try:
            os.chmod(temporary, 0o600)
        except OSError:
            pass
        os.replace(temporary, target)
        try:
            os.chmod(target, 0o600)
        except OSError:
            pass
        return target

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict):
            return cls()
        values = {}
        defaults = cls()
        for field in fields(cls):
            values[field.name] = data.get(field.name, getattr(defaults, field.name))
        values["schema"] = SCHEMA
        try:
            return cls(**values).validate()
        except (TypeError, ValueError):
            return cls()

    @classmethod
    def load(cls, path=None):
        target = Path(path) if path is not None else default_path()
        try:
            data = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            return cls()
        return cls.from_dict(data)


def reset_settings():
    return Settings().validate()
